# Licensing and release gates

Upstream reviewed: dextune/mov2rig commit 5cd751484904f80a7489c066270ae3d6b0cdc34f.
See https://github.com/dextune/mov2rig/blob/5cd751484904f80a7489c066270ae3d6b0cdc34f/docs/licensing.md.

The original core software and original documentation are MIT under DEXTUNE's notice in LICENSE. The original Blender adapter scripts/retarget.py is identified by upstream as GPL-3.0-or-later; see LICENSES/GPL-3.0-or-later.txt. Preserve the notices and applicable corresponding source when distributing. This fork retains the older upstream baseline b3d30868; the current upstream licensing guide describes the current upstream revision. Before release, review exact baseline differences and component coverage. These notices do not grant a license for the user's independent LEXID additions or third-party assets. No blanket relicensing is asserted.

Do not distribute upstream demonstration screenshots, icons or robot artwork without separate clearance. Review exact dependency, model, character, source footage and audio rights. Keep the repository snapshot as a private archival backup rather than a release bundle. The review-only Windows EXE does not bundle upstream robot assets, Blender or model weights; audit its bundled Python dependencies and notices before external redistribution.

## Gates

- Confirm source and license inventory for exact release.
- Pass real-video inference, cross-platform tests, MCP protocol and Blender roundtrip.
- Complete actual character retarget, FATE REELS model clearance and GUI interaction tests.
- Register and test remote ChatGPT-compatible MCP separately from the local stdio smoke.
- No production release until all required gates pass.
