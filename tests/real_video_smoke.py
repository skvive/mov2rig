"""Real-media inference smoke. It does not certify tracking or full capture."""
import argparse
import hashlib
import json
from pathlib import Path
import cv2
import mediapipe as mp
from lexid.detect import anchor

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path);p.add_argument("model",type=Path);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    opts=mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(a.model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,num_poses=4)
    cap=cv2.VideoCapture(str(a.video))
    total=valid=0
    timestamps=[]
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
                if any(anchor(pose,w,h) is not None for pose in result.pose_landmarks):
                    valid+=1;timestamps.append(t)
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
if __name__=="__main__":
    main()
