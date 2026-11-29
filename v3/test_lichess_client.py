import unittest,sys,io,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lichess_client import LichessClient
class Tests(unittest.TestCase):
    def test_requests(self):
        calls=[]
        def opener(req,timeout):
            calls.append((req.full_url,req.get_method(),req.data,req.get_header("Authorization")))
            return io.BytesIO(b'{"ok":true}')
        c=LichessClient("test-token",opener)
        self.assertTrue(c.account()["ok"])
        c.move("abcdefgh","e2e4");c.challenge("friend",5,3)
        self.assertEqual(calls[1][0],"https://lichess.org/api/board/game/abcdefgh/move/e2e4")
        self.assertEqual(calls[1][1],"POST");self.assertIn(b"clock.limit=300",calls[2][2])
        with self.assertRaises(ValueError):c.seek(5,3)
        with self.assertRaises(ValueError):c.move("abc","invalid")
    def test_ndjson(self):
        c=LichessClient("test-token",lambda *a,**k:io.BytesIO(b'\n{"type":"gameStart"}\n\n{"type":"gameFinish"}\n'))
        with c.events() as events:self.assertEqual([x["type"] for x in events],["gameStart","gameFinish"])
if __name__=="__main__":unittest.main(verbosity=2)
