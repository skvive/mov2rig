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
