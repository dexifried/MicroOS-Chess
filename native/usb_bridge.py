"""USB native chess bridge: nonblocking randomized opponent pacing."""
from pathlib import Path
import sys,json,time,random,os
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from chess_teacher import Teacher
import chess,serial

class PacedTeacher(Teacher):
    def __init__(self):
        super().__init__()
        self.due=None
        self.choice=None
        self.before=None
        self.prepare=False
    def reset(self):
        self.due=self.choice=self.before=None
        self.prepare=False
        super().reset()
    def computer(self):
        if self.result():return
        self.before=self.message
        self.message="Computer thinking..."
        self.due=time.monotonic()+random.uniform(2,10)
        self.prepare=True
        self.choice=None
        self.selected=self.hint=None
        self.promotions=[]
    def tick(self):
        if self.due is None:return False
        if self.prepare:
            self.prepare=False
            try:
                e=self.get_engine()
                e.configure({"Skill Level":[0,5,12,20][self.level]})
                if self.level==0 and random.random()<.65:
                    opts=e.analyse(self.board,chess.engine.Limit(time=.25),multipv=min(8,self.board.legal_moves.count()))
                    self.choice=random.choice(opts)["pv"][0]
                else:self.choice=e.play(self.board,chess.engine.Limit(time=.18)).move
            except Exception:
                self.due=None;self.message="Engine unavailable. Tap Retry.";return True
        if time.monotonic()<self.due:return False
        self.due=None
        m=self.choice;self.choice=None
        if m not in self.board.legal_moves:self.message="Engine error. Tap Retry.";return True
        name=self.board.san(m);self.board.push(m)
        self.message=(self.before or "Your turn.")+" | Bot: "+name
        self.result()
        return True
    def tap(self,x,y):
        if self.due is not None:
            if x>=210 and 34<=y<62:self.reset()
            return
        super().tap(x,y)

def coord(s):return -1 if s is None else (7-chess.square_rank(s))*16+chess.square_file(s)
def state(t):
    squares=[chess.square(f if t.color else 7-f,7-r if t.color else r) for r in range(8) for f in range(8)]
    return {"b":"".join(t.board.piece_at(s).symbol() if t.board.piece_at(s) else "." for s in squares),
        "flip":not t.color,"sel":coord(t.selected),"hf":coord(t.hint.from_square if t.hint else None),"ht":coord(t.hint.to_square if t.hint else None),
        "level":t.level,"msg":t.message[:140],"promotion":bool(t.promotions),
        "targets":list({coord(m.to_square) for m in t.board.legal_moves if m.from_square==t.selected}),
        "retry":t.due is None and t.board.turn!=t.color and t.mode=="practice","puzzle":t.mode=="puzzle","thinking":t.due is not None}
def send(ser,t):
    ser.write((json.dumps(state(t),separators=(",",":"))+"\n").encode("ascii"))
def run():
    t=PacedTeacher()
    try:
        while True:
            try:
                with serial.Serial(port=None,baudrate=115200,timeout=.12,write_timeout=1,dsrdtr=False,rtscts=False) as ser:
                    ser.dtr=False;ser.rts=False;ser.port=os.getenv("CHESS_SERIAL_PORT","COM6");ser.open();seen=False
                    print("Chess serial connected",flush=True)
                    while True:
                        line=ser.readline(1024).decode("ascii","ignore").strip()
                        if line=="PING" or line.startswith("CHESS_NATIVE_READY"):
                            if not seen:print("Native heartbeat received",flush=True);seen=True
                            send(ser,t)
                        elif line.startswith("T "):
                            try:
                                _,x,y=line.split();x=int(x);y=int(y)
                                if not(0<=x<320 and 0<=y<240):continue
                                if t.promotions and x>=210 and 34<=y<152:y=34+((y-34)//30)*25+10
                                t.tap(x,y);send(ser,t)
                                print("Touch",x,y,"plies",len(t.board.move_stack),"thinking",t.due is not None,flush=True)
                            except Exception as exc:print("Touch error",type(exc).__name__,flush=True)
                        if t.tick():
                            send(ser,t);print("Opponent played, plies",len(t.board.move_stack),flush=True)
            except (serial.SerialException,OSError) as exc:
                print("Serial reconnect",type(exc).__name__,flush=True);time.sleep(2)
    finally:t.close()
if __name__=="__main__":run()
