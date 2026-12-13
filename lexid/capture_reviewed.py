"""Run existing MOV2RIG stages only with explicitly reviewed anchors."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from lexid.preflight import anchors_valid, unique_object

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("job",type=Path)
    p.add_argument("reviewed_anchors",type=Path,help="human-reviewed plain anchors object")
    p.add_argument("--pose-model",type=Path,required=True,help="upstream float TFLite model or wheel, not .task")
    p.add_argument("--approved-source-sha256",required=True)
    a=p.parse_args()
    job=a.job.resolve(strict=True)
    source=job/"source.mp4"
    metadata=json.loads((job/"take.json").read_text())
    with source.open("rb") as f:
        actual=hashlib.file_digest(f,"sha256").hexdigest()
    if actual!=metadata["sha256"] or actual!=a.approved_source_sha256:
        p.error("source does not match reviewed timeline")
    anchors=json.loads(a.reviewed_anchors.read_text(encoding="utf-8-sig"),object_pairs_hook=unique_object)
    anchors_valid(anchors,metadata["frames"])
    if any(rows[0][0]!=0 or rows[-1][0]!=metadata["frames"]-1 for rows in anchors.values()):
        p.error("each reviewed track must explicitly cover first and last frames")
    if any((job/name).exists() for name in ("raw.npz","pose.npz","overlay.mp4")):
        p.error("use a fresh normalized job; existing processing outputs are preserved")
    scripts=Path(__file__).resolve().parents[1]/"scripts"
    def run(name,*args):
        subprocess.run([sys.executable,str(scripts/name),*map(str,args)],check=True)
    run("capture.py",job,a.reviewed_anchors.resolve(strict=True),"--model",a.pose_model.resolve(strict=True),"--mirror")
    run("overlay.py",job)
    run("review.py",job,"--out",job/"review-lexid")
    print("Capture complete. Review overlay and gaps before solving; no automatic retarget performed.")
    # The next invocation is deliberately separate: review results may require corrections.
    return 0

if __name__=="__main__":
    raise SystemExit(main())
