"""Minimal local Motion Studio review utility; no network or automatic exports."""
import json
import sys
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from lexid.tracking import associate
from lexid.rigmap import candidate_map
from lexid.preflight import unique_object
from lexid.timeline import open_view
from lexid.glb_relative_retarget import read_glb

def viewer_path():
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'MotionStudio-MeshViewer.html'

def inspect_glb(path):
    g,_=read_glb(path)
    triangles=0
    for mesh in g.get('meshes',[]):
        for pr in mesh.get('primitives',[]):
            if pr.get('mode',4)!=4:raise ValueError('triangle primitive required')
            a=pr.get('indices',pr['attributes']['POSITION'])
            n=g['accessors'][a]['count']
            if n%3:raise ValueError('incomplete triangle')
            triangles+=n//3
    size=path.stat().st_size
    return {'file':path.name,'bytes':size,'triangles':triangles,'mobile_geometry_budget_pass':triangles<=150000 and size<=45*1024**2,'skins':len(g.get('skins',[])),'animations':[a.get('name','unnamed') for a in g.get('animations',[])],'release_ready':False,'note':'Geometry budget only; artist and device QA required.'}

def main():
    root=tk.Tk()
    root.title("LEXID Motion Studio - Review Alpha")
    root.geometry("820x600")
    frame=ttk.Frame(root,padding=18)
    frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="Motion Studio | Review Alpha",font=("Segoe UI",20)).pack(anchor="w")
    ttk.Label(frame,text="Local detection JSON and humanoid inventory review. No automatic acceptance.").pack(anchor="w")
    people=tk.IntVar(value=2)
    preset=tk.StringVar(value="mixamo")
    bar=ttk.Frame(frame)
    bar.pack(fill="x",pady=12)
    ttk.Label(bar,text="People").pack(side="left")
    ttk.Spinbox(bar,from_=1,to=4,textvariable=people,width=5).pack(side="left",padx=8)
    ttk.Combobox(bar,textvariable=preset,values=("mixamo","vrm","rigify"),state="readonly",width=12).pack(side="left",padx=8)
    report=None
    output=tk.Text(frame,wrap="none",font=("Consolas",10))
    def run(kind):
        nonlocal report
        path=filedialog.askopenfilename(filetypes=[("JSON","*.json")])
        if not path:return
        try:
            data=json.loads(Path(path).read_text(encoding="utf-8-sig"),object_pairs_hook=unique_object)
            report=associate(data,people.get()) if kind=="tracks" else candidate_map(preset.get(),data)
            output.delete("1.0","end")
            output.insert("end",json.dumps(report,indent=2))
        except Exception as exc:
            report=None
            messagebox.showerror("Review failed",str(exc))
    def save():
        if report is None:return
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON","*.json")])
        if not path:return
        try:
            with Path(path).open("x",encoding="utf-8") as f:
                json.dump(report,f,indent=2,allow_nan=False)
        except OSError as exc:
            messagebox.showerror("Save failed",str(exc))
    ttk.Button(bar,text="Review detections",command=lambda:run("tracks")).pack(side="left",padx=4)
    ttk.Button(bar,text="Map bones",command=lambda:run("rig")).pack(side="left",padx=4)
    ttk.Button(bar,text="Save report",command=save).pack(side="left",padx=4)
    def timeline():
        path=filedialog.askopenfilename(filetypes=[("Skeleton JSON","*.json")])
        if not path:return
        try:
            data=json.loads(Path(path).read_text(encoding="utf-8-sig"),object_pairs_hook=unique_object)
            open_view(root,data)
        except Exception as exc:
            messagebox.showerror("Timeline failed",str(exc))
    ttk.Button(frame,text="Open solved 3D skeleton timeline",command=timeline).pack(anchor="w",pady=6)
    extras=ttk.Frame(frame);extras.pack(fill="x",pady=6)
    def mesh_viewer():
        asset=viewer_path()
        if not asset.is_file():
            messagebox.showerror("Viewer missing","Use the separately built offline MeshViewer HTML or packaged EXE.")
            return
        if not webbrowser.open(asset.resolve().as_uri()):
            messagebox.showwarning("Browser","Open the bundled HTML with your approved browser.")
    def inspect():
        nonlocal report
        path=filedialog.askopenfilename(filetypes=[("GLB","*.glb")])
        if not path:return
        try:
            report=inspect_glb(Path(path));output.delete("1.0","end");output.insert("end",json.dumps(report,indent=2))
        except Exception as exc:
            report=None;messagebox.showerror("GLB QA failed",str(exc))
    ttk.Button(extras,text="Open textured 3D viewer",command=mesh_viewer).pack(side="left",padx=4)
    ttk.Button(extras,text="Inspect GLB / mobile budget",command=inspect).pack(side="left",padx=4)
    output.pack(fill="both",expand=True)
    root.mainloop()

if __name__=="__main__":
    if "--self-test" in sys.argv:
        result=associate([[[10,20,100]],[[12,20,100]]],1)
        if getattr(sys,"frozen",False):
            asset=viewer_path()
            if not asset.is_file() or "window.lexidQA" not in asset.read_text(encoding="utf-8"):
                raise SystemExit(2)
        raise SystemExit(0 if not result["review_required"] else 1)
    main()
