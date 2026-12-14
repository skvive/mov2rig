"""Append a relative-to-first-frame motion QA clip to an existing humanoid GLB.

Original nodes, meshes, skin, textures, buffer bytes and animations are preserved.
This is a preview retarget, not an absolute pose or production rig certification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
from fractions import Fraction

MAP={"pelvis":"Hips","core":"Spine","chest":"Chest","neck":"Neck","head":"Head",
     "arm1":"UpperArm.L","fore1":"Forearm.L","hand1":"Hand.L",
     "arm-1":"UpperArm.R","fore-1":"Forearm.R","hand-1":"Hand.R",
     "thigh1":"Thigh.L","shin1":"Shin.L","boot1":"Foot.L",
     "thigh-1":"Thigh.R","shin-1":"Shin.R","boot-1":"Foot.R"}
CLIP="MOV2RIG_Relative_QA"

def read_glb(path):
    raw=path.read_bytes()
    if len(raw)<28 or struct.unpack_from("<4sII",raw)!=(b"glTF",2,len(raw)):
        raise ValueError("invalid GLB header")
    n,kind=struct.unpack_from("<I4s",raw,12)
    if kind!=b"JSON" or n%4 or 20+n+8>len(raw):
        raise ValueError("invalid JSON chunk")
    g=json.loads(raw[20:20+n])
    m,kind=struct.unpack_from("<I4s",raw,20+n)
    if kind!=b"BIN\x00" or m%4 or 28+n+m!=len(raw):
        raise ValueError("expected exactly one BIN chunk")
    buf=raw[28+n:]
    if len(g.get("buffers",[]))!=1 or "uri" in g["buffers"][0]:
        raise ValueError("embedded single buffer required")
    size=g["buffers"][0]["byteLength"]
    if not 0<=len(buf)-size<=3:
        raise ValueError("invalid buffer size")
    return g,buf[:size]

def apply(source,motion,output):
    import numpy as np
    from scipy.spatial.transform import Rotation
    if source.resolve()==output.resolve() or output.exists() or output.suffix.lower()!=".glb":
        raise ValueError("choose a new GLB output")
    g,binary=read_glb(source)
    if len(g.get("skins",[]))!=1:
        raise ValueError("one reviewed humanoid skin required")
    nodes=g["nodes"]; joints=set(g["skins"][0]["joints"])
    lookup={}
    for i in joints:
        name=nodes[i].get("name")
        if name in lookup:raise ValueError("duplicate joint name")
        lookup[name]=i
    if not set(MAP.values())<=lookup.keys():
        raise ValueError("required humanoid joints missing")
    if any(a.get("name")==CLIP for a in g.get("animations",[])):
        raise ValueError("QA clip already exists")
    parents={}
    for i,node in enumerate(nodes):
        for child in node.get("children",[]):
            if child in parents:raise ValueError("multiple parents")
            parents[child]=i
    # This adapter is deliberately limited to TRS joints with unit scaling.
    def chain(i):
        result=[]
        while i is not None:
            if i in result:raise ValueError("node cycle")
            result.append(i);i=parents.get(i)
        return list(reversed(result))
    rest={};local={}
    order=sorted({i for j in joints for i in chain(j)},key=lambda i:len(chain(i)))
    for i in order:
        node=nodes[i]
        if "matrix" in node or not np.allclose(node.get("scale",[1,1,1]),1):
            raise ValueError("unit-scale TRS skeleton required")
        q=np.asarray(node.get("rotation",[0,0,0,1]),float)
        if q.shape!=(4,) or not np.isfinite(q).all() or abs(np.linalg.norm(q)-1)>1e-4:
            raise ValueError("invalid rest quaternion")
        local[i]=Rotation.from_quat(q)
        rest[i]=rest[parents[i]]*local[i] if i in parents else local[i]
    with np.load(motion,allow_pickle=False) as data:
        rate=Fraction(str(data["rate"]))
        sha=str(data["source"])
        if not 1<=rate<=240 or not re.fullmatch(r"[0-9a-f]{64}",sha):
            raise ValueError("invalid source or rate")
        n=len(data["pelvis"])
        if not 2<=n<=18000:raise ValueError("invalid frame count")
        targets={}
        for role,name in MAP.items():
            a=np.asarray(data[role],float)
            if a.shape!=(n,7) or not np.isfinite(a).all() or not np.allclose(np.linalg.norm(a[:,3:],axis=1),1,atol=1e-4):
                raise ValueError("invalid solved array: "+role)
            q=Rotation.from_quat(a[:,3:])
            targets[lookup[name]]=q*q[0].inv()*rest[lookup[name]]
    globals_={};local_anim={}
    for i in order:
        parent=globals_.get(parents.get(i),Rotation.identity())
        if i in targets:
            q=parent.inv()*targets[i]
            a=q.as_quat()
            for t in range(1,n):
                if np.dot(a[t-1],a[t])<0:a[t]*=-1
            local_anim[i]=a
            globals_[i]=targets[i]
        else:
            globals_[i]=parent*local[i]
    buf=bytearray(binary)
    views=g.setdefault("bufferViews",[]);accessors=g.setdefault("accessors",[])
    def add(values,kind):
        a=np.ascontiguousarray(values,dtype="<f4")
        while len(buf)%4:buf.append(0)
        offset=len(buf);buf.extend(a.tobytes())
        vi=len(views);views.append({"buffer":0,"byteOffset":offset,"byteLength":a.nbytes})
        ai=len(accessors);entry={"bufferView":vi,"componentType":5126,"count":len(a),"type":kind}
        if kind=="SCALAR":entry.update(min=[float(a.min())],max=[float(a.max())])
        accessors.append(entry);return ai
    times=np.arange(n,dtype=float)/float(rate);ti=add(times,"SCALAR")
    samplers=[];channels=[]
    for i,a in local_anim.items():
        ai=add(a,"VEC4");si=len(samplers)
        samplers.append({"input":ti,"output":ai,"interpolation":"LINEAR"})
        channels.append({"sampler":si,"target":{"node":i,"path":"rotation"}})
    g.setdefault("animations",[]).append({"name":CLIP,"samplers":samplers,"channels":channels,
        "extras":{"source_sha256":sha,"method":"relative to first solved frame; no root translation; QA only"}})
    g["buffers"][0]["byteLength"]=len(buf)
    js=json.dumps(g,separators=(",",":"),allow_nan=False).encode()
    js+=b" "*((-len(js))%4);buf+=b"\x00"*((-len(buf))%4)
    with output.open("xb") as f:
        f.write(struct.pack("<4sII",b"glTF",2,28+len(js)+len(buf)))
        f.write(struct.pack("<I4s",len(js),b"JSON"));f.write(js)
        f.write(struct.pack("<I4s",len(buf),b"BIN\x00"));f.write(buf)
    out,b=read_glb(output)
    if b[:len(binary)]!=binary or len(out["animations"][-1]["channels"])!=len(MAP):
        raise RuntimeError("output integrity failure")
    print(json.dumps({"model":source.name,"frames":n,"fps":float(rate),"duration_seconds":float(times[-1]),
                      "channels":len(MAP),"preserved_clips":len(out["animations"])-1,
                      "source_sha256":sha,"qa_only":True}))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("motion",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();apply(a.source,a.motion,a.output)
if __name__=="__main__":
    main()
