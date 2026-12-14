"""Real-media inference smoke. It does not certify tracking or full capture."""
import argparse
import hashlib
import json
import sys
from fractions import Fraction
import numpy as np
from pathlib import Path
import cv2
import mediapipe as mp
from lexid.detect import anchor

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path);p.add_argument("model",type=Path);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--motion-out",type=Path,help="optional single-actor solved motion NPZ")
    a=p.parse_args()
    opts=mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(a.model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,num_poses=4)
    cap=cv2.VideoCapture(str(a.video))
    total=valid=0
    timestamps=[]
    poses=[];boxes=[]
    fps=cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or not 1<=fps<=240:raise RuntimeError("video open/fps failed")
    try:
        with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as model:
            while total<90:
                ok,frame=cap.read()
                if not ok:break
                h,w=frame.shape[:2]
                t=round(total*1000/fps)
                result=model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)),t)
                accepted=[(i,anchor(pose,w,h)) for i,pose in enumerate(result.pose_landmarks)]
                accepted=[(i,p) for i,p in accepted if p is not None]
                if accepted:
                    valid+=1;timestamps.append(t)
                if a.motion_out:
                    if len(accepted)!=1 or len(result.pose_world_landmarks)!=len(result.pose_landmarks):
                        raise RuntimeError(f"single-actor motion fixture ambiguous at frame {total}")
                    i,box=accepted[0]
                    norm=result.pose_landmarks[i];world=result.pose_world_landmarks[i]
                    poses.append([[p.x*w,p.y*h,-q.z,min(p.visibility,p.presence)] for p,q in zip(norm,world)])
                    boxes.append(box)
                total+=1
    finally:
        cap.release()
    def sha(path):
        with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
    report={"frames_read":total,"valid_pose_frames":valid,"valid_timestamps_ms":timestamps,"fps":fps,
            "source_sha256":sha(a.video),"model_sha256":sha(a.model),"scope":"real video inference only; demo may contain overlays"}
    with a.out.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2)
    print(json.dumps(report))
    if total<10 or valid/total<0.5:raise RuntimeError("real video pose smoke below threshold")
    if a.motion_out:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        from solve import solve
        pose=np.asarray(poses,dtype=np.float32);box=np.asarray(boxes,dtype=np.float32)
        if pose.shape!=(total,33,4) or not np.isfinite(pose).all() or not np.isfinite(box).all():
            raise RuntimeError("invalid pose arrays")
        solved=solve(pose,box,fps,False)
        if any(not np.isfinite(v).all() or v.shape!=(total,7) for v in solved.values()):
            raise RuntimeError("invalid solved motion")
        with a.motion_out.open("xb") as out:
            np.savez_compressed(out,source=sha(a.video),rate=str(Fraction(fps).limit_denominator(1001)),**solved)
        print(f"Actual video solved: {total} frames, {len(solved)} links at {fps:g} fps")
if __name__=="__main__":
    main()
