import tempfile
import unittest
from pathlib import Path
import storage
class TestStorage(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"test.sqlite"
            storage.init(p)
            storage.save_run("r1",{"data":"test"},p)
            storage.save_run("r1",{"data":"updated"},p)
            self.assertEqual(storage.load_run("r1",p),{"data":"updated"})
            storage.record_decision("r1","DEF-1","Approve","PMO","Review",p)
            self.assertEqual(storage.decisions("r1",p)[0]["decision"],"Approve")
            self.assertEqual(storage.save_evaluation("r1",100,40,p),60)
            self.assertEqual(len(storage.evaluations("r1",p)),1)
            with self.assertRaises(ValueError):storage.record_decision("r1","DEF-1","Approve","","",p)
if __name__=="__main__":unittest.main()
