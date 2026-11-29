"""Native chess host and private LAN phone seat. No external listener or public tunneling."""
from pathlib import Path
import sys, json, time, secrets, threading, os, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT/"deps"),str(ROOT/"native"),str(ROOT),str(Path(__file__).parent)]
import chess,serial
from core import Archive,LocalSession,Mode,make_pgn,BOTS
from usb_bridge import PacedTeacher,state as teacher_state
ADDR=os.environ.get("CHESS_LAN_IP","127.0.0.1")
PORT=8877
WEB=Path(__file__).parent/"web"
ASSETS=ROOT/"native"/"assets"
def coord(s):return -1 if s is None else (7-chess.square_rank(s))*16+chess.square_file(s)
def pieces(b):return "".join(b.piece_at(chess.square(f,7-r)).symbol() if b.piece_at(chess.square(f,7-r)) else "." for r in range(8) for f in range(8))
class App:
    def __init__(self,db):
        self.lock=threading.RLock()
        self.archive=Archive(db);self.token=self.archive.get("phone_key") or secrets.token_urlsafe(9);self.archive.set("phone_key",self.token)
        self.local=LocalSession(Mode.LAN,self.archive);self.teacher=PacedTeacher()
        self.practice_id=uuid.uuid4().hex;self.restore_practice()
        self.mode=self.archive.get("page","home")
        if self.mode not in ("home","lan","practice","puzzle","bots"):self.mode="home"
        if self.mode=="puzzle":self.mode="home"
        self.selected=None;self.promotions=[];self.msg="Choose a game mode";self.rev=0;self.last_phone=0;self.gadget_seen=0
    def restore_practice(self):
        d=self.archive.resume("practice_v3")
        if d:
            try:
                self.teacher.board=chess.Board(d["fen"])
                for m in d["moves"]:self.teacher.board.push_uci(m)
                self.teacher.level=d["level"];self.practice_id=d["id"]
                if not self.teacher.board.is_game_over() and not self.teacher.board.turn:self.teacher.computer()
            except Exception:self.teacher.reset()
    def persist_practice(self):
        t=self.teacher
        if t.mode!="practice":return
        b=t.board
        self.archive.save_resume("practice_v3",{"id":self.practice_id,"fen":b.root().fen(),"moves":[m.uci() for m in b.move_stack],"level":t.level})
        out=b.outcome()
        if out:self.archive.finish(self.practice_id,Mode.PRACTICE,b,"Gadget",BOTS[t.level]["name"],out.result())
    def setmode(self,m):
        if self.mode=="practice":self.persist_practice()
        self.mode=m;self.selected=None;self.promotions=[];self.archive.set("page",m);self.rev+=1
    def local_msg(self):
        if self.local.result!="*":return {"1-0":"Gadget wins!","0-1":"Phone wins!","1/2-1/2":"Draw."}[self.local.result]
        return "Your turn" if self.local.board.turn else "Phone's turn"
    def local_move(self,uci,white):
        if self.mode!="lan" or self.local.result!="*" or self.local.board.turn!=white:raise ValueError("Not your turn")
        self.local.move(uci);self.selected=None;self.promotions=[];self.rev+=1;self.msg=self.local_msg()
    def phone_state(self):
        b=self.local.board
        active=self.mode=="lan"
        return {"active":active,"id":self.local.id,"rev":self.rev,"board":pieces(b),"turn":"white" if b.turn else "black","result":self.local.result,
          "legal":[m.uci() for m in b.legal_moves] if active and not b.turn and self.local.result=="*" else [],
          "last":b.peek().uci() if b.move_stack else "","moves":self.move_text(b),
          "gadget":time.monotonic()-self.gadget_seen<6,"message":self.local_msg() if active else "Select Local vs phone on gadget"}
    @staticmethod
    def move_text(b):
        tmp=b.root();out=[]
        for m in b.move_stack:
            if tmp.turn:out.append(str(tmp.fullmove_number)+".")
            out.append(tmp.san(m));tmp.push(m)
        return " ".join(out)
    def phone_move(self,req):
        if req.get("id")!=self.local.id or req.get("rev")!=self.rev:raise ValueError("Position changed. Try again.")
        if not isinstance(req.get("move"),str):raise ValueError("Move required")
        self.local_move(req["move"],False)
    def tick(self):
        if self.mode=="practice" and self.teacher.mode=="practice" and self.teacher.tick():self.persist_practice()
    def native_state(self):
        mode=self.mode
        if mode in ("practice","puzzle"):
            t=self.teacher;d=teacher_state(t)
            labels=["Modes",BOTS[t.level]["name"],"Hint","Retry" if d["retry"] else "Undo","New game"] if mode=="practice" else ["Modes","Daily puzzle","Hint","","New puzzle"]
            d.update({"labels":labels,"title":"Practice" if mode=="practice" else "Lichess puzzle","menu":False,"msg":t.message[:120]})
            return d
        b=self.local.board if mode=="lan" else chess.Board()
        labels=["Modes","New game","","","Resign"] if mode=="lan" else ["Play bots","Local vs phone","Lichess puzzle","Online (setup)","History"]
        if mode=="bots":labels=[x["name"] for x in BOTS]+["Back"]
        targets=[coord(m.to_square) for m in b.legal_moves if m.from_square==self.selected] if mode=="lan" and b.turn and self.local.result=="*" else []
        d={"b":pieces(b),"flip":False,"sel":coord(self.selected),"hf":-1,"ht":-1,"level":0,"msg":self.msg[:120],"promotion":bool(self.promotions),"targets":targets,"retry":False,"thinking":False,"labels":labels,"title":"Local match" if mode=="lan" else "Choose opponent" if mode=="bots" else "Chess Academy","menu":mode in ("home","bots")}
        if mode=="lan":d["msg"]=(self.local_msg()+" | "+("Phone connected" if time.monotonic()-self.last_phone<8 else "Code: "+self.token))[:120]
        return d
    def tap(self,x,y):
        if self.promotions and x>=210 and 34<=y<152:
            i=(y-34)//30
            if i<len(self.promotions):self.local_move(self.promotions[i].uci(),True)
            return
        if self.mode in ("practice","puzzle") and self.teacher.promotions:
            if x>=210 and 34<=y<152:self.teacher.tap(x,34+((y-34)//30)*25+10);self.persist_practice()
            return
        slot=next((i for i in range(5) if 34+i*30<=y<62+i*30),-1) if x>=210 else -1
        if self.mode in ("home","bots"):
            if self.mode=="home":
                if slot==0:self.setmode("bots");self.msg="Choose difficulty"
                elif slot==1:self.setmode("lan")
                elif slot==2:
                    self.teacher.due=None;self.teacher.prepare=False
                    self.persist_practice();self.teacher.load_puzzle();self.setmode("puzzle")
                elif slot==3:self.msg="Lichess sign-in needed"
                elif slot==4:self.msg=str(len(self.archive.history(100)))+" saved games"
            else:
                if 0<=slot<4:
                    if self.teacher.mode!="practice":self.teacher.reset();self.restore_practice()
                    self.teacher.level=slot;self.setmode("practice");self.persist_practice()
                elif slot==4:self.setmode("home")
            return
        if slot==0:self.setmode("home");self.msg="Choose a game mode";return
        if self.mode=="lan":
            if slot==1:
                if self.local.result!="*" or not self.local.board.move_stack:
                    self.local=LocalSession(Mode.LAN,self.archive,restore=False);self.local.persist();self.selected=None;self.rev+=1
                else:self.msg="Finish or resign first"
            elif slot==4 and self.local.result=="*":
                self.local.complete("0-1");self.selected=None;self.promotions=[];self.rev+=1
            if x>=210 or self.local.result!="*" or not self.local.board.turn:return
            if not(4<=x<204 and 34<=y<234):return
            b=self.local.board;s=chess.square((x-4)//25,7-(y-34)//25)
            p=b.piece_at(s)
            if p and p.color:self.selected=None if self.selected==s else s;return
            moves=[m for m in b.legal_moves if m.from_square==self.selected and m.to_square==s]
            if len(moves)>1:self.promotions=sorted(moves,key=lambda m:[5,4,3,2].index(m.promotion))
            elif moves:self.local_move(moves[0].uci(),True)
            return
        t=self.teacher
        if self.mode=="practice":
            if slot==1:
                if t.due is None:t.level=(t.level+1)%4;t.message=BOTS[t.level]["name"]
            elif slot==4:t.reset();self.practice_id=uuid.uuid4().hex
            elif slot in (2,3) or x<210:t.tap(x,y)
            self.persist_practice()
        else:
            if slot in (1,4):t.load_puzzle()
            elif slot==2 or x<210:t.tap(x,y)

class Handler(BaseHTTPRequestHandler):
    server_version="MicroOSChess/3"
    def log_message(self,*a):pass
    def reply(self,status,data,mime="application/json"):
        if not isinstance(data,bytes):data=json.dumps(data,separators=(",",":")).encode()
        self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer");self.end_headers();self.wfile.write(data)
    def auth(self):
        return secrets.compare_digest(self.headers.get("Authorization",""),"Bearer "+self.server.app.token)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=="/":return self.reply(200,(WEB/"index.html").read_bytes(),"text/html; charset=utf-8")
        if path=="/app.js":return self.reply(200,(WEB/"app.js").read_bytes(),"application/javascript")
        if path.startswith("/piece/"):
            n=path.split("/")[-1]
            if n in [c+p+".png" for c in "wb" for p in "PNBRQK"]:return self.reply(200,(ASSETS/n).read_bytes(),"image/png")
        if path=="/api/state":
            if not self.auth():return self.reply(401,{"error":"Open the paired link"})
            with self.server.app.lock:
                self.server.app.last_phone=time.monotonic()
                return self.reply(200,self.server.app.phone_state())
        return self.reply(404,{"error":"Not found"})
    def do_POST(self):
        if urlsplit(self.path).path!="/api/move":return self.reply(404,{"error":"Not found"})
        if not self.auth():return self.reply(401,{"error":"Not paired"})
        if self.headers.get("Origin") not in ("http://"+ADDR+":"+str(PORT),None):return self.reply(403,{"error":"Wrong origin"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=512:raise ValueError("Invalid body")
            d=json.loads(self.rfile.read(n))
            with self.server.app.lock:
                self.server.app.phone_move(d)
                return self.reply(200,self.server.app.phone_state())
        except (ValueError,TypeError,KeyError):return self.reply(409,{"error":"Move rejected or stale position"})
def serial_loop(app):
    while True:
        try:
            with serial.Serial(port=None,baudrate=115200,timeout=.12,write_timeout=1,dsrdtr=False,rtscts=False) as ser:
                ser.dtr=False;ser.rts=False;ser.port=os.getenv("CHESS_SERIAL_PORT","COM6");ser.open()
                print("Chess serial connected",flush=True);last=""
                while True:
                    line=ser.readline(1024).decode("ascii","ignore").strip()
                    with app.lock:
                        if line=="PING" or line.startswith("CHESS_NATIVE_READY") or line.startswith("T "):app.gadget_seen=time.monotonic()
                        if line.startswith("T "):
                            try:
                                _,x,y=line.split();x=int(x);y=int(y)
                                if 0<=x<320 and 0<=y<240:app.tap(x,y)
                            except Exception as e:app.msg="Action unavailable";print("Tap error",type(e).__name__,flush=True)
                        app.tick();payload=json.dumps(app.native_state(),separators=(",",":"))
                        if payload!=last or line=="PING" or line.startswith("CHESS_NATIVE_READY") or line.startswith("T "):
                            ser.write((payload+"\n").encode("ascii"));last=payload
        except (OSError,serial.SerialException) as e:print("USB reconnect",type(e).__name__,flush=True);time.sleep(2)
def main():
    app=App(Path(__file__).parent/"chess.sqlite")
    server=ThreadingHTTPServer((ADDR,PORT),Handler);server.app=app
    threading.Thread(target=serial_loop,args=(app,),daemon=True).start()
    print("LAN chess ready",ADDR,PORT,flush=True)
    try:server.serve_forever()
    finally:app.teacher.close();server.server_close()
if __name__=="__main__":main()
