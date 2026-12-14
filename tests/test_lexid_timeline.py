import copy
import math
import unittest
from lexid.motion_preview import JOINTS
from lexid.timeline import validate,project

def fixture():
    return {"schema":"lexid-skeleton-v1","source":"a"*64,"rate":"30","frames":2,
            "actors":{"A":{j:[[0,0,0],[0.1,0.2,0.3]] for j in JOINTS}}}

class TimelineTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(fixture()),(30.0,2))
    def test_orbit(self):
        x,y,z=project((1,2,3),math.pi/2,0)
        self.assertAlmostEqual(x,3);self.assertAlmostEqual(y,2);self.assertAlmostEqual(z,-1)
    def test_bad_data(self):
        for mutation in ("frame","nan","missing","hash"):
            data=fixture()
            if mutation=="frame":data["frames"]=3
            elif mutation=="nan":data["actors"]["A"]["pelvis"][0][0]=float("nan")
            elif mutation=="missing":del data["actors"]["A"]["head"]
            else:data["source"]="wrong"
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                validate(data)

if __name__=="__main__":
    unittest.main()
