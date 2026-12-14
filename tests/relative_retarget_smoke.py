"""Regression tests for the relative QA adapter (requires numpy and scipy)."""
import json
import struct
import tempfile
from pathlib import Path
import unittest
import numpy as np
from scipy.spatial.transform import Rotation
from lexid.glb_relative_retarget import MAP, CLIP, apply, read_glb

class RelativeTests(unittest.TestCase):
    def test_preserve_original_and_append(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"rig.glb";out=root/"out.glb";motion=root/"motion.npz"
            names=list(MAP.values())
            g={"asset":{"version":"2.0"},"nodes":[{"name":name} for name in names],
               "skins":[{"joints":list(range(len(names)))}],
               "buffers":[{"byteLength":4}],"animations":[]}
            js=json.dumps(g).encode();js+=b" "*((-len(js))%4)
            raw=b"abcd"
            src.write_bytes(struct.pack("<4sII",b"glTF",2,28+len(js)+len(raw))
                +struct.pack("<I4s",len(js),b"JSON")+js+struct.pack("<I4s",len(raw),b"BIN\x00")+raw)
            q=Rotation.from_rotvec(np.deg2rad(np.array([[0,0,0],[0,0,10],[0,0,20]],dtype=float))).as_quat()
            data={k:np.c_[np.zeros((3,3)),q] for k in MAP}
            np.savez_compressed(motion,source="a"*64,rate="20",**data)
            apply(src,motion,out)
            h,buf=read_glb(out)
            self.assertEqual(h["nodes"],g["nodes"])
            self.assertEqual(h["skins"],g["skins"])
            self.assertEqual(buf[:4],raw)
            self.assertEqual(h["animations"][-1]["name"],CLIP)
            self.assertEqual(len(h["animations"][-1]["channels"]),17)
            with self.assertRaises(ValueError):apply(src,motion,out)
if __name__=="__main__":
    unittest.main()
