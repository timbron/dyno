# Software

What to install on the Windows development PC. Checked 2026-12-30.

## Required

| Software | Version | Used for |
| --- | --- | --- |
| Godot (standard, not .NET) | 4.7.2-stable, same as CI | Run and build the game |
| Git for Windows (includes Git Bash) | Current | Source control; `tests/ci/run_godot.sh` |
| Python with `gdtoolkit==4.*` | Python 3.13, same as CI | `gdlint` |
| Claude Code | Current | Code, scenes, shaders |

## For art and assets

| Software | Version | Used for |
| --- | --- | --- |
| Blender | 5.1 or newer | Build props; fix, resize and export bought models as `.glb` |
| Claude Desktop with the Blender connector | Official Blender Lab connector | Lets Claude drive Blender; also needs its add-on inside Blender |
| Godot MCP Runtime | Current; needs Node.js | Lets Claude run the game and check screenshots; no Godot add-on |

The connector and MCP server let Claude run code on the PC. Save work first.

## Optional

| Software | Used for | Check first |
| --- | --- | --- |
| Tripo | AI models for props and background creatures | Two-legged, long-tailed rig; licence |
| Meshy | Same | Free tier is non-commercial; animal rig is dog-like |

## Not covered by software

Buy or source these: a rigged, animated T-rex and a matching jungle set. Test one free model
at far, normal and close zoom before paying. Third-party assets still need approval
(`CLAUDE.md`, rule 10) and an entry in `assets/CREDITS.md`.
