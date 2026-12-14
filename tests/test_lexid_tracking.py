import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from lexid.preflight import anchors_valid, check
from lexid.tracking import associate


class TrackingTests(unittest.TestCase):
    def test_crossing_preserves_velocity_identity(self):
        data=[[[0,0,100],[100,0,100]],[[80,0,100],[20,0,100]],
              [[40,0,100],[60,0,100]],[[40,0,100],[60,0,100]],
              [[20,0,100],[80,0,100]]]
        result=associate(data,2)
        self.assertEqual([a[1] for a in result["anchors"]["A"]],[0,20,40,60,80])
        self.assertEqual([a[1] for a in result["anchors"]["B"]],[100,80,60,40,20])

    def test_overlap_requires_review(self):
        result=associate([[[0,0,100],[100,0,100]],[[30,0,100],[70,0,100]],
                          [[50,0,100],[50,0,100]]],2)
        self.assertTrue(result["review_required"])
        self.assertIn("ambiguous_assignment",[x["type"] for x in result["issues"]])

    def test_short_gap_recovered(self):
        result=associate([[[0,0,100]],[[10,0,100]],[],[[30,0,100]]],1,max_gap=1)
        self.assertEqual([r[0] for r in result["anchors"]["A"]],[0,1,3])
        self.assertTrue(result["review_required"])

    def test_expired_track_not_replaced(self):
        result=associate([[[0,0,100]],[],[],[[1,0,100]]],1,max_gap=1)
        self.assertEqual(len(result["anchors"]["A"]),1)
        self.assertTrue(result["review_required"])

    def test_invalid_input(self):
        for data in [[], [[]], [[[0,0,20]]], [[[0,0,100]],[[float("nan"),0,100]]]]:
            with self.subTest(data=data),self.assertRaises(ValueError):
                associate(data,1)

    def test_clean_track(self):
        result=associate([[[0,0,100]],[[10,0,100]],[[20,0,100]]],1)
        self.assertFalse(result["review_required"])

    def test_extra_detection_is_not_new_identity(self):
        result=associate([[[0,0,100]],[[10,0,100],[300,0,100]]],1)
        self.assertEqual(list(result["anchors"]),["A"])
        self.assertIn("unassigned_detections",[x["type"] for x in result["issues"]])


class PreflightRegressionTests(unittest.TestCase):
    def test_invalid_frame_count(self):
        for n in [0,-1,True,1.5]:
            with self.subTest(n=n),self.assertRaises(ValueError):
                anchors_valid({"A":[[0,0,0,100]]},n)

    @patch("lexid.preflight.shutil.which",return_value="/mock/tool")
    def test_duplicate_key_and_bom(self,_):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"anchors.json"
            path.write_text('{"A":[[0,0,0,100]],"A":[[0,0,0,100]]}',encoding="utf-8")
            self.assertFalse(check(["html"],anchors=path)["ok"])
            path.write_text('{"A":[[0,0,0,100]]}',encoding="utf-8-sig")
            self.assertTrue(check(["html"],anchors=path)["ok"])


if __name__=="__main__":
    unittest.main()
