"""MicroOS Chess Academy: local rules, Stockfish practice and Lichess daily puzzle."""
import os, sys, io, json, random, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "deps"))
import chess, chess.engine, chess.pgn
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
PIECES = dict(zip("KQRBNPkqrbnp", "♔♕♖♗♘♙♚♛♜♝♞♟"))
NAMES = {1:"pawn",2:"knight",3:"bishop",4:"rook",5:"queen",6:"king"}
VALUES = {1:1,2:3,3:3,4:5,5:9,6:0}
class Teacher:
    def __init__(self, engine_path=None):
        self.engine_path = engine_path or os.getenv("MICROOS_STOCKFISH") or next(iter(ROOT.glob("engine/**/*.exe")), None)
        self.engine = None
        self.level = 0
        self.board = chess.Board()
        self.mode = "practice"
        self.color = chess.WHITE
        self.selected = self.hint = None
        self.promotions = []
        self.solution = []
        self.message = "Tap a piece, then a green dot."
    def close(self):
        if self.engine:
            self.engine.quit()
            self.engine = None
    def get_engine(self):
        if not self.engine:
            if not self.engine_path:
                raise RuntimeError("Stockfish not installed")
            self.engine = chess.engine.SimpleEngine.popen_uci(str(self.engine_path), timeout=5)
            self.engine.configure({"Threads":1,"Hash":16})
        return self.engine
    def reset(self):
        self.board = chess.Board()
        self.color = chess.WHITE
        self.mode = "practice"
        self.solution = []
        self.selected = self.hint = None
        self.promotions = []
        self.message = "Develop pieces and protect your king."
    def result(self):
        outcome = self.board.outcome(claim_draw=False)
        if outcome:
            self.message = "Draw!" if outcome.winner is None else ("You win!" if outcome.winner == self.color else "Computer wins.")
            return True
        return False
    def computer(self):
        if self.result(): return
        try:
            e = self.get_engine()
            e.configure({"Skill Level":[0,5,12,20][self.level]})
            # Skill 0 is still hard for a new player. Pick a plausible non-best move sometimes.
            if self.level == 0 and random.random() < .65:
                opts = e.analyse(self.board, chess.engine.Limit(depth=5), multipv=min(8,self.board.legal_moves.count()))
                choice = random.choice(opts)["pv"][0]
            else:
                choice = e.play(self.board, chess.engine.Limit(time=.18)).move
            name = self.board.san(choice)
            self.board.push(choice)
            self.message += " | Bot: " + name
            self.result()
        except Exception:
            self.message = "Engine unavailable. Tap Retry."
    def load_puzzle(self, data=None):
        if data is None:
            req = urllib.request.Request("https://lichess.org/api/puzzle/daily", headers={"User-Agent":"MicroOS-ChessAcademy/1.0","Accept":"application/json"})
            with urllib.request.urlopen(req, timeout=6) as r: data=json.load(r)
        game=chess.pgn.read_game(io.StringIO(data["game"]["pgn"]))
        if not game or game.errors: raise ValueError("Bad puzzle PGN")
        b=game.board()
        for i,m in enumerate(game.mainline_moves()):
            if i >= data["puzzle"]["initialPly"] + 1: break
            b.push(m)
        moves=data["puzzle"]["solution"]
        check=b.copy()
        for m in moves: check.push_uci(m)
        if not moves: raise ValueError("Empty puzzle")
        self.board=b; self.color=b.turn; self.solution=list(moves); self.mode="puzzle"
        self.selected=self.hint=None; self.promotions=[]
        self.message="Lichess daily: find the best move."
    def move(self,m):
        if m not in self.board.legal_moves: return
        if self.mode=="puzzle":
            if not self.solution: return
            if m.uci()!=self.solution[0]:
                self.message="Not quite. Try another move."
                self.selected=self.hint=None
                return
            self.board.push(m); self.solution.pop(0)
            if self.solution: self.board.push_uci(self.solution.pop(0))
            self.message="Correct! Keep going." if self.solution else "Puzzle solved!"
        else:
            piece=self.board.piece_at(m.from_square)
            cap=self.board.piece_at(m.to_square)
            san=self.board.san(m)
            self.board.push(m)
            if cap: self.message="Captured a "+NAMES[cap.piece_type]+"."
            elif self.board.is_check(): self.message="Check! King must respond."
            elif piece.piece_type in (2,3) and self.board.fullmove_number<8: self.message="Good idea: develop your "+NAMES[piece.piece_type]+"."
            else: self.message="Played "+san+". Watch for threats."
            self.computer()
        self.selected=self.hint=None; self.promotions=[]
    def suggest(self):
        if self.board.turn!=self.color or self.board.is_game_over(): return
        try:
            if self.mode=="puzzle":
                m=chess.Move.from_uci(self.solution[0])
            else:
                e=self.get_engine()
                e.configure({"Skill Level":20})
                m=e.play(self.board,chess.engine.Limit(time=.25)).move
            self.hint=m
            self.message="Try "+self.board.san(m)+": "+NAMES[self.board.piece_type_at(m.from_square)]+" to "+chess.square_name(m.to_square)+"."
        except Exception: self.message="No hint available."
    def tap(self,x,y):
        if x>=210:
            if self.promotions and 34<=y<134:
                i=(y-34)//25
                if i<len(self.promotions): self.move(self.promotions[i])
                return
            if 34<=y<62: self.reset()
            elif 64<=y<92:
                self.level=(self.level+1)%4
                self.message="Difficulty changed."
            elif 94<=y<122: self.suggest()
            elif 124<=y<152:
                if self.mode=="practice":
                    if self.board.turn!=self.color: self.computer()
                    elif len(self.board.move_stack)>=2:
                        self.board.pop(); self.board.pop(); self.selected=self.hint=None; self.message="Try another move."
            elif 154<=y<182:
                try: self.load_puzzle()
                except Exception: self.message="Puzzle unavailable. Try later."
            return
        if not (4<=x<204 and 34<=y<234) or self.board.turn!=self.color or self.board.is_game_over() or self.promotions: return
        if self.mode=="puzzle" and not self.solution: return
        f=(x-4)//25; r=(y-34)//25
        s=chess.square(f if self.color else 7-f, 7-r if self.color else r)
        p=self.board.piece_at(s)
        if p and p.color==self.color:
            self.selected=s if self.selected!=s else None; self.hint=None
            if self.selected is not None: self.message="Your "+NAMES[p.piece_type]+". Green dots are legal moves."
            return
        options=[m for m in self.board.legal_moves if m.from_square==self.selected and m.to_square==s]
        if len(options)>1:
            self.promotions=sorted(options,key=lambda m:[5,4,3,2].index(m.promotion)); self.message="Choose promotion."
        elif options: self.move(options[0])
        else: self.message="That move is not legal."
    def render(self):
        im=Image.new("RGB",(320,240),"#141b20"); d=ImageDraw.Draw(im)
        font=ImageFont.truetype("C:/Windows/Fonts/seguisym.ttf",24)
        small=ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf",11)
        bold=ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf",12)
        def txt(x,y,t,fill="#ffffff",f=small): d.text((x,y),t,font=f,fill=fill)
        txt(48,7,"CHESS ACADEMY",f=bold)
        targets={m.to_square for m in self.board.legal_moves if m.from_square==self.selected}
        for r in range(8):
            for f in range(8):
                s=chess.square(f if self.color else 7-f,7-r if self.color else r)
                x=4+25*f; y=34+25*r
                c="#eeeed2" if (r+f)%2==0 else "#769656"
                if s==self.selected: c="#e8c44d"
                if self.hint and s in (self.hint.from_square,self.hint.to_square): c="#e8c44d"
                d.rectangle((x,y,x+24,y+24),fill=c)
                p=self.board.piece_at(s)
                if p:
                    d.text((x+12,y+12),PIECES[p.symbol()],font=font,anchor="mm",fill="#fffdf5" if p.color else "#202728",stroke_width=1,stroke_fill="#353535" if p.color else "#f4f4dc")
                if s in targets: d.ellipse((x+9,y+9,x+15,y+15),fill="#126a34")
        labels=["New game",["Beginner","Easy","Medium","Strong"][self.level],"Hint","Retry" if self.board.turn!=self.color else "Undo","Daily puzzle"]
        if self.promotions: labels=["Queen","Rook","Bishop","Knight"]
        for i,t in enumerate(labels):
            y=34+i*(25 if self.promotions else 30)
            d.rounded_rectangle((210,y,315,y+27 if not self.promotions else y+24),radius=5,fill="#385b49")
            txt(216,y+6,t,f=bold)
        text=self.message; lines=[]; line=""
        for word in text.split():
            n=(line+" "+word).strip()
            if d.textlength(n,font=small)>103:
                lines.append(line); line=word
            else: line=n
        if line: lines.append(line)
        for i,l in enumerate(lines[:4]): txt(211,184+i*12,l)
        out=io.BytesIO(); im.save(out,format="JPEG",quality=82); return out.getvalue()
