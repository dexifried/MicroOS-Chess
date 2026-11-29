from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from usb_bridge import PacedTeacher,state
import chess
from unittest.mock import patch
t=PacedTeacher()
try:
 t.get_engine()
 for delay in (2.0,6.0,10.0):
  t.reset()
  with patch("usb_bridge.random.uniform",return_value=delay):
   start=time.monotonic();t.move(chess.Move.from_uci("e2e4"))
  assert len(t.board.move_stack)==1 and state(t)["thinking"] and abs(t.due-start-delay)<.1
  assert not t.tick()
  assert len(t.board.move_stack)==1 and t.choice in t.board.legal_moves
  t.due=time.monotonic()-0.001
  assert t.tick() and len(t.board.move_stack)==2 and not state(t)["thinking"]
 t.reset();t.move(chess.Move.from_uci("e2e4"));t.tap(230,45)
 assert t.due is None and len(t.board.move_stack)==0
 print("PASS: 2,6,10-second schedules, legal Stockfish replies, nonblocking state, cancellation")
finally:t.close()
