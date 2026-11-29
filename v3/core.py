"""MicroOS Chess V3 domain core. No network or device side effects on import."""
from __future__ import annotations
from pathlib import Path
from enum import Enum
import json, sqlite3, time, uuid, io
from contextlib import contextmanager
import chess, chess.pgn

class Mode(str,Enum):
    PRACTICE="practice"
    PUZZLE="puzzle"
    PASS_PLAY="pass_play"
    LAN="lan"
    ONLINE="online"
    REVIEW="review"

class OnlinePhase(str,Enum):
    CONNECTING="connecting"
    WAITING="waiting"
    YOUR_TURN="your_turn"
    SUBMITTING="submitting"
    OPPONENT_TURN="opponent_turn"
    RECONNECTING="reconnecting"
    FINISHED="finished"

BOTS=(
    {"id":"rookie","name":"Rookie","skill":0,"description":"Learning the basics"},
    {"id":"scout","name":"Scout","skill":5,"description":"Develops and spots simple threats"},
    {"id":"captain","name":"Captain","skill":12,"description":"Stronger tactical play"},
    {"id":"grandmaster","name":"Grandmaster","skill":20,"description":"Full engine strength"},
)
CAPABILITIES={
    Mode.PRACTICE:frozenset(("move","hint","undo","restart","resign")),
    Mode.PUZZLE:frozenset(("move","hint","restart")),
    Mode.LAN:frozenset(("move","resign","restart")),
    Mode.PASS_PLAY:frozenset(("move","undo","restart","resign")),
    Mode.ONLINE:frozenset(("move","offer_draw","resign")),
    Mode.REVIEW:frozenset(("previous","next","analyse")),
}

def reconstruct(fen,moves):
    b=chess.Board() if fen in (None,"startpos") else chess.Board(fen)
    if not b.is_valid():raise ValueError("Invalid starting position")
    for move in moves:b.push_uci(move)
    return b

def make_pgn(board,white,black,result="*",event="MicroOS Chess"):
    game=chess.pgn.Game()
    game.setup(board.root())
    game.headers.update({"Event":event,"White":white,"Black":black,"Result":result})
    node=game
    for m in board.move_stack:node=node.add_variation(m)
    return str(game)

