# LEXID MOV2RIG v0.1.0 — preflight

Baseline upstream: b3d30868f1622b031c51531d69fb9097d275f19b.
The original main branch is unchanged. This independently authored diagnostic does not modify source media or install anything.

## Windows / Linux
Install a Python 3.12 environment (upstream capture baseline), FFmpeg/ffprobe, and only the tools needed for the selected pipeline. In PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install numpy scipy opencv-python-headless ai-edge-litert
.\.venv\Scripts\python.exe lexid/preflight.py --profile capture
```

Check wheel availability for the actual OS and Python version before installing; use Linux/WSL if compatible Windows packages are unavailable. Add Blender 4.3 to PATH for custom-rig inspection, and Node/npm for offline HTML. The upstream capture guide specifies how to obtain the compatible float pose model; no model weights are included here.

```sh
python lexid/preflight.py --profile capture --profile glb --video input.mp4
python lexid/preflight.py --profile capture --anchors anchors.json --frames 300
python -m unittest discover -s tests -p 'test_lexid_preflight.py' -v
```

The JSON report uses exit code 0 for passing presence/input checks and 1 for failed checks. Frame limits refer to normalized source.mp4 (take.json), not the original variable-rate clip. The GLB profile checks Blender for custom models; procedural robots do not require Blender. HTML requires separately installing Three.js and esbuild; movie requires Chromium; native rendering needs working EGL. Presence does not prove runtime compatibility.

## Release gates
- Confirm upstream permission for modification and commercial redistribution (no LICENSE or LICENSE.md located at baseline).
- Run real video decode, capture, overlay, solve, retarget and output tests on representative footage; compare IDs, audio timing and feet/hand contacts.
- Inspect actual FATE REELS rig candidates, preserve originals, verify bone mapping and skin weights before retargeting.
- Add multi-person detection/association with explicit crossing and occlusion QA; do not claim precise hidden depth.
- Add FBX/BVH/VRMA exports and UI/MCP only after tested core and permission gates.

## v0.2.0-alpha: detection association

Supply precomputed, normalized-frame detections as a JSON array of frame arrays. Each detection is [pelvis_x, pelvis_y, standing_height] in pixels. Frame zero must contain exactly the selected performers (1–4). Subsequent frames accept at most eight detections. Example:

```json
[[[100,200,300],[400,200,300]],[[120,200,300],[380,200,300]],[[140,200,300],[360,200,300]]]
```

```sh
python -m lexid.tracking detections.json --people 2 --out tracking-review.json
python -m unittest discover -s tests -p 'test_lexid_*.py' -v
```

Exit 0 means no flagged intervals, 2 means review required, 1 means input/output error. The report contains candidate anchors, frame count and issues. It is NOT directly a capture.py anchors file: inspect identities and gaps against the footage, then export the reviewed anchors object separately. The upstream capture interpolates missing anchors and holds endpoints, so do not automatically feed unresolved tracks into capture. No detection model, appearance-based re-identification or validated real-video accuracy is included. Constant-velocity prediction can fail under fast motion, full occlusion and camera motion. Expired tracks remain missing rather than being assigned new identities.

v0.1.1 preflight additionally handles UTF-8 BOM, rejects duplicate JSON object keys and validates positive integer frame counts. The existing CI matrix now runs all LEXID tests.

## v0.3.0-alpha: local video, rig and review adapters

Install a compatible MediaPipe Tasks Python distribution and OpenCV in the local environment. Obtain an authorized Pose Landmarker .task model separately. The existing capture stage still requires its own float TFLite model or MediaPipe wheel. No weights or media are bundled.

```sh
python scripts/source.py input.mp4 take
python -m lexid.detect take --model pose_landmarker.task --people 2 --appearance --out detection-review.json
python -m lexid.capture_reviewed take reviewed-anchors.json --pose-model pose_landmark_full.tflite --approved-source-sha256 SHA_FROM_TAKE_JSON
# Review overlay, gaps and corrections before running the existing solve and retarget commands.
python -m lexid.rigmap bone-inventory.json --preset mixamo --out mapping-review.json
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P lexid/export_fbx.py -- reviewed.glb output.fbx
python -m lexid.studio
python -m lexid.mcp_server
```

The first normalized frame must show exactly the selected performers. The torso-length height estimate and optional clothing histogram are heuristics, not biometric identity recognition. The detector report must be reviewed before use: extract only corrected anchors into a separate JSON object. The capture wrapper requires first and last frame coverage and stops before motion solving. Review the generated overlay and gaps first. For VRM use an optional role-to-bone-name JSON map with --vrm-roles; for Rigify use a clean export rig, not the control rig. Inspect all bone mappings and export results manually. The studio is a lightweight JSON review GUI, not a 3D editor. The optional local MCP server requires the MCP Python SDK and a compatible stdio client; it is not a registered ChatGPT plugin. The Windows CI builds a review-only executable and smoke-tests its tracking function; it does not bundle Blender or pose models.

Release hold: actual video inference, real character retargeting, FBX round-trip QA, GUI interaction, MCP client integration and packaging results must be verified separately. Do not redistribute upstream components commercially until permission is confirmed.
