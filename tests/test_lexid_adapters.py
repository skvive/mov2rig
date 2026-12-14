import unittest
from types import SimpleNamespace
from lexid.detect import anchor
from lexid.tracking import associate
from lexid.rigmap import candidate_map

class Adapters(unittest.TestCase):
    def test_pose_anchor(self):
        p=[SimpleNamespace(x=.5,y=.5,visibility=1.) for _ in range(33)]
        p[11].y=p[12].y=.3
        x,y,h=anchor(p,640,480)
        self.assertAlmostEqual(x,320)
        self.assertAlmostEqual(y,240)
        self.assertAlmostEqual(h,297.6)
        p[23].visibility=.1
        self.assertIsNone(anchor(p,640,480))

    def test_appearance_breaks_tie(self):
        a=[1.]+[0.]*23
        b=[0.,1.]+[0.]*22
        result=associate([[[0,0,100,a],[100,0,100,b]],
                          [[30,0,100,a],[70,0,100,b]],
                          [[55,0,100,b],[55,0,100,a]]],2)
        self.assertFalse(result["review_required"])
        self.assertEqual(len(result["anchors"]["A"][-1]),4)

    def test_bad_feature(self):
        with self.assertRaises(ValueError):
            associate([[[0,0,100,[1.]]]],1)

    def test_mixamo(self):
        names=["Hips","Spine","Spine2","Neck","Head"]
        names += [side+role for side in ("Left","Right")
                  for role in ("Arm","ForeArm","Hand","UpLeg","Leg","Foot")]
        report=candidate_map("mixamo",["mixamorig:"+n for n in names])
        self.assertTrue(report["required_roles_resolved"])
        self.assertTrue(report["review_required"])
        self.assertEqual(report["map"]["arm1"],"mixamorig:LeftArm")

    def test_missing_rig(self):
        self.assertFalse(candidate_map("rigify",["DEF-spine"])["required_roles_resolved"])

    def test_vrm_roles(self):
        roles={"hips":"custom_hips","head":"custom_head"}
        report=candidate_map("vrm",list(roles.values()),roles)
        self.assertEqual(report["map"]["pelvis"],"custom_hips")
        self.assertFalse(report["required_roles_resolved"])

if __name__=="__main__":
    unittest.main()
