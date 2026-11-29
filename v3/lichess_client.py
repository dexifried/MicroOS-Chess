"""Official Lichess Board API transport. Token supplied by an authenticated caller.
No calls on import; never log the token or request headers."""
from __future__ import annotations
from contextlib import contextmanager
import urllib.request,urllib.parse,urllib.error,json,re,time,threading

def part(s):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}",s):raise ValueError("Invalid identifier")
    return urllib.parse.quote(s,safe="")

class LichessClient:
    def __init__(self,token,opener=urllib.request.urlopen):
        if not token or any(c.isspace() for c in token):raise ValueError("Authorization required")
        self._token=token;self._open=opener
        self._lock=threading.Lock();self._retry_at=0
    @contextmanager
    def _response(self,path,form=None,stream=False,accept=None):
        data=None if form is None else urllib.parse.urlencode(form).encode()
        req=urllib.request.Request("https://lichess.org"+path,data=data,headers={
            "Authorization":"Bearer "+self._token,"User-Agent":"MicroOS-Chess/3.0",
            "Accept":accept or ("application/x-ndjson" if stream else "application/json")})
        # Serialize establishment of requests, not the lifespan of event streams.
        # Persistent streams must coexist with outgoing moves.
        with self._lock:
            if time.monotonic()<self._retry_at:raise RuntimeError("Lichess rate limit cooldown")
            try:r=self._open(req,timeout=45 if stream else 12)
            except urllib.error.HTTPError as e:
                if e.code==429:self._retry_at=time.monotonic()+60
                raise RuntimeError("Lichess HTTP "+str(e.code)) from None
        try:yield r
        finally:r.close()
    def _json(self,path,form=None):
        with self._response(path,form) as r:
            data=r.read(2_000_001)
            if len(data)>2_000_000:raise RuntimeError("Response too large")
            return json.loads(data)
    @contextmanager
    def _stream(self,path,form=None):
        with self._response(path,form,True) as r:
            def events():
                for line in r:
                    if len(line)>2_000_000:raise RuntimeError("Event too large")
                    if line.strip():yield json.loads(line)
            yield events()
    def account(self):return self._json("/api/account")
    def user(self,name):return self._json("/api/user/"+part(name))
    def following(self):
        return self._stream("/api/rel/following")
    def follow(self,name):return self._json("/api/rel/follow/"+part(name),{})
    def unfollow(self,name):return self._json("/api/rel/unfollow/"+part(name),{})
    def events(self):return self._stream("/api/stream/event")
    def game(self,id):return self._stream("/api/board/game/stream/"+part(id))
    def move(self,id,uci):
        if not re.fullmatch(r"[a-h][1-8][a-h][1-8][qrbn]?",uci):raise ValueError("Invalid UCI")
        return self._json("/api/board/game/"+part(id)+"/move/"+uci,{})
    def resign(self,id):return self._json("/api/board/game/"+part(id)+"/resign",{})
    def draw(self,id,accept):return self._json("/api/board/game/"+part(id)+"/draw/"+("yes" if accept else "no"),{})
    def challenge(self,name,minutes=10,increment=5,rated=False):
        if (minutes,increment) not in ((5,3),(10,5),(15,10),(30,0)):raise ValueError("Unsupported time control")
        return self._json("/api/challenge/"+part(name),{"clock.limit":minutes*60,"clock.increment":increment,"rated":str(bool(rated)).lower(),"variant":"standard","color":"random"})
    def accept(self,id):return self._json("/api/challenge/"+part(id)+"/accept",{})
    def decline(self,id):return self._json("/api/challenge/"+part(id)+"/decline",{})
    def seek(self,minutes=10,increment=5,rated=False):
        if (minutes,increment) not in ((10,5),(15,10),(30,0)):raise ValueError("Public rapid/classical only")
        return self._response("/api/board/seek",{"time":minutes,"increment":increment,"rated":str(bool(rated)).lower(),"variant":"standard","color":"random"},stream=True,accept="text/plain")
