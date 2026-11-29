from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"deps"))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from core import *
def full(moves="",status="started",winner=None):
    return {"type":"gameFull","id":"game1234","variant":{"key":"standard"},"initialFen":"startpos","white":{"id":"alice","name":"Alice"},"black":{"id":"bob","name":"Bob"},"rated":True,"state":{"moves":moves,"status":status,"winner":winner,"wtime":600000,"btime":600000}}
class Tests(unittest.TestCase):
    def test_local_resume_and_archive(self):
        with tempfile.TemporaryDirectory() as t:
            a=Archive(Path(t)/"chess.sqlite")
            s=LocalSession(Mode.PASS_PLAY,a);s.move("f2f3");s.move("e7e5")
            s=LocalSession(Mode.PASS_PLAY,a);self.assertEqual(len(s.board.move_stack),2)
            s.move("g2g4");s.move("d8h4");self.assertEqual(s.result,"0-1")
            self.assertEqual(len(a.history()),1);self.assertIn("Qh4#",a.history()[0]["pgn"])
            s.complete("0-1");self.assertEqual(len(a.history()),1)
            self.assertIsNone(a.resume("practice"))
    def test_online_isolation(self):
        o=OnlineMatch("game1234","alice");o.ingest(full())
        self.assertEqual(o.phase,OnlinePhase.YOUR_TURN)
        self.assertFalse({"hint","undo","analyse","restart"}&o.actions)
        self.assertFalse(hasattr(o,"engine"))
        calls=[];o.submit("e2e4",lambda *args:calls.append(args))
        self.assertEqual(len(o.board.move_stack),0);self.assertEqual(o.phase,OnlinePhase.SUBMITTING)
        with self.assertRaises(RuntimeError):o.submit("d2d4",lambda *a:None)
        o.ingest({"type":"gameState","moves":"e2e4","status":"started"})
        self.assertEqual(o.phase,OnlinePhase.OPPONENT_TURN)
        o.disconnect();self.assertFalse(o.actions)
        o.ingest(full("e2e4 e7e5"));self.assertEqual(o.phase,OnlinePhase.YOUR_TURN)
    def test_unknown_submit_reconnect(self):
        o=OnlineMatch("game1234","alice");o.ingest(full())
        def fail(*a):raise TimeoutError()
        with self.assertRaises(TimeoutError):o.submit("e2e4",fail)
        self.assertEqual(o.phase,OnlinePhase.RECONNECTING);self.assertFalse(o.actions)
        o.ingest(full());self.assertEqual(o.phase,OnlinePhase.YOUR_TURN)
    def test_online_finish(self):
        with tempfile.TemporaryDirectory() as t:
            a=Archive(Path(t)/"a.sqlite");o=OnlineMatch("game1234","bob")
            o.ingest(full("f2f3 e7e5 g2g4 d8h4","mate","black"))
            self.assertEqual(o.actions,frozenset(("review",)));o.archive(a);o.archive(a)
            self.assertEqual(a.history()[0]["rated"],1);self.assertEqual(a.history()[0]["result"],"0-1")
            self.assertEqual(len(a.history()),1)
    def test_reject_wrong_game_and_variant(self):
        o=OnlineMatch("game1234","alice");f=full();f["id"]="other"
        with self.assertRaises(ValueError):o.ingest(f)
        f=full();f["variant"]["key"]="atomic"
        with self.assertRaises(ValueError):o.ingest(f)
    def test_puzzle_resume_and_review(self):
        with tempfile.TemporaryDirectory() as t:
            a=Archive(Path(t)/"a.sqlite")
            p=PuzzleSession(a,"test",chess.STARTING_FEN,["e2e4","e7e5","g1f3"])
            self.assertFalse(p.move("d2d4"));self.assertEqual(p.index,0)
            self.assertTrue(p.move("e2e4"));self.assertEqual(p.index,2)
            p=PuzzleSession(a,"test",chess.STARTING_FEN,["e2e4","e7e5","g1f3"])
            self.assertEqual(p.hint(),"g1f3");self.assertTrue(p.move("g1f3"));self.assertNotIn("hint",p.actions)
            s=LocalSession(Mode.PASS_PLAY,a)
            for m in ["f2f3","e7e5","g2g4","d8h4"]:s.move(m)
            review=ReviewSession(a,s.id);review.step(1);review.step(-1)
            self.assertEqual(review.board.fen(),chess.Board().fen())
    def test_router_blocks_coaching(self):
        r=AppRouter();r.navigate(Page.PRACTICE);self.assertTrue(r.coaching_allowed)
        o=OnlineMatch("game1234","alice");r.attach_online(o)
        for p in (Page.PRACTICE,Page.PUZZLE,Page.REVIEW,Page.BOTS):
            with self.assertRaises(RuntimeError):r.navigate(p)
        self.assertFalse(r.coaching_allowed)
        o.ingest(full("f2f3 e7e5 g2g4 d8h4","mate","black"))
        r.navigate(Page.REVIEW);self.assertTrue(r.coaching_allowed)

if __name__=="__main__":unittest.main(verbosity=2)
