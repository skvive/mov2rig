"""CPU skin deformation + base-color offscreen render (not PBR certification)."""
import argparse, io, json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from PIL import Image
from .glb_relative_retarget import read_glb
from .mobile_lod import accessor
from .absolute_pose import CLIP

def render(source,output,frame):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray,vtk_to_numpy
    g,b=read_glb(source);skin=g['skins'][0];pr=g['meshes'][0]['primitives'][0];attrs=pr['attributes'];nodes=g['nodes'];joints=skin['joints'];parents={c:i for i,n in enumerate(nodes) for c in n.get('children',[])}
    clip=next(a for a in g['animations'] if a['name']==CLIP);channels={}
    for ch in clip['channels']:
        sam=clip['samplers'][ch['sampler']];a=accessor(g,b,sam['output']);channels[(ch['target']['node'],ch['target']['path'])]=a[frame]
    mats={}
    def world(i):
        if i not in mats:
            nd=nodes[i];mat=np.eye(4);mat[:3,:3]=Rotation.from_quat(channels.get((i,'rotation'),nd.get('rotation',[0,0,0,1]))).as_matrix();mat[:3,3]=channels.get((i,'translation'),nd.get('translation',[0,0,0]));mats[i]=world(parents[i])@mat if i in parents else mat
        return mats[i]
    bind=accessor(g,b,skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1);transform=np.array([world(i) for i in joints])@bind
    p,n,uv,js,ws=[accessor(g,b,attrs[k]) for k in ('POSITION','NORMAL','TEXCOORD_0','JOINTS_0','WEIGHTS_0')];w=ws.astype(np.float32)/255.;deformed=np.zeros_like(p);norm=np.zeros_like(n)
    for k in range(4):
        t=transform[js[:,k]];deformed+=(np.einsum('nij,nj->ni',t[:,:3,:3],p)+t[:,:3,3])*w[:,k,None];norm+=np.einsum('nij,nj->ni',t[:,:3,:3],n)*w[:,k,None]
    norm/=np.maximum(np.linalg.norm(norm,axis=1,keepdims=True),1e-8)
    if not np.isfinite(deformed).all():raise ValueError('nonfinite deformation')
    idx=accessor(g,b,pr['indices']).reshape(-1,3);mesh=vtk.vtkPolyData();points=vtk.vtkPoints();points.SetData(numpy_to_vtk(deformed,deep=True));mesh.SetPoints(points);cells=vtk.vtkCellArray();cells.SetData(numpy_to_vtkIdTypeArray(np.arange(0,3*(len(idx)+1),3,dtype=np.int64),deep=True),numpy_to_vtkIdTypeArray(idx.astype(np.int64).ravel(),deep=True));mesh.SetPolys(cells);mesh.GetPointData().SetNormals(numpy_to_vtk(norm,deep=True));mesh.GetPointData().SetTCoords(numpy_to_vtk(uv,deep=True))
    tex=g['textures'][g['materials'][pr['material']]['pbrMetallicRoughness']['baseColorTexture']['index']];view=g['bufferViews'][g['images'][tex['source']]['bufferView']];im=Image.open(io.BytesIO(b[view['byteOffset']:view['byteOffset']+view['byteLength']])).convert('RGB');arr=np.asarray(im);img=vtk.vtkImageData();img.SetDimensions(im.width,im.height,1);img.GetPointData().SetScalars(numpy_to_vtk(arr.reshape(-1,3),deep=True));texture=vtk.vtkTexture();texture.SetInputData(img);texture.InterpolateOn();mapper=vtk.vtkPolyDataMapper();mapper.SetInputData(mesh);actor=vtk.vtkActor();actor.SetMapper(mapper);actor.SetTexture(texture);actor.GetProperty().SetAmbient(.3);actor.GetProperty().SetDiffuse(.7)
    ren=vtk.vtkRenderer();ren.SetBackground(.075,.105,.15);ren.AddActor(actor);cam=ren.GetActiveCamera();cam.ParallelProjectionOn();lo=deformed.min(0);hi=deformed.max(0);c=(lo+hi)/2;radius=float(max(hi-lo));cam.SetFocalPoint(*c);cam.SetPosition(c[0]+radius*.20,c[1]+radius*.07,c[2]+radius*3);cam.SetViewUp(0,1,0);cam.SetParallelScale(radius*.60);ren.ResetCameraClippingRange();window=vtk.vtkRenderWindow();window.SetOffScreenRendering(1);window.SetSize(760,900);window.AddRenderer(ren);window.Render();capture=vtk.vtkWindowToImageFilter();capture.SetInput(window);capture.Update();writer=vtk.vtkPNGWriter();writer.SetFileName(str(output));writer.SetInputConnection(capture.GetOutputPort());writer.Write();window.Finalize();print(json.dumps({'file':source.name,'frame':frame,'triangles':len(idx),'bounds':[lo.tolist(),hi.tolist()],'render':str(output),'scope':'CPU skin/base-color only'}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('--frame',type=int,default=0);a=p.parse_args();render(a.source,a.output,a.frame)
if __name__=='__main__':main()
