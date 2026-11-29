from pathlib import Path
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lan_host import App
import chess
with tempfile.TemporaryDirectory() as t:
 a=App(Path(t)/"test.sqlite");a.setmode("lan")
 assert a.native_state()["labels"][2:4]==["",""]
 try:a.phone_move({"id":a.local.id,"rev":a.rev,"move":"e7e5"});raise AssertionError("black moved first")
 except ValueError:pass
 a.tap(116,196);a.tap(116,146)
 assert a.local.board.peek().uci()=="e2e4"
 s=a.phone_state();assert s["turn"]=="black" and "e7e5" in s["legal"]
 a.phone_move({"id":s["id"],"rev":s["rev"],"move":"e7e5"})
 assert a.local.board.peek().uci()=="e7e5" and a.native_state()["b"].count(".")==32
 try:a.phone_move({"id":s["id"],"rev":s["rev"],"move":"d7d5"});raise AssertionError("stale move")
 except ValueError:pass
 b=App(Path(t)/"test.sqlite");assert len(b.local.board.move_stack)==2 and b.mode=="lan"
 b.setmode("home");assert not b.phone_state()["active"]
 a.teacher.close();b.teacher.close()
print("PASS: gadget White, phone Black, turn enforcement, stale requests, resume, no hints/undo")
