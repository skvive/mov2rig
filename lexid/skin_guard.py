"""Measure sampled edge strain and create a conservative QA weight candidate.
No automatic production approval: topology bridges may need manual repair.
"""
import argparse, hashlib, json, struct
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.sparse import coo_matrix
from .glb_relative_retarget import read_glb
from .mobile_lod import accessor
from .absolute_pose import CLIP

def transforms(g,b,frame):
    skin=g['skins'][0];nodes=g['nodes'];parents={c:i for i,n in enumerate(nodes) for c in n.get('children',[])};clip=next(a for a in g['animations'] if a['name']==CLIP);channels={}
    for ch in clip['channels']:
        s=clip['samplers'][ch['sampler']];a=accessor(g,b,s['output']);channels[(ch['target']['node'],ch['target']['path'])]=a[frame]
    mats={}
    def world(i):
        if i not in mats:
            nd=nodes[i];mat=np.eye(4);mat[:3,:3]=Rotation.from_quat(channels.get((i,'rotation'),nd.get('rotation',[0,0,0,1]))).as_matrix();mat[:3,3]=channels.get((i,'translation'),nd.get('translation',[0,0,0]));mats[i]=world(parents[i])@mat if i in parents else mat
        return mats[i]
    bind=accessor(g,b,skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1);return np.array([world(i) for i in skin['joints']])@bind

def deform(p,j,w,t):
    out=np.zeros_like(p)
    for k in range(4):
        m=t[j[:,k]];out+=(np.einsum('nij,nj->ni',m[:,:3,:3],p)+m[:,:3,3])*(w[:,k,None]/255.)
    return out

def assess(p,j,w,edge,length,trans):
    worst=np.zeros(len(edge),np.float32);excess=np.zeros(len(edge),np.float32)
    for t in trans:
        a=deform(p,j,w,t);d=np.linalg.norm(a[edge[:,0]]-a[edge[:,1]],axis=1)
        worst=np.maximum(worst,d/np.maximum(length,1e-6));excess=np.maximum(excess,d-length)
    bad=(worst>3)&(excess>.02)&(length>.0005)
    return {'sampled_edges':len(edge),'severe_edges':int(bad.sum()),'severe_fraction':float(bad.mean()),'p99_stretch':float(np.quantile(worst,.99)),'max_extension_m':float(excess.max())},bad

def candidate(source,out):
    if out.exists() or out.resolve()==source.resolve():raise ValueError('new derivative only')
    g,b=read_glb(source);pr=g['meshes'][0]['primitives'][0];attrs=pr['attributes'];p,j,w=[accessor(g,b,attrs[k]) for k in ('POSITION','JOINTS_0','WEIGHTS_0')];f=accessor(g,b,pr['indices']).reshape(-1,3);nj=len(g['skins'][0]['joints'])
    if len(f)>150000 or np.any(w.sum(1)!=255) or np.any(j>=nj):raise ValueError('reviewed mobile skin required')
    edge=np.unique(np.sort(np.vstack((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]])),axis=1),axis=0);length=np.linalg.norm(p[edge[:,0]]-p[edge[:,1]],axis=1);edge=edge[length>1e-6];length=length[length>1e-6]
    clip=next(a for a in g['animations'] if a['name']==CLIP);n=g['accessors'][clip['samplers'][0]['input']]['count'];frames=np.unique(np.linspace(0,n-1,5,dtype=int)).tolist();ts=[transforms(g,b,i) for i in frames];before,bad=assess(p,j,w,edge,length,ts)
    if not bad.any():return {'before':before,'status':'no change needed','frames':frames}
    # Diffuse weights only near severe edges. Never edit source geometry or animations.
    full=np.zeros((len(p),nj),np.float32);np.add.at(full,(np.repeat(np.arange(len(p)),4),j.ravel()),w.ravel()/255.);rows=np.r_[edge[:,0],edge[:,1]];cols=np.r_[edge[:,1],edge[:,0]];a=coo_matrix((np.ones(len(rows),np.float32),(rows,cols)),shape=(len(p),len(p))).tocsr();deg=np.maximum(np.asarray(a.sum(1)).ravel(),1)
    mask=np.zeros(len(p),bool);mask[edge[bad].ravel()]=True;mask|=(a@mask.astype(np.float32)>0)
    best=None
    for iterations in (1,3,6):
        v=full.copy()
        for _ in range(iterations):v[mask]=.35*v[mask]+.65*(a@v)[mask]/deg[mask,None]
        jj=np.argsort(-v,axis=1)[:,:4].astype(np.uint8);vv=np.take_along_axis(v,jj,axis=1);vv=vv/np.maximum(vv.sum(1,keepdims=True),1e-9)*255;ww=np.floor(vv).astype(np.uint8);remain=255-ww.sum(1).astype(int);rank=np.argsort(-(vv-ww),axis=1)
        for k in range(4):
            rows=np.flatnonzero(remain>k);ww[rows,rank[rows,k]]+=1
        jj[~mask]=j[~mask];ww[~mask]=w[~mask];after,_=assess(p,jj,ww,edge,length,ts)
        if best is None or after['severe_edges']<best[0]['severe_edges']:best=(after,jj,ww,iterations)
    after,jj,ww,iterations=best;report={'before':before,'after':after,'iterations':iterations,'changed_region_vertices':int(mask.sum()),'frames':frames,'qa_only':True}
    if before['severe_edges']<=0 or after['severe_edges']>before['severe_edges']*.9 or after['max_extension_m']>before['max_extension_m']*1.02:
        report['status']='rejected';return report
    buf=bytearray(b)
    for key,array in [('JOINTS_0',jj),('WEIGHTS_0',ww)]:
        acc=g['accessors'][attrs[key]];v=g['bufferViews'][acc['bufferView']];off=v['byteOffset']+acc.get('byteOffset',0);data=array.tobytes();buf[off:off+len(data)]=data
    if np.any(ww.sum(1)!=255):raise ValueError('bad normalized weight quantization')
    js=json.dumps(g,separators=(',',':'),allow_nan=False).encode();js+=b' '*(-len(js)%4);buf.extend(b'\0'*(-len(buf)%4));size=28+len(js)+len(buf)
    with out.open('xb') as fp:fp.write(struct.pack('<4sII',b'glTF',2,size)+struct.pack('<I4s',len(js),b'JSON')+js+struct.pack('<I4s',len(buf),b'BIN\0'));fp.write(buf)
    report.update(status='numeric improvement; visual review required',output_sha256=hashlib.sha256(out.read_bytes()).hexdigest());return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();print(json.dumps(candidate(a.source,a.output),indent=2))
if __name__=='__main__':main()