class Archive:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS games(id TEXT PRIMARY KEY, mode TEXT NOT NULL,
            white TEXT NOT NULL, black TEXT NOT NULL, result TEXT NOT NULL, pgn TEXT NOT NULL,
            finished REAL NOT NULL, rated INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS resume(slot TEXT PRIMARY KEY,data TEXT NOT NULL);
            """)
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path)
        try:
            with db:yield db
        finally:db.close()
    def set(self,key,value):
        with self.connect() as db:db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",(key,json.dumps(value)))
    def get(self,key,default=None):
        with self.connect() as db:row=db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        return json.loads(row[0]) if row else default
    def save_resume(self,slot,data):
        with self.connect() as db:db.execute("INSERT OR REPLACE INTO resume VALUES (?,?)",(slot,json.dumps(data)))
    def resume(self,slot):
        with self.connect() as db:row=db.execute("SELECT data FROM resume WHERE slot=?",(slot,)).fetchone()
        return json.loads(row[0]) if row else None
    def finish(self,id,mode,board,white,black,result,rated=False):
        if result not in ("1-0","0-1","1/2-1/2"):raise ValueError("Not a completed game")
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO games VALUES (?,?,?,?,?,?,?,?)",(id,mode.value,white,black,result,make_pgn(board,white,black,result),time.time(),int(rated)))
    def history(self,limit=20):
        with self.connect() as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute("SELECT * FROM games ORDER BY finished DESC LIMIT ?",(max(1,min(100,limit)),))]
    def record(self,id):
        with self.connect() as db:
            db.row_factory=sqlite3.Row;row=db.execute("SELECT * FROM games WHERE id=?",(id,)).fetchone()
            return dict(row) if row else None

class LocalSession:
    def __init__(self,mode:Mode,archive:Archive,bot_id="rookie",restore=True):
        if mode not in (Mode.PRACTICE,Mode.PASS_PLAY,Mode.LAN):raise ValueError("Wrong local mode")
        self.mode=mode;self.archive=archive;self.bot_id=bot_id
        self.id=uuid.uuid4().hex;self.board=chess.Board();self.result="*"
        if restore:
            d=archive.resume(mode.value)
            if d:
                self.id=d["id"];self.bot_id=d["bot"];self.board=reconstruct(d["fen"],d["moves"]);self.result=d["result"]
    @property
    def actions(self):
        return CAPABILITIES[self.mode] if self.result=="*" else frozenset(("restart","review"))
    def persist(self):
        self.archive.save_resume(self.mode.value,{"id":self.id,"bot":self.bot_id,"fen":self.board.root().fen(),"moves":[m.uci() for m in self.board.move_stack],"result":self.result})
    def move(self,uci):
        if "move" not in self.actions:raise RuntimeError("Game finished")
        self.board.push_uci(uci)
        outcome=self.board.outcome()
        if outcome:self.complete(outcome.result())
        else:self.persist()
    def undo(self):
        if "undo" not in self.actions:raise RuntimeError("Undo unavailable")
        for _ in range(min(len(self.board.move_stack),2 if self.mode==Mode.PRACTICE and self.board.turn else 1)):self.board.pop()
        self.persist()
    def complete(self,result):
        self.result=result
        name=next((b["name"] for b in BOTS if b["id"]==self.bot_id),"Computer") if self.mode==Mode.PRACTICE else "Phone" if self.mode==Mode.LAN else "Player 2"
        self.archive.finish(self.id,self.mode,self.board,"Player 1",name,result)
        self.persist()

class OnlineMatch:
    """No engine, coaching, puzzle solution, or local undo references.
    The board only changes on authoritative Lichess stream messages."""
    mode=Mode.ONLINE
    def __init__(self,game_id,username):
        self.id=game_id;self.username=username.casefold();self.phase=OnlinePhase.CONNECTING
        self.board=None;self.initial=None;self.color=None;self.pending=None;self.status="created"
        self.players={};self.rated=False;self.clocks=None;self.winner=None
    @property
    def actions(self):
        if self.phase==OnlinePhase.YOUR_TURN:return CAPABILITIES[Mode.ONLINE]
        if self.phase==OnlinePhase.OPPONENT_TURN:return frozenset(("offer_draw","resign"))
        if self.phase==OnlinePhase.FINISHED:return frozenset(("review",))
        return frozenset()
    def disconnect(self):
        if self.phase!=OnlinePhase.FINISHED:self.phase=OnlinePhase.RECONNECTING
    def ingest(self,event):
        kind=event.get("type")
        if kind=="gameFull":
            if event.get("id")!=self.id:raise ValueError("Wrong game")
            if event.get("variant",{}).get("key")!="standard":raise ValueError("Only standard chess supported")
            self.initial=event.get("initialFen","startpos");self.players={x:event[x] for x in ("white","black")}
            colors=[x for x,p in self.players.items() if str(p.get("id","")).casefold()==self.username]
            if len(colors)!=1:raise ValueError("Not this player's game")
            self.color=colors[0]=="white";self.rated=bool(event.get("rated"));state=event["state"]
        elif kind=="gameState":
            if self.initial is None:raise RuntimeError("Full state required")
            state=event
        else:return
        b=reconstruct(self.initial,state["moves"].split())
        status=state["status"]
        previous_pending=self.pending
        self.board=b;self.status=status;self.winner=state.get("winner")
        self.clocks={"white_ms":state.get("wtime"),"black_ms":state.get("btime"),"received":time.monotonic()}
        if status not in ("created","started"):
            self.pending=None;self.phase=OnlinePhase.FINISHED;return
        if status=="created":
            self.pending=None;self.phase=OnlinePhase.WAITING;return
        # A pending action is acknowledged only when the stream contains that
        # move at its submitted ply. A fresh full snapshot after reconnect
        # may show it never arrived; user can retry explicitly.
        if previous_pending:
            ply,uci=previous_pending
            if len(b.move_stack)>ply and b.move_stack[ply].uci()==uci:self.pending=None
            elif kind=="gameFull":self.pending=None
            else:self.phase=OnlinePhase.SUBMITTING;return
        self.phase=OnlinePhase.YOUR_TURN if b.turn==self.color else OnlinePhase.OPPONENT_TURN
    def submit(self,uci,send):
        if "move" not in self.actions or self.board is None:raise RuntimeError("Move unavailable")
        m=self.board.parse_uci(uci)
        self.pending=(len(self.board.move_stack),m.uci());self.phase=OnlinePhase.SUBMITTING
        try:send(self.id,m.uci())
        except Exception:
            # A timeout does not prove the move failed. Never retry silently.
            self.disconnect();raise
    def result(self):
        if self.phase!=OnlinePhase.FINISHED:return "*"
        if self.winner=="white":return "1-0"
        if self.winner=="black":return "0-1"
        if self.status in ("draw","stalemate"):return "1/2-1/2"
        return "*"
    def archive(self,archive):
        result=self.result()
        if result!="*" and self.board is not None:
            archive.finish(self.id,self.mode,self.board,self.players["white"].get("name") or self.players["white"].get("id","White"),self.players["black"].get("name") or self.players["black"].get("id","Black"),result,self.rated)

from dataclasses import dataclass

class PuzzleSession:
    mode=Mode.PUZZLE
    def __init__(self,archive,puzzle_id,fen,solution,restore=True):
        self.archive=archive;self.id=puzzle_id;self.fen=fen
        self.solution=list(solution)
        if not self.solution:raise ValueError("Empty solution")
        reconstruct(fen,self.solution)
        d=archive.resume("puzzle") if restore else None
        self.index=0
        if d and d["id"]==puzzle_id and d["fen"]==fen and d["solution"]==self.solution:
            self.index=int(d["index"])
            if not 0<=self.index<=len(self.solution):raise ValueError("Invalid saved puzzle")
        self.board=reconstruct(fen,self.solution[:self.index])
    @property
    def actions(self):
        return CAPABILITIES[self.mode] if self.index<len(self.solution) else frozenset(("restart",))
    def persist(self):
        self.archive.save_resume("puzzle",{"id":self.id,"fen":self.fen,"solution":self.solution,"index":self.index})
    def hint(self):
        return self.solution[self.index] if "hint" in self.actions else None
    def move(self,uci):
        if "move" not in self.actions:raise RuntimeError("Puzzle finished")
        self.board.parse_uci(uci)
        if uci!=self.solution[self.index]:return False
        self.board.push_uci(uci);self.index+=1
        if self.index<len(self.solution):
            self.board.push_uci(self.solution[self.index]);self.index+=1
        self.persist();return True
    def restart(self):
        self.index=0;self.board=reconstruct(self.fen,[]);self.persist()

class ReviewSession:
    mode=Mode.REVIEW
    def __init__(self,archive,id):
        record=archive.record(id)
        if not record:raise ValueError("Completed game required")
        game=chess.pgn.read_game(io.StringIO(record["pgn"]))
        if not game or game.errors:raise ValueError("Invalid archived game")
        self.moves=list(game.mainline_moves());self.board=game.board();self.index=0
    @property
    def actions(self):
        return frozenset(("analyse",))|(frozenset(("previous",)) if self.index else frozenset())|(frozenset(("next",)) if self.index<len(self.moves) else frozenset())
    def step(self,direction):
        if direction==1 and "next" in self.actions:self.board.push(self.moves[self.index]);self.index+=1
        elif direction==-1 and "previous" in self.actions:self.board.pop();self.index-=1

class Page(str,Enum):
    HOME="home"
    BOTS="bots"
    PRACTICE="practice"
    PUZZLE="puzzle"
    PASS_PLAY="pass_play"
    ONLINE_LOBBY="online_lobby"
    ONLINE_GAME="online_game"
    FRIENDS="friends"
    PROFILE="profile"
    HISTORY="history"
    REVIEW="review"
    SETTINGS="settings"

class AppRouter:
    """Single source of truth for navigation and coaching availability."""
    def __init__(self):
        self.page=Page.HOME;self.online=None
    def attach_online(self,match):
        if self.online_active:raise RuntimeError("Finish the existing online game first")
        self.online=match;self.page=Page.ONLINE_GAME
    @property
    def online_active(self):
        return self.online is not None and self.online.phase!=OnlinePhase.FINISHED
    def navigate(self,page):
        page=Page(page)
        if self.online_active and page not in (Page.ONLINE_GAME,Page.PROFILE):
            raise RuntimeError("Return to or finish your active online game")
        if page==Page.ONLINE_GAME and self.online is None:raise RuntimeError("No online game")
        self.page=page
    @property
    def coaching_allowed(self):
        return not self.online_active and self.page in (Page.PRACTICE,Page.PUZZLE,Page.REVIEW)
