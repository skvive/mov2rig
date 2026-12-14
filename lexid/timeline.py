"""Interactive, offline 3D skeleton projection and frame timeline."""
from fractions import Fraction
import math
import re
from .motion_preview import CHAINS, JOINTS

def validate(data):
    if not isinstance(data,dict) or data.get("schema")!="lexid-skeleton-v1":
        raise ValueError("invalid skeleton schema")
    n=data.get("frames")
    fps=Fraction(data["rate"])
    actors=data.get("actors")
    if type(n) is not int or not 1<=n<=18000 or not 1<=fps<=240 or not isinstance(actors,dict) or not 1<=len(actors)<=4:
        raise ValueError("invalid timeline")
    if not re.fullmatch(r"[0-9a-f]{64}",str(data.get("source",""))):
        raise ValueError("invalid source hash")
    for name,joints in actors.items():
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,30}",name) or not isinstance(joints,dict) or set(joints)!=set(JOINTS):
            raise ValueError("invalid actor joints")
        for rows in joints.values():
            if not isinstance(rows,list) or len(rows)!=n:
                raise ValueError("invalid joint timeline")
            for p in rows:
                if not isinstance(p,list) or len(p)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e4 for x in p):
                    raise ValueError("invalid 3D joint")
    return float(fps),n

def project(point,yaw,pitch):
    x,y,z=point
    c,s=math.cos(yaw),math.sin(yaw)
    x,z=c*x+s*z,-s*x+c*z
    c,s=math.cos(pitch),math.sin(pitch)
    return x,c*y-s*z,s*y+c*z

def open_view(parent,data):
    import tkinter as tk
    from tkinter import ttk
    import time
    fps,n=validate(data)
    window=tk.Toplevel(parent)
    window.title("Motion Studio | 3D skeleton timeline")
    window.geometry("920x640")
    canvas=tk.Canvas(window,background="#111827",highlightthickness=0)
    canvas.pack(fill="both",expand=True)
    bar=ttk.Frame(window,padding=8);bar.pack(fill="x")
    idx=tk.DoubleVar(value=0); yaw=tk.DoubleVar(value=0); pitch=tk.DoubleVar(value=0)
    label=ttk.Label(bar);label.pack(side="left",padx=8)
    active=False
    start=0.0
    first=0
    colors=("#5eead4","#fbbf24","#f9a8d4","#93c5fd")
    def render(*_):
        if not window.winfo_exists():return
        i=min(n-1,max(0,round(idx.get())))
        w,h=max(1,canvas.winfo_width()),max(1,canvas.winfo_height())
        canvas.delete("all")
        canvas.create_text(12,12,anchor="nw",text="SOLVED 3D SKELETON | orbit and scrub",fill="#cbd5e1")
        for j,(name,points) in enumerate(data["actors"].items()):
            cx=w*(j+0.5)/len(data["actors"])
            scale=min(h/2.4,w/(2.1*len(data["actors"])))
            def screen(p):
                x,y,_=project([p[0],p[1]-0.85,p[2]],math.radians(yaw.get()),math.radians(pitch.get()))
                return cx+x*scale,h*.53-y*scale
            xy={joint:screen(rows[i]) for joint,rows in points.items()}
            for chain in CHAINS:
                for a,b in zip(chain,chain[1:]):
                    canvas.create_line(*xy[a],*xy[b],fill=colors[j],width=3)
            for x,y in xy.values():
                canvas.create_oval(x-3,y-3,x+3,y+3,fill=colors[j],outline="")
            canvas.create_text(cx,h-18,text=name,fill=colors[j])
        label.configure(text=f"Frame {i+1}/{n}  |  {i/fps:.2f}s")
    def tick():
        nonlocal active
        if not active or not window.winfo_exists():return
        target=first+int((time.monotonic()-start)*fps)
        idx.set(min(n-1,target));render()
        if target>=n-1:active=False;play.configure(text="Play")
        else:window.after(16,tick)
    def toggle():
        nonlocal active,start,first
        if active:active=False;play.configure(text="Play");return
        first=0 if round(idx.get())>=n-1 else round(idx.get())
        start=time.monotonic();active=True;play.configure(text="Pause");tick()
    def seek(_):
        nonlocal active
        active=False;play.configure(text="Play");render()
    play=ttk.Button(bar,text="Play",command=toggle);play.pack(side="left")
    ttk.Scale(bar,from_=0,to=max(1,n-1),variable=idx,command=seek).pack(side="left",fill="x",expand=True,padx=8)
    ttk.Label(bar,text="Orbit").pack(side="left")
    ttk.Scale(bar,from_=-180,to=180,variable=yaw,command=render).pack(side="left")
    ttk.Label(bar,text="Tilt").pack(side="left")
    ttk.Scale(bar,from_=-70,to=70,variable=pitch,command=render).pack(side="left")
    canvas.bind("<Configure>",render)
    window.after_idle(render)
