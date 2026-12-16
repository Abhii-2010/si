# SI — Verified Capability Matrix (Phase 2 Updated)

Status legend:
- **Working (Verified)**: Implementation inspected in source and verified live/in build.
- **Partial / Weak**: Implemented with notable reliability, verification, or scope gaps.
- **Broken**: Fails or throws due to missing symbol/bug observed in source.
- **Missing**: Not yet implemented.

| Domain | Capability | Status | Exact Implementation & Observed Reality |
|---|---|---|---|
| **Core Routing** | Hybrid Cloud + Local Failover | **Working (Verified)** | `router.build_execution_plan` routes online requests to Gemini (`gemini-3.5-flash-lite` first) and falls back to Ollama (`si-operator:latest`). |
| | Model Switcher (`API + UI + Tool`) | **Working (Verified)** | `POST /api/model/switch`, `tools.switch_model`, `_FAST_SWITCH_MODEL_RE`, and `.mesh-model-select` in `App.jsx`. |
| | Cost / Token Usage Telemetry | **Working (Verified)** | `si_core/telemetry.py` + `provider_telemetry` SQLite records latency, TTFT, reported input/output tokens (`None` if omitted), fallbacks, and known cost via `GET /api/intelligence/telemetry`. |
| | Privacy-Aware Local-Only Filter | **Working (Verified)** | `si_core/privacy.py` classifies `public` / `normal` / `sensitive` / `local_only`, blocks cloud routing for secrets/PII under `strict`/`balanced`/`local_only` policies, and emits transparent routing explanations. |
| **Agent Engine** | Streaming Multi-Round Tool Loop | **Working (Verified)** | `agent._run_provider_loop` streams chunks (`max_rounds=12` Gemini, `6` Ollama) with `ThreadPoolExecutor` tool execution. |
| | Deterministic Fast-Path (`<150ms`) | **Working (Verified)** | `_try_fast_path` handles volume/brightness/modes, telemetry, time, math, pending tasks, `switch_model`, single apps, URLs. |
| | Structured Planner & Autonomous Executor | **Working (Verified)** | `si_core/planner.py` provides `AutonomousPlanExecutor` DAG scheduling, state persistence, pause/resume/cancel endpoints, transient-only retries, per-step approval gates, postcondition failure halts, and `recover_and_resume_plan`. |
| | Post-Action Tool Verification | **Working (Verified)** | `si_core/verifier.py` verifies `launch_app` PID/window, `uia_action` before/after state diffs, `fs_write` existence+content, `fs_copy_or_move`, `fs_delete`, `switch_model`, and `browser_automate` state/screenshot. |
| | Resource & Concurrency Governance | **Working (Verified)** | `si_core/resources.py` enforces bounded pools (`CHAT_POOL`, `BACKGROUND_POOL`, `TOOL_POOL`), `Ollama=1` / `Gemini=3` semaphores, and RAM/VRAM pressure detection via `/api/resources`. |
| | Background Jobs (`BG` / Retry) | **Working (Verified)** | Fixed `router.classify_route`, `_launch_background_job` `retry_count` return propagation, and startup `reconcile_interrupted_jobs()`. |
| **Windows Control** | Hardware & OS Controls (`laptop_control`) | **Working (Verified)** | Volume/mute (`pycaw`), brightness (WMI), dark/light theme registry, media keys, lock/sleep/restart/shutdown, `ms-settings:`. |
| | App Discovery & Launch (`launch_app`) | **Partial / Weak** | Resolves executables + Start Menu (`Get-StartApps` cached `5m`), **but** returns `ok: True` `0.2s` after `Popen` without verifying window creation. |
| | Windows UI Automation (`uia_inspect`, `uia_action`) | **Working (Verified)** | `si_core/windows_uia.py` (`comtypes` + `UIAutomationCore.dll`) inspects foreground/window accessibility trees, locates semantic controls (`automation_id`/`name`/`control_type`), redacts password values, invokes UIA patterns before coordinate fallback, and verifies state changes with bounded retries. |
| | Software Install (`install_app_winget`) | **Partial (Gated)** | Runs `winget install --silent` (`180s` timeout) and enforces mandatory confirmation even when `full_approval=True`; preflight publisher verification remains pending. |
| **Files & Dev** | FS Search, Read, PDF Extract/Gen, Write | **Working (Verified)** | `fs_list`, `fs_search`, `fs_read` (`.pdf` up to 25 pages via `pypdf`), `fs_write`, `fs_mkdir`, `fs_copy_or_move`, `fs_delete`, `organize_folder`, `generate_pdf_report`. |
| | Terminal (`run_terminal_command`) | **Working (Verified)** | PowerShell UTF-8 / `cmd.exe` auto-routing for `&&` chains, `.venv` PATH prepended, `60s` default / `300s` max timeout. |
| | Git & Docker Diagnostics | **Partial / Weak** | Read-only `git_tool` (`status`, `log`, `diff`, `branch`) and `docker_tool` (`ps`, `images`, `info`, `logs`, `compose_ps`); mutations require raw CLI. |
| | Codebase Dependency Graph / AST Nav | **Missing** | No repository symbol indexer, AST impact analyzer, or test runner wrapper. |
| **Memory & Brain** | Memory Storage (`memory.py`) | **Working (Verified)** | SQLite `memories` table with Jaccard `0.78` deduplication, importance ranking, and access tracking. |
| | Self-Training Brain (`brain.py`) | **Partial / Weak** | `brain_skills` + `brain_lessons` record tool recipes & time buckets, **but** no automated evaluation suite, benchmark runner, or TTL decay. |
| | Memory Taxonomy & Privacy Rules | **Partial / Weak** | Working/Episodic/Semantic/Procedural layers are split ad-hoc across `messages`, `jobs`, `memories`, and `brain_skills`. |
| **Vision** | Screen Capture + Privacy-Guarded Cloud Vision | **Working (Verified)** | `capture_screen` runs WinRT OCR first, checks `vision.check_screenshot_cloud_permission` against active `privacy_policy`/secret/window rules, and only invokes Gemini Cloud vision when permitted. |
| | Offline WinRT OCR, Grounding & Diff Verification | **Working (Verified)** | `si_core/vision.py` (`Windows.Media.Ocr` + Pillow/NumPy) provides `ocr_screen_read` (bounding-box/center grounding) and `verify_screen_change` (pixel diff & unexpected major UI shift detection) 100% offline. |
| **Voice** | Multilingual Language Detection | **Working (Verified)** | `language.py` detects `english`, `hindi` (Devanagari), and `hinglish` with session continuity. |
| | Offline STT (`stt.py`) | **Working (Verified)** | `pywhispercpp` (`ggml-base.bin` verified present) with `16kHz` WAV resampling & multilingual initial prompt. |
| | Online + Offline Soft TTS (`voice.py`) | **Working (Verified)** | 7 Edge Neural presets (`AvaMultilingualNeural`, `EmmaMultilingualNeural`, etc.) + softened Piper ONNX (`en_US-amy-medium`, `hi_IN-priyamvada-medium`). |
| **Web & Research** | Web Search, Fetch, Weather | **Working (Verified)** | `ddgs` search, `BeautifulSoup` extraction (`_is_public_url` SSRF guard), `wttr.in` weather. |
| | Browser Automation (`browser_automate`) | **Working (Verified)** | Playwright multi-step click/fill/extract/screenshot enforces `_is_public_url` + route interceptor SSRF guard and frames output in `[UNTRUSTED_WEB_CONTENT]`. |
| **Security** | Protected Paths & Read-Only Safe Mode | **Working (Verified)** | `safety.is_protected_path` blocks `\windows\`, `\program files\`, `\system32\`, `\.ssh\`, `.gnupg`, `.aws`, `.git\config`, browser profiles, `.env`, keys, and `si_memory.db`. |
| | Destructive / Sensitive Approval Gates | **Working (Verified)** | `shutdown`/`restart`/`sleep`, `fs_delete`, `_DESTRUCTIVE_CMD_RE`, and sensitive `browser_automate` actions ALWAYS require explicit approval regardless of `full_approval`. |
| | Local API Auth & CORS Restriction | **Working (Verified)** | `server.py` binds `127.0.0.1` by default, restricts CORS to localhost origins, checks `Origin`/`Sec-Fetch-Site`, and requires `X-SI-Token`. |
| **Frontend UX** | Agent Mesh UI + Hub + Intelligence Visibility | **Working (Verified)** | Preserves `AgentMeshCanvas`, Hub drawer, and Settings modal while exposing `privacy_policy`, routing reasons, verification badges, live plan step states (Pause/Resume/Cancel), and `/api/intelligence/telemetry`. `SIOrb.jsx` & `SIAnimatedAIWallpaper.jsx` remain unused orphans on disk. |
| **Testing** | Automated Unit / Integration Tests | **Working (Verified)** | `tests/` suite (`26` tests across 6 test modules covering security, telemetry/privacy, UIA, WinRT OCR/vision, autonomous plan DAGs/recovery, and resource governance) running via `unittest`. |
