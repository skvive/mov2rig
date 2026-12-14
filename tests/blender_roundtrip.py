"""Create a synthetic weighted humanoid fixture, or verify a reimported FBX.
Run only in a fresh Blender background process.
"""
import argparse
import json
import sys
from pathlib import Path
import bpy

def build(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm=bpy.data.armatures.new("FixtureArmature")
    rig=bpy.data.objects.new("FixtureRig",arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bone=arm.edit_bones.new("Hips")
    bone.head=(0,0,0);bone.tail=(0,0,1)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.primitive_cube_add(size=0.5,location=(0,0,0.5))
    mesh=bpy.context.object
    mesh.name="WeightedFixture"
    group=mesh.vertex_groups.new(name="Hips")
    group.add(list(range(len(mesh.data.vertices))),1.0,"REPLACE")
    mod=mesh.modifiers.new("Skin","ARMATURE");mod.object=rig
    mesh.parent=rig
    scene=bpy.context.scene
    scene.render.fps=24;scene.frame_start=1;scene.frame_end=12
    p=rig.pose.bones["Hips"];p.rotation_mode="XYZ"
    for f,a in ((1,0.0),(12,0.7)):
        p.rotation_euler=(0,a,0);p.keyframe_insert(data_path="rotation_euler",frame=f)
    status=bpy.ops.export_scene.gltf(filepath=str(path),export_format="GLB",export_animations=True)
    if "FINISHED" not in status or not path.is_file():
        raise RuntimeError("fixture export failed")

def verify(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    status=bpy.ops.import_scene.fbx(filepath=str(path))
    if "FINISHED" not in status:raise RuntimeError("FBX import failed")
    rigs=[o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
    if len(rigs)!=1:raise ValueError("expected one armature")
    rig=rigs[0]
    meshes=[o for o in bpy.context.scene.objects if o.type=="MESH" and o.find_armature()==rig]
    if not meshes or not rig.animation_data or not rig.animation_data.action:raise ValueError("missing skin or animation")
    action=rig.animation_data.action
    a,b=action.frame_range
    if b-a<1:raise ValueError("animation too short")
    scene=bpy.context.scene
    fps=scene.render.fps/scene.render.fps_base
    expected=11/24
    duration=(b-a)/fps
    if abs(duration-expected)>1/fps+1e-6:
        raise ValueError(f"FBX timing mismatch: {duration:.6f}s vs {expected:.6f}s")
    bone=rig.pose.bones.get("Hips")
    if bone is None:raise ValueError("missing Hips")
    scene.frame_set(round(a));m1=bone.matrix.copy()
    scene.frame_set(round(b));m2=bone.matrix.copy()
    change=max(abs(m1[i][j]-m2[i][j]) for i in range(4) for j in range(4))
    if change<0.01:raise ValueError("motion lost")
    print(json.dumps({"fixture":"synthetic one-bone skinned mesh","armatures":len(rigs),"meshes":len(meshes),"action_range":[a,b],"matrix_change":change,"fps":fps,"duration_seconds":duration,"expected_seconds":expected}))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("build","verify"))
    p.add_argument("path",type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.mode=="build":
        if a.path.exists():p.error("new fixture output required")
        build(a.path.resolve())
    else:verify(a.path.resolve(strict=True))
