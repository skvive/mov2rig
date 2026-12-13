"""Independent, read-only environment and input checks for MOV2RIG."""
import argparse
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROFILES = {
    "capture": (("ffmpeg", "ffprobe"), ("numpy", "scipy", "cv2", "ai_edge_litert")),
    "glb": (("blender",), ()),
    "html": (("node", "npm"), ()),
    "movie": (("ffmpeg", "ffprobe"), ("playwright",)),
    "native": (("ffmpeg", "ffprobe"), ("moderngl",)),
}
RESERVED = {"source", "take", "pose", "overlay", "raw"}

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def anchors_valid(data, frames=None):
    if frames is not None and (type(frames) is not int or frames <= 0):
        raise ValueError("frames must be a positive integer")
    if not isinstance(data, dict) or not data:
        raise ValueError("anchors must be a nonempty object")
    seen = set()
    for name, rows in data.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,30}", name):
            raise ValueError("invalid track ID: " + repr(name))
        key = name.lower()
        if key in seen or key in RESERVED:
            raise ValueError("duplicate or reserved track ID: " + name)
        seen.add(key)
        if not isinstance(rows, list) or not rows:
            raise ValueError("empty anchors: " + name)
        previous = -1
        for row in rows:
            if not isinstance(row, list) or len(row) != 4 or any(
                type(x) not in (int, float) or not math.isfinite(x) for x in row
            ):
                raise ValueError("expected finite [frame,cx,cy,height]: " + name)
            f, _, _, h = row
            if int(f) != f or f <= previous or h < 32 or (frames is not None and f >= frames):
                raise ValueError("invalid frame order, range or height: " + name)
            previous = f
    return sorted(data)

def probe_video(path):
    if not path.is_file():
        raise ValueError("video file not found")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,avg_frame_rate,nb_frames",
         "-of", "json", str(path.resolve())],
        capture_output=True, text=True, timeout=30, check=True,
    )
    streams = json.loads(result.stdout).get("streams", [])
    if not streams or min(streams[0].get("width", 0), streams[0].get("height", 0)) <= 0:
        raise ValueError("no valid video stream")
    return streams[0]

def check(profiles, video=None, anchors=None, frames=None):
    report = {"python": sys.version.split()[0], "checks": [], "limitations": [
        "Presence checks do not prove binary compatibility or model accuracy.",
        "Video probe does not decode every frame; anchors refer to the normalized timeline.",
        "Node packages, Chromium, pose weights and EGL require separate runtime checks."
    ]}
    def record(name, ok, detail):
        report["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    commands = sorted({x for p in profiles for x in PROFILES[p][0]})
    modules = sorted({x for p in profiles for x in PROFILES[p][1]})
    for command in commands:
        path = shutil.which(command)
        record(command, path is not None, path or "not on PATH")
    for module in modules:
        try:
            found = importlib.util.find_spec(module) is not None
            record(module, found, "module found" if found else "not installed")
        except (ImportError, ValueError) as exc:
            record(module, False, str(exc))
    if video is not None:
        try:
            record("video", True, probe_video(video))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            record("video", False, str(exc))
    if anchors is not None:
        try:
            data = json.loads(anchors.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
            record("anchors", True, anchors_valid(data, frames))
        except (OSError, ValueError, OverflowError) as exc:
            record("anchors", False, str(exc))
    report["ok"] = all(x["ok"] for x in report["checks"])
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, action="append")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--anchors", type=Path)
    parser.add_argument("--frames", type=int, help="normalized frame count, not raw video count")
    args = parser.parse_args()
    if args.frames is not None and args.frames <= 0:
        parser.error("--frames must be positive")
    report = check(args.profile or ["capture"], args.video, args.anchors, args.frames)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0 if report["ok"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
