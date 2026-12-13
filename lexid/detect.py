"""Local multi-person pose detector for normalized MOV2RIG jobs."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
from .tracking import associate

def anchor(landmarks,width,height):
    if len(landmarks)!=33:
        return None
    def good(i):
        p=landmarks[i]
        return all(math.isfinite(v) for v in (p.x,p.y,p.visibility)) and p.visibility>=0.5
    if not all(good(i) for i in (11,12,23,24)):
        return None
    x=(landmarks[23].x+landmarks[24].x)*width/2
    y=(landmarks[23].y+landmarks[24].y)*height/2
    # Standing-height proxy from torso length, not fluctuating bounding-box height.
    sx=(landmarks[11].x+landmarks[12].x)*width/2
    sy=(landmarks[11].y+landmarks[12].y)*height/2
    h=math.hypot(x-sx,y-sy)*3.1
    if not (0<=x<width and 0<=y<height and h>=32):
        return None
    return [x,y,h]

def clothing(frame,landmarks,cv2):
    h,w=frame.shape[:2]
    points=[landmarks[i] for i in (11,12,23,24)]
    x0,x1=sorted((int(min(p.x for p in points)*w),int(max(p.x for p in points)*w)))
    y0,y1=sorted((int(min(p.y for p in points)*h),int(max(p.y for p in points)*h)))
    dx=(x1-x0)//5; dy=(y1-y0)//5
    crop=frame[max(0,y0+dy):min(h,y1-dy),max(0,x0+dx):min(w,x1-dx)]
    if crop.size<120:
        return None
    hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
    hist=cv2.calcHist([hsv],[0,1],None,[8,3],[0,180,0,256]).flatten()
    return (hist/hist.sum()).tolist() if hist.sum()>0 else None

def detect(job,model,people,appearance=False):
    import cv2
    import mediapipe as mp
    video=job/"source.mp4"
    metadata=json.loads((job/"take.json").read_text())
    with video.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=metadata["sha256"]:
            raise ValueError("source hash mismatch")
    rate=Fraction(metadata["rate"])
    options=mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model.resolve(strict=True))),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,num_poses=8)
    cap=cv2.VideoCapture(str(video))
    data=[]
    try:
        if not cap.isOpened():
            raise ValueError("cannot decode normalized video")
        with mp.tasks.vision.PoseLandmarker.create_from_options(options) as detector:
            for i in range(metadata["frames"]):
                ok,frame=cap.read()
                if not ok or frame.shape[:2]!=(metadata["height"],metadata["width"]):
                    raise ValueError(f"decode/dimension mismatch at frame {i}")
                rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                result=detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),int(i*1000/rate))
                row=[]
                for pose in result.pose_landmarks:
                    point=anchor(pose,metadata["width"],metadata["height"])
                    if point is not None:
                        feature=clothing(frame,pose,cv2) if appearance else None
                        row.append(point+[feature] if feature is not None else point)
                data.append(row)
            if cap.read()[0]:
                raise ValueError("extra decoded frames")
    finally:
        cap.release()
    report=associate(data,people)
    report["source_sha256"]=metadata["sha256"]
    report["appearance"]="clothing HSV" if appearance else "disabled"
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("job",type=Path)
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--people",type=int,choices=range(1,5),required=True)
    p.add_argument("--appearance",action="store_true")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=detect(a.job,a.model,a.people,a.appearance)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
    return 2 if result["review_required"] else 0

if __name__=="__main__":
    raise SystemExit(main())
