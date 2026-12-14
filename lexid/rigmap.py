"""Resolve exact humanoid bone names from inventory, never silently guess."""
import argparse
import json
from pathlib import Path
from .preflight import unique_object

TORSO={
 "mixamo":{"pelvis":"Hips","core":"Spine","chest":"Spine2","neck":"Neck","head":"Head"},
 "vrm":{"pelvis":"hips","core":"spine","chest":"chest","neck":"neck","head":"head"},
 "rigify":{"pelvis":"DEF-spine","core":"DEF-spine.001","chest":"DEF-spine.003","neck":"DEF-spine.004","head":"DEF-spine.006"},
}
LIMBS={
 "mixamo":("Arm","ForeArm","Hand","UpLeg","Leg","Foot"),
 "vrm":("UpperArm","LowerArm","Hand","UpperLeg","LowerLeg","Foot"),
 "rigify":("upper_arm","forearm","hand","thigh","shin","foot"),
}
OPTIONAL={"core","neck","hand1","hand-1","boot1","boot-1"}

def candidate_map(preset,bones,vrm_roles=None):
    if preset not in TORSO or not isinstance(bones,list) or not all(isinstance(x,str) and x for x in bones) or len(set(bones))!=len(bones):
        raise ValueError("invalid preset or bone inventory")
    spec=dict(TORSO[preset])
    for side,suffix in (("Left","1"),("Right","-1")):
        for role,stem in zip(("arm","fore","hand","thigh","shin","boot"),LIMBS[preset]):
            spec[role+suffix]=("DEF-"+stem+"."+side[0]) if preset=="rigify" else (side.lower() if preset=="vrm" else side)+stem
    mapping={}
    issues=[]
    for role,name in spec.items():
        if preset=="vrm" and vrm_roles is not None:
            matches=[vrm_roles[name]] if name in vrm_roles and vrm_roles[name] in bones else []
        elif preset=="mixamo":
            matches=[b for b in bones if b.split(":")[-1] in (name,"mixamorig"+name)]
        else:
            matches=[b for b in bones if b==name]
        if len(matches)==1:
            mapping[role]=matches[0]
        else:
            mapping[role]=None
            if len(matches)>1 or role not in OPTIONAL:
                issues.append({"role":role,"candidates":matches})
    used=[b for b in mapping.values() if b is not None]
    if len(set(used))!=len(used):
        issues.append({"type":"duplicate_target"})
    return {"map":mapping,"review_required":True,"issues":issues,
            "required_roles_resolved":not issues,
            "note":"Review hierarchy, rest orientation, constraints and weights in Blender; names alone are not certification."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("inventory",type=Path,help="JSON list of actual bone names")
    p.add_argument("--preset",choices=TORSO,required=True)
    p.add_argument("--vrm-roles",type=Path,help="optional VRM humanoid role-to-node-name object")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=unique_object)
    roles=read(a.vrm_roles) if a.vrm_roles else None
    if roles is not None and (not isinstance(roles,dict) or not all(isinstance(v,str) for v in roles.values())):
        p.error("VRM roles must map strings to bone names")
    result=candidate_map(a.preset,read(a.inventory),roles)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    return 0 if result["required_roles_resolved"] else 2

if __name__=="__main__":
    raise SystemExit(main())
