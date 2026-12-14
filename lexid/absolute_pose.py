"""Source-locked absolute QA retarget for the FATE REELS 18-joint export rig.
World-space solver directions drive fixed-length bones; no first-frame subtraction.
Ankle contact is a heuristic, not physical IK or finger reconstruction.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from fractions import Fraction
import numpy as np
from scipy.spatial.transform import Rotation
from .glb_relative_retarget import MAP, read_glb

CLIP = 'MOV2RIG_Absolute_QA'
LIMBS = {role+side: child+side for side in ('1','-1') for role,child in
         [('arm','fore'),('fore','hand'),('thigh','shin'),('shin','boot')]}

def swing(a,b):
    a=np.asarray(a,float); b=np.asarray(b,float)
    a=a/np.linalg.norm(a); b=b/np.linalg.norm(b)
    cross=np.cross(a,b); dot=np.clip(a@b,-1,1)
    if dot < -1+1e-8:
        axis=np.cross(a,np.eye(3)[np.argmin(abs(a))]);axis/=np.linalg.norm(axis)
        return Rotation.from_rotvec(axis*np.pi)
    return Rotation.from_quat(np.r_[cross,1+dot])

def pose(g,motion):
    nodes=g['nodes']; joints=g['skins'][0]['joints']
    lookup={nodes[i].get('name'):i for i in joints}
    if len(g['skins'])!=1 or len(joints)!=18 or set(lookup)!=set(MAP.values())|{'Root'}:
        raise ValueError('exact reviewed FATE REELS 18-bone layout required')
    parents={}
    for i in joints:
        if 'matrix' in nodes[i] or not np.allclose(nodes[i].get('rotation',[0,0,0,1]),[0,0,0,1]) or not np.allclose(nodes[i].get('scale',[1,1,1]),1):
            raise ValueError('identity-rest unit-scale TRS skeleton required')
        for c in nodes[i].get('children',[]):
            if c in parents: raise ValueError('multiple parents')
            parents[c]=i
    rest={i:np.asarray(nodes[i].get('translation',[0,0,0]),float) for i in joints}
    order=[]; pending=set(joints)
    while pending:
        ready=sorted(i for i in pending if i not in parents or parents[i] in order)
        if not ready:raise ValueError('invalid skeleton hierarchy')
        order.extend(ready);pending.difference_update(ready)
    restpos={}
    for i in order:restpos[i]=rest[i]+restpos.get(parents.get(i),0)
    with np.load(motion,allow_pickle=False) as data:
        rate=float(Fraction(str(data['rate'])));sha=str(data['source']);n=len(data['pelvis'])
        if not 1<=rate<=240 or not 2<=n<=18000 or len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha):raise ValueError('bad motion metadata')
        src={role:np.asarray(data[role],float) for role in MAP}
    for role,a in src.items():
        if a.shape!=(n,7) or not np.isfinite(a).all() or not np.allclose(np.linalg.norm(a[:,3:],axis=1),1,atol=1e-4):raise ValueError('bad motion '+role)
    targets={}
    for role,name in MAP.items():
        q=Rotation.from_quat(src[role][:,3:]);i=lookup[name]
        if role in LIMBS:
            child=lookup[MAP[LIMBS[role]]]
            if parents.get(child)!=i:raise ValueError('limb hierarchy mismatch')
            # Canonical solver limb +Y points towards its parent; rest child offset points down.
            q=q*swing(rest[child],[0,-1,0])
        elif role.startswith('hand'):
            # No finger bones. Orient wrist using the corresponding forearm rest direction.
            q=q*swing(rest[i],[0,-1,0])
        targets[i]=q
    root=lookup['Root'];hips=lookup['Hips']; feet=[lookup['Foot.L'],lookup['Foot.R']]
    leg=np.mean([sum(np.linalg.norm(rest[lookup[name]]) for name in ('Shin.'+s,'Foot.'+s)) for s in ('L','R')]);scale=leg/.703
    # Track source pelvis in scene coordinates; retain target rest origin, rather than recenter every frame.
    trans=np.broadcast_to(rest[hips],(n,3)).copy()+scale*(src['pelvis'][:,:3]-[0,.775,0])
    def fk(translation):
        pos={};rot={}
        for i in order:
            p=parents.get(i);q=rot.get(p,Rotation.identity())
            pos[i]=pos.get(p,0)+q.apply(translation if i==hips else rest[i])
            rot[i]=targets.get(i,q)
        return pos,rot
    # Foot contact anchors from source ankle low points and horizontal velocity.
    before,_=fk(trans);anchor_y=min(restpos[i][1] for i in feet)
    footsrc=np.stack([src['boot1'][:,:3],src['boot-1'][:,:3]],axis=1)
    speed=np.linalg.norm(np.gradient(footsrc[:,:,[0,2]],axis=0)*rate,axis=2)
    contacts=(footsrc[:,:,1] <= np.min(footsrc[:,:,1],axis=0)+.045)&(speed<.18)
    # Correct lowest ankle penetration each frame, and pin one dominant planted ankle horizontally.
    correction=np.zeros((n,3)); locked=None; anchor=None
    for t in range(n):
        y=min(before[i][t,1] for i in feet)
        correction[t,1]=anchor_y-y if contacts[t].any() else max(0.,anchor_y-y)
        candidates=np.flatnonzero(contacts[t])
        if not len(candidates):locked=None;continue
        chosen=locked if locked in candidates else int(candidates[np.argmin(speed[t,candidates])])
        current=before[feet[chosen]][t,[0,2]]
        if locked!=chosen:anchor=current+(correction[t-1,[0,2]] if t else 0)
        shift=anchor-current
        # Keep correction bounded to avoid severe root displacement; report residual.
        correction[t,[0,2]]=shift*min(1.,.22/max(np.linalg.norm(shift),1e-9))
        locked=chosen
    trans+=correction
    after,rot=fk(trans); channels=[]
    for i in order:
        if i not in targets:continue
        parent=rot.get(parents.get(i),Rotation.identity());q=(parent.inv()*rot[i]).as_quat()
        for t in range(1,n):
            if q[t-1]@q[t]<0:q[t]*=-1
        channels.append((i,'rotation',q))
    channels.append((hips,'translation',trans))
    def drift(pos):
        vals=[]
        for k,i in enumerate(feet):
            mask=contacts[1:,k]&contacts[:-1,k]
            vals.extend(np.linalg.norm(np.diff(pos[i][:,[0,2]],axis=0),axis=1)[mask])
        return float(np.mean(vals)) if len(vals) else None
    before_drift,after_drift=drift(before),drift(after)
    report={'frames':n,'fps':rate,'duration_seconds':(n-1)/rate,'source_sha256':sha,'rotation_channels':len(channels)-1,'translation_channels':1,'contact_frames':int(contacts.any(axis=1).sum()),'mean_contact_step_before_m':before_drift,'mean_contact_step_after_m':after_drift,'max_root_correction_m':float(np.linalg.norm(correction,axis=1).max()),'min_ankle_offset_m':float(min(after[i][:,1].min() for i in feet)-anchor_y),'finger_bones':0,'qa_only':True}
    return channels,report

def apply(source,motion,output):
    if output.exists() or source.resolve()==output.resolve() or output.suffix.lower()!='.glb':raise ValueError('new GLB required')
    g,binary=read_glb(source)
    if any(x.get('name')==CLIP for x in g.get('animations',[])):raise ValueError('clip already present')
    channels,report=pose(g,motion);buf=bytearray(binary);views=g.setdefault('bufferViews',[]);acc=g.setdefault('accessors',[])
    def add(values,kind):
        a=np.ascontiguousarray(values,dtype='<f4');buf.extend(b'\0'*(-len(buf)%4));offset=len(buf);buf.extend(a.tobytes())
        vi=len(views);views.append({'buffer':0,'byteOffset':offset,'byteLength':a.nbytes});ai=len(acc)
        entry={'bufferView':vi,'componentType':5126,'count':len(a),'type':kind}
        if kind=='SCALAR':entry.update(min=[float(a.min())],max=[float(a.max())])
        acc.append(entry);return ai
    ti=add(np.arange(report['frames'])/report['fps'],'SCALAR');samplers=[];targets=[]
    for i,path,a in channels:
        ai=add(a,'VEC4' if path=='rotation' else 'VEC3');si=len(samplers);samplers.append({'input':ti,'output':ai,'interpolation':'LINEAR'});targets.append({'sampler':si,'target':{'node':i,'path':path}})
    g.setdefault('animations',[]).append({'name':CLIP,'samplers':samplers,'channels':targets,'extras':report});g['buffers'][0]['byteLength']=len(buf)
    js=json.dumps(g,separators=(',',':'),allow_nan=False).encode();js+=b' '*(-len(js)%4);buf.extend(b'\0'*(-len(buf)%4))
    with output.open('xb') as f:
        f.write(struct.pack('<4sII',b'glTF',2,28+len(js)+len(buf))+struct.pack('<I4s',len(js),b'JSON')+js+struct.pack('<I4s',len(buf),b'BIN\0'));f.write(buf)
    out,b=read_glb(output)
    if b[:len(binary)]!=binary or len(out['animations'][-1]['channels'])!=len(channels):raise RuntimeError('preservation failure')
    report['model_sha256']=hashlib.sha256(source.read_bytes()).hexdigest();report['output_sha256']=hashlib.sha256(output.read_bytes()).hexdigest();return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('motion',type=Path);p.add_argument('output',type=Path);a=p.parse_args();print(json.dumps(apply(a.source,a.motion,a.output),indent=2))
if __name__=='__main__':main()
