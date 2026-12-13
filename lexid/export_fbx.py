"""Blender-only conversion of a reviewed animated GLB to a new FBX."""
import argparse
import sys
from pathlib import Path
import bpy

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.source.suffix.lower()!=".glb" or a.output.suffix.lower()!=".fbx" or a.output.exists():
        p.error("use an existing GLB and a new FBX path")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=str(a.source.resolve(strict=True))):
        raise RuntimeError("GLB import failed")
    rigs=[o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
    if len(rigs)!=1:
        raise ValueError("one reviewed armature required")
    rig=rigs[0]
    if not rig.animation_data or not (rig.animation_data.action or len(rig.animation_data.nla_tracks)):
        raise ValueError("no rig animation found")
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.context.scene.objects:
        if o==rig or (o.type=="MESH" and o.find_armature()==rig):
            o.select_set(True)
    status=bpy.ops.export_scene.fbx(filepath=str(a.output.resolve()),use_selection=True,
        object_types={"ARMATURE","MESH"},add_leaf_bones=False,bake_anim=True,
        bake_anim_use_all_actions=False,bake_anim_use_nla_strips=False,bake_anim_simplify_factor=0.0)
    if "FINISHED" not in status or not a.output.is_file() or not a.output.stat().st_size:
        raise RuntimeError("FBX export failed; inspect partial output")
if __name__=="__main__":
    main()
