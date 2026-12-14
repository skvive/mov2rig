import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from lexid.preflight import anchors_valid, check

class AnchorTests(unittest.TestCase):
    def test_two_tracks(self):
        self.assertEqual(anchors_valid({"A": [[0, 10, 20, 100]], "B": [[2, 20, 30, 100]]}, 3), ["A", "B"])

    def test_invalid_inputs(self):
        for data in [
            {}, {"source": [[0, 1, 2, 100]]},
            {"A": [[0, 1, 2, 100]], "a": [[0, 1, 2, 100]]},
            {"A": [[-1, 1, 2, 100]]}, {"A": [[3, 1, 2, 100]]},
            {"A": [[0, 1, 2, 31]]}, {"A": [[0, 1, 2, 100], [0, 1, 2, 100]]},
            {"A": [[0, float("nan"), 2, 100]]},
            {"A": [[True, 1, 2, 100]]}, {"A": [[0, 1, 2]]},
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                anchors_valid(data, 3)

    @patch("lexid.preflight.shutil.which", return_value=None)
    def test_missing_tools(self, _):
        self.assertFalse(check(["html"])["ok"])

    @patch("lexid.preflight.shutil.which", return_value="/mock/tool")
    def test_valid_anchors_report(self, _):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "anchors.json"
            path.write_text(json.dumps({"A": [[0, 1, 2, 100]]}))
            self.assertTrue(check(["html"], anchors=path, frames=1)["ok"])
            path.write_text("{")
            self.assertFalse(check(["html"], anchors=path, frames=1)["ok"])

    @patch("lexid.preflight.shutil.which", return_value="/mock/tool")
    def test_missing_video(self, _):
        with tempfile.TemporaryDirectory() as temp:
            self.assertFalse(check(["html"], video=Path(temp) / "missing.mp4")["ok"])

if __name__ == "__main__":
    unittest.main()
