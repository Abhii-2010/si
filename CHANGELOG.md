# Project SI — Shared Engineering Changelog

All notable changes, verified baselines, and team checkpoints are recorded here. Do not record unverified features.

## [Unreleased] — Working Tree on `phase-1/windows-app-control` (above `1502d9c`)

### Observed Uncommitted Changes (Preserved)
- `si_core/voice.py` (`+124 / -?` lines): Upgraded 7 soft neural + Piper presets (`ava`, `velvet`, `aria`, `emma`, `jarvis`, `andrew`, `sonia`), humanized spoken-text path/unit normalizer (`prepare_spoken_text`), softened Piper noise scaling, and 22ms cosine fade envelope (`_apply_soft_envelope_wav`).
- `si_core/brain.py`: Added `_MASTER_CURRICULUM` (23 skill playbooks), `_MASTER_ERROR_LESSONS` (8 verified error lessons), and `train_jarvis_curriculum()` integrated into `consolidate_and_train()`.
- `si_core/agent.py`: Updated `SYSTEM_INSTRUCTION` dual-intelligence directives, model timeout cooldowns (`90s` on read timeout / `404`), tool round/token budgets (`12` rounds Gemini, `6` Ollama), and error `recovery_hint` injection inside `_execute_single_tool`.
- `si_core/connectivity.py`: Allowed `refresh_network_fast` to recover `"degraded"` Gemini status automatically once internet is online.
- `si_core/skills_kb.py`: Expanded `_PLAYBOOKS` to `6` domain playbooks (`compact` returns up to `2`).
- `frontend/src/App.jsx`: Synced default fallback voice preset labels with the new Soft Voice Pack.
- `start_si.bat`: **Defect observed** — `pushd frontend` moved from line 13 to line 22 after `server.py`, breaking fresh cold-start frontend builds (`popd` runs unmatched).

### Added Audit & Documentation Baseline
- `SYSTEM_ARCHITECTURE.md` — Verified end-to-end architecture & request lifecycle trace.
- `CAPABILITY_MATRIX.md` — Verified status across all 47 tools, memory, voice, vision, and security.
- `SECURITY_AUDIT.md` — Verified security findings (`SEC-01`..`SEC-06`, `REL-01`).
- `IMPROVEMENT_ROADMAP.md` — 12-phase incremental engineering plan.
- `CHANGELOG.md` & `ROADMAP.md` — Shared two-AI coordination changelog and task board.

## [1502d9c] — Prior Committed Baseline (`main`, `phase-1/windows-app-control`)
- Agent Mesh UI (`AgentMeshCanvas.jsx`, `App.jsx`, `App.css`), Gemini-first online routing + Ollama offline fallback (`router.py`), Personal Model Switcher (`switch_model` + `/api/model/switch`), Full Approval toggle (`safety.py`), Upgraded Approval/Execution cards, Single-Command Laptop Control (`laptop_control.py`), Adaptive Brain tables (`storage.py`, `brain.py`), and enhanced `run_terminal_command` (`tools_files_dev.py`).
