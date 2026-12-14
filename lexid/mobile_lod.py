"""UV-aware provisional mobile LOD for one embedded skinned triangle primitive.
Nearest source vertex skin transfer is not production weight certification.
"""
import argparse, hashlib, json, struct
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from .glb_relative_retarget import read_glb

DT={5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}
DIM={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}

def accessor(g,b,i):
    a=g['accessors'][i];v=g['bufferViews'][a['bufferView']]
    if 'sparse' in a or v.get('byteStride') or v.get('buffer',0)!=0:raise ValueError('packed accessors required')
    dt=np.dtype(DT[a['componentType']]);d=DIM[a['type']];offset=v.get('byteOffset',0)+a.get('byteOffset',0)
    if offset+a['count']*d*dt.itemsize>v.get('byteOffset',0)+v['byteLength']:raise ValueError('accessor overflow')
    return np.frombuffer(b,dt,a['count']*d,offset).reshape(-1,d)

def build(source,out,budget=150000):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
    if out.exists() or source.resolve()==out.resolve() or not 1000<=budget<=150000:raise ValueError('new output; budget 1000..150000')
    g,b=read_glb(source);pr=g['meshes'][0]['primitives'][0]
    if len(g['meshes'])!=1 or len(g['meshes'][0]['primitives'])!=1 or pr.get('mode',4)!=4 or pr.get('targets') or len(g['skins'])!=1:raise ValueError('one skinned primitive required')
    attrs=pr['attributes'];keys={'POSITION','NORMAL','TEXCOORD_0','JOINTS_0','WEIGHTS_0'}
    if set(attrs)!=keys:raise ValueError('unsupported attributes')
    pos,nor,uv,joints,weights=[accessor(g,b,attrs[k]) for k in ('POSITION','NORMAL','TEXCOORD_0','JOINTS_0','WEIGHTS_0')]
    idx=accessor(g,b,pr['indices']).reshape(-1,3)
    if not np.isfinite(pos).all() or not np.isfinite(uv).all() or weights.dtype!=np.uint8 or np.any(weights.sum(axis=1)!=255) or idx.max()>=len(pos):raise ValueError('bad mesh')
    if len(idx)<=budget:raise ValueError('source already meets budget')
    mesh=vtk.vtkPolyData();points=vtk.vtkPoints();points.SetData(numpy_to_vtk(pos,deep=True));mesh.SetPoints(points)
    cells=vtk.vtkCellArray();cells.SetData(numpy_to_vtkIdTypeArray(np.arange(0,3*(len(idx)+1),3,dtype=np.int64),deep=True),numpy_to_vtkIdTypeArray(idx.astype(np.int64).ravel(),deep=True));mesh.SetPolys(cells)
    tc=numpy_to_vtk(uv,deep=True);tc.SetName('UV');mesh.GetPointData().SetTCoords(tc)
    normals=numpy_to_vtk(nor,deep=True);normals.SetName('Normals');mesh.GetPointData().SetNormals(normals)
    dec=vtk.vtkQuadricDecimation();dec.SetInputData(mesh);dec.SetTargetReduction(1-budget*.97/len(idx));dec.AttributeErrorMetricOn();dec.TCoordsAttributeOn();dec.SetTCoordsWeight(3.0);dec.NormalsAttributeOn();dec.SetNormalsWeight(.3);dec.SetBoundaryWeightFactor(3);dec.VolumePreservationOn();dec.Update()
    m=dec.GetOutput();p=vtk_to_numpy(m.GetPoints().GetData()).copy();f=vtk_to_numpy(m.GetPolys().GetConnectivityArray()).reshape(-1,3).copy();u=vtk_to_numpy(m.GetPointData().GetTCoords()).copy();n=vtk_to_numpy(m.GetPointData().GetNormals()).copy()
    if not 0<len(f)<=budget or not np.isfinite(p).all() or not np.isfinite(u).all() or not np.isfinite(n).all():raise ValueError('LOD budget or attribute failure')
    n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-8)
    # Match in position+UV space to avoid transferring weights across nearby UV islands.
    dist,nearest=cKDTree(np.c_[pos,uv*.15]).query(np.c_[p,u*.15],workers=2)
    j=joints[nearest];w=weights[nearest];
    if np.any(w.sum(1)!=255) or np.any(j>=len(g['skins'][0]['joints'])):raise ValueError('invalid skin transfer')
    changes={attrs['POSITION']:p.astype('<f4'),attrs['NORMAL']:n.astype('<f4'),attrs['TEXCOORD_0']:u.astype('<f4'),attrs['JOINTS_0']:j.astype('u1'),attrs['WEIGHTS_0']:w.astype('u1'),pr['indices']:f.astype('<u4').reshape(-1,1)}
    replacement={};
    for ai,arr in changes.items():
        a=g['accessors'][ai];vi=a['bufferView']
        if any(other!=ai and x['bufferView']==vi for other,x in enumerate(g['accessors'])):raise ValueError('shared geometry buffer view')
        replacement[vi]=arr.tobytes();a['count']=len(arr);a['byteOffset']=0
        if 'min' in a or 'max' in a:a.update(min=arr.min(0).tolist(),max=arr.max(0).tolist())
    buf=bytearray()
    for vi,v in enumerate(g['bufferViews']):
        data=replacement.get(vi,b[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']]);buf.extend(b'\0'*(-len(buf)%4));v.update(byteOffset=len(buf),byteLength=len(data));buf.extend(data)
    g['buffers'][0]['byteLength']=len(buf);js=json.dumps(g,separators=(',',':'),allow_nan=False).encode();js+=b' '*(-len(js)%4);buf.extend(b'\0'*(-len(buf)%4))
    size=28+len(js)+len(buf)
    if size>45*1024**2:raise ValueError('45 MiB size limit exceeded')
    with out.open('xb') as fp:fp.write(struct.pack('<4sII',b'glTF',2,size)+struct.pack('<I4s',len(js),b'JSON')+js+struct.pack('<I4s',len(buf),b'BIN\0'));fp.write(buf)
    outg,outb=read_glb(out)
    report={'source_triangles':len(idx),'triangles':len(f),'vertices':len(p),'bytes':size,'reduction_pct':100*(1-len(f)/len(idx)),'skin_weight_sum_255':bool(np.all(w.sum(1)==255)),'uv_transfer_p95_position_uv_m':float(np.quantile(dist,.95)),'max_transfer_distance':float(dist.max()),'clips':len(outg['animations']),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'qa_only':True}
    print(json.dumps(report),flush=True);return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('--budget',type=int,default=150000);a=p.parse_args();build(a.source,a.out,a.budget)
if __name__=='__main__':main()
