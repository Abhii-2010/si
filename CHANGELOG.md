# Project SI — Shared Engineering Changelog

All notable changes, verified baselines, and team checkpoints are recorded here. Do not record unverified features.

## [Phase 2] — Branch `phase-2/autonomous-windows-intelligence`

### Frontend Intelligence Visibility (`b057dcd`)
- `frontend/src/components/ProviderSettingsModal.jsx`, `CommandCenterDrawer.jsx`, `App.jsx`, `App.css`: Added `privacy_policy` selector (`strict`/`balanced`/`local_only`), routing explanation notes & privacy badges on responses, post-action tool verification pills, active/recent `Plan`/`PlanStep` viewer with Pause/Resume/Cancel controls, and `/api/intelligence/telemetry` metrics in System tab; fixed default `fullApproval` state to `false`.

### Windows UI Automation & Install Gate Hardening (`727ac12`)
- `si_core/windows_uia.py`, `si_core/tools_desktop.py`, `si_core/tools.py`, `si_core/agent.py`, `si_core/verifier.py`: Implemented native `comtypes` `UIAutomationCore.dll` inspection (`uia_inspect`), semantic selector lookup, pattern-first execution (`uia_action`) with bounded retries & before/after UI state verification, and password field redaction/blocking.
- `si_core/safety.py`: Enforced explicit confirmation on `install_app_winget` even when `full_approval=True` and corrected `is_full_approval_enabled()` fallback default to `"false"`.
- `tests/test_windows_uia.py`: Added 3 automated UIA & safety gate tests.

### Offline WinRT OCR & Privacy-Guarded Visual Intelligence (`78852ca`)
- `si_core/vision.py`, `si_core/tools_desktop.py`, `si_core/tools.py`, `si_core/agent.py`: Built offline Windows `Windows.Media.Ocr` extraction (`ocr_screen_read`), text bounding-box grounding, Pillow/NumPy screenshot diff & unexpected UI change checks (`verify_screen_change`), and `check_screenshot_cloud_permission` guarding Gemini Vision against sensitive windows/secrets/`local_only` policy.
- `tests/test_vision_and_ocr.py`: Added 4 real-WinRT OCR, diff, and screenshot privacy tests.

### Autonomous Dependency-Aware Plan Engine & Pause/Resume/Recovery (`564293b`)
- `si_core/planner.py`, `si_core/safety.py`, `si_core/storage.py`, `si_core/agent.py`, `server.py`, `frontend/src/`: Implemented `AutonomousPlanExecutor`, DAG cycle validation, persisted checkpoint transitions, cooperative pause/resume/cancel (`POST /api/plans/{plan_id}/{pause,resume,cancel}`), transient-only step retries, per-step `safety.assess_tool_call` gates, downstream skip propagation on postcondition failure, and `recover_and_resume_plan` checkpoint recovery.
- `tests/test_autonomous_planner.py`: Added 3 DAG, approval-gate, pause/resume/cancel, and interrupted-recovery tests.

### Bounded Resource & Concurrency Governance (`62e6a8a`)
- `si_core/resources.py`, `si_core/providers.py`, `si_core/agent.py`, `si_core/router.py`, `server.py`: Replaced unbounded threads with `CHAT_POOL`/`BACKGROUND_POOL`/`TOOL_POOL`, wrapped streaming LLM providers in `BoundedSemaphore` slots (`Ollama=1`, `Gemini=3`, `Compat=2`), added `/api/resources`, and wired RAM/4GB-VRAM capacity checks into local routing.
- `tests/test_resource_governance.py`: Added 3 semaphore, 4GB VRAM pressure, and bounded pool tests (`26/26` tests passing).

## [Phase 1] — Branch `phase-1/security-and-intelligence`

### Security & Critical Hotfixes (`4f1fd81`)
- `server.py`: Fixed `_launch_background_job` `router.classify_route` + `retry_count` propagation, bound default host to `127.0.0.1`, replaced wildcard CORS with explicit localhost origins, added `local_security_middleware` (`Origin`/`Sec-Fetch-Site` CSRF guard + `X-SI-Token` auth + DOM meta/session bootstrap), and invoked `storage.reconcile_interrupted_jobs()` at startup.
- `si_core/safety.py` & `si_core/storage.py`: Enforced unconditional confirmation gates for irreversible power actions, `fs_delete`, destructive CLI patterns, and sensitive browser operations even when `full_approval=True`; set default `full_approval="false"`; expanded `is_protected_path`; enabled SQLite `WAL` mode.
- `si_core/tools_web.py`: Added multi-IP `_is_public_url` SSRF checks + Playwright `page.route` interception on `browser_automate` and `[UNTRUSTED_WEB_CONTENT]` framing on extracted web content.
- `start_si.bat`, `frontend/src/main.jsx`, `frontend/src/utils/apiClient.js`: Repaired `pushd frontend` placement and wired transparent `X-SI-Token` injection on same-origin `/api/` fetches.
- `tests/test_security_and_hotfixes.py`: Added 7 regression & security unit/API tests.

### Intelligence Telemetry & Privacy-Aware Routing (`cf3d4b3`)
- `si_core/telemetry.py`, `si_core/providers.py`, `si_core/storage.py`: Captured real `latency_ms`, `ttft_ms`, reported `input_tokens`/`output_tokens` (strictly `None` if unavailable — never fabricated), fallback lineage, tool counts, and `estimated_cost_usd` (`GET /api/intelligence/telemetry`).
- `si_core/privacy.py`, `si_core/router.py`, `si_core/agent.py`, `server.py`: Implemented `public`/`normal`/`sensitive`/`local_only` classifier, credential/secret detection, `strict`/`balanced`/`local_only` routing policies preventing cloud leaks, cache exclusion for sensitive/local prompts, and transparent `routing_explanation`.
- `tests/test_telemetry_and_privacy.py`: Added 2 unit/API tests verifying zero fabricated tokens and strict cloud blocking.

### Structured Task Planner & Post-Action Verification (`76b64ec`)
- `si_core/planner.py` & `si_core/storage.py`: Added typed `Plan`/`PlanStep` DAG with preconditions, postconditions, retry/timeout metadata, cancellation, and SQLite `task_plans` checkpoints (`GET /api/plans`, `GET /api/plans/{job_id}`).
- `si_core/verifier.py`, `si_core/agent.py`: Added real postcondition verification (`launch_app` process/window check, `fs_write` existence+content match, `fs_copy_or_move` src/dst check, `fs_delete`, `switch_model`, `browser_automate` state/screenshot check).
- `tests/test_planner_failover_and_verifier.py`: Added 4 regression tests covering online Gemini, offline Ollama, simulated failover, cancellation checkpoints, and tool verification (`13` tests total passing).

## [26c406b] — Phase 0 Checkpoint & Audit Baseline on `phase-1/security-and-intelligence`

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
