"""Exercise absolute QA math against the real CI solver output using a synthetic rig."""
import json
import sys
from pathlib import Path
import numpy as np
from lexid.absolute_pose import pose,swing

def fixture():
    nodes=[]
    def add(name,t,parent=None):
        i=len(nodes);nodes.append({"name":name,"translation":t})
        if parent is not None:nodes[parent].setdefault("children",[]).append(i)
        return i
    root=add("Root",[0,0,0]);hips=add("Hips",[0,.8,0],root)
    spine=add("Spine",[0,.16,0],hips);chest=add("Chest",[0,.24,0],spine)
    neck=add("Neck",[0,.2,0],chest);add("Head",[0,.12,0],neck)
    for side,sign in (("L",1),("R",-1)):
        arm=add("UpperArm."+side,[.2*sign,.12,0],chest)
        fore=add("Forearm."+side,[.13*sign,-.2,0],arm);add("Hand."+side,[.1*sign,-.2,0],fore)
        thigh=add("Thigh."+side,[.12*sign,0,0],hips)
        shin=add("Shin."+side,[0,-.36,0],thigh);add("Foot."+side,[0,-.35,0],shin)
    return {"nodes":nodes,"skins":[{"joints":list(range(len(nodes)))}]}
def main():
    assert np.allclose(swing([1,0,0],[-1,0,0]).apply([1,0,0]),[-1,0,0])
    g=fixture();channels,report=pose(g,Path(sys.argv[1]))
    assert len(channels)==18 and report["rotation_channels"]==17
    assert report["translation_channels"]==1 and report["frames"]==90
    assert report["finger_bones"]==0 and report["qa_only"]
    for _,kind,a in channels:
        assert np.isfinite(a).all()
        if kind=="rotation":assert np.allclose(np.linalg.norm(a,axis=1),1,atol=1e-6)
    assert report["max_root_correction_m"]<.5
    assert report["min_ankle_offset_m"]>=-1e-6
    try:
        g["skins"][0]["joints"].pop()
        pose(g,Path(sys.argv[1]))
    except ValueError:pass
    else:raise AssertionError("incomplete rig accepted")
    print(json.dumps(report))
if __name__=="__main__":main()
