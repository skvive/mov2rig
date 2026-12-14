"""Create a portable JSON skeleton timeline from solved MOV2RIG NPZ files."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re

CHAINS=(("pelvis","core","chest","neck","head"),("chest","arm1","fore1","hand1"),
        ("chest","arm-1","fore-1","hand-1"),("pelvis","thigh1","shin1","boot1"),
        ("pelvis","thigh-1","shin-1","boot-1"))
JOINTS=sorted({joint for chain in CHAINS for joint in chain})

def convert(paths):
    import numpy as np
    actors={}
    source=rate=n=None
    for path in paths:
        name=path.stem
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,30}",name) or name in actors:
            raise ValueError("invalid or duplicate actor")
        with np.load(path,allow_pickle=False) as data:
            this_source=str(data["source"])
            this_rate=Fraction(str(data["rate"]))
            if not re.fullmatch(r"[0-9a-f]{64}",this_source) or not 1<=this_rate<=240:
                raise ValueError("invalid source or frame rate")
            rows={j:np.asarray(data[j],dtype=float) for j in JOINTS}
            count=len(rows["pelvis"])
            if not 1<=count<=18000 or any(a.shape!=(count,7) or not np.isfinite(a).all() for a in rows.values()):
                raise ValueError("invalid solved motion array")
            if source is None:
                source,rate,n=this_source,this_rate,count
            if (source,rate,n)!=(this_source,this_rate,count):
                raise ValueError("motion sources or timelines differ")
            actors[name]={j:a[:,:3].round(6).tolist() for j,a in rows.items()}
    if not 1<=len(actors)<=4:
        raise ValueError("select one to four solved actors")
    return {"schema":"lexid-skeleton-v1","source":source,"rate":str(rate),
            "frames":n,"actors":actors}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("motion",type=Path,nargs="+")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    report=convert(a.motion)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,separators=(",",":"),allow_nan=False)
if __name__=="__main__":
    main()
