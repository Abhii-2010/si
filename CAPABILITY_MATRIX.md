# SI — Verified Capability Matrix (Phase 0 Baseline)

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
| | Structured Planner & Checkpoints | **Working (Verified)** | `si_core/planner.py` tracks typed `Plan` / `PlanStep` state, dependencies, preconditions/postconditions, cancellation, and SQLite `task_plans` checkpoints (`GET /api/plans`). |
| | Post-Action Tool Verification | **Working (Verified)** | `si_core/verifier.py` verifies `launch_app` PID/window, `fs_write` existence+content, `fs_copy_or_move`, `fs_delete`, `switch_model`, and `browser_automate` state/screenshot. |
| | Background Jobs (`BG` / Retry) | **Working (Verified)** | Fixed `router.classify_route`, `_launch_background_job` `retry_count` return propagation, and startup `reconcile_interrupted_jobs()`. |
| **Windows Control** | Hardware & OS Controls (`laptop_control`) | **Working (Verified)** | Volume/mute (`pycaw`), brightness (WMI), dark/light theme registry, media keys, lock/sleep/restart/shutdown, `ms-settings:`. |
| | App Discovery & Launch (`launch_app`) | **Partial / Weak** | Resolves executables + Start Menu (`Get-StartApps` cached `5m`), **but** returns `ok: True` `0.2s` after `Popen` without verifying window creation. |
| | Mouse, Keyboard, Scroll, Window Mgmt | **Partial / Weak** | `pyautogui` + `pygetwindow` + `pyperclip` work for coordinate/hotkey control, **no UI Automation (UIA)** accessibility tree selectors. |
| | Software Install (`install_app_winget`) | **Partial / Weak** | Runs `winget install --silent` (`180s` timeout), no pre-flight package verification or automatic lock recovery tool. |
| **Files & Dev** | FS Search, Read, PDF Extract/Gen, Write | **Working (Verified)** | `fs_list`, `fs_search`, `fs_read` (`.pdf` up to 25 pages via `pypdf`), `fs_write`, `fs_mkdir`, `fs_copy_or_move`, `fs_delete`, `organize_folder`, `generate_pdf_report`. |
| | Terminal (`run_terminal_command`) | **Working (Verified)** | PowerShell UTF-8 / `cmd.exe` auto-routing for `&&` chains, `.venv` PATH prepended, `60s` default / `300s` max timeout. |
| | Git & Docker Diagnostics | **Partial / Weak** | Read-only `git_tool` (`status`, `log`, `diff`, `branch`) and `docker_tool` (`ps`, `images`, `info`, `logs`, `compose_ps`); mutations require raw CLI. |
| | Codebase Dependency Graph / AST Nav | **Missing** | No repository symbol indexer, AST impact analyzer, or test runner wrapper. |
| **Memory & Brain** | Memory Storage (`memory.py`) | **Working (Verified)** | SQLite `memories` table with Jaccard `0.78` deduplication, importance ranking, and access tracking. |
| | Self-Training Brain (`brain.py`) | **Partial / Weak** | `brain_skills` + `brain_lessons` record tool recipes & time buckets, **but** no automated evaluation suite, benchmark runner, or TTL decay. |
| | Memory Taxonomy & Privacy Rules | **Partial / Weak** | Working/Episodic/Semantic/Procedural layers are split ad-hoc across `messages`, `jobs`, `memories`, and `brain_skills`. |
| **Vision** | Screen Capture + Cloud Vision | **Working (Verified)** | `capture_screen` (`mss` PNG + `gw.getActiveWindow()` + Gemini `generate_content` analysis). |
| | Offline OCR / Element Grounding | **Missing** | `tesseract` not installed; offline `capture_screen` returns image only with empty `vision_analysis`. |
| **Voice** | Multilingual Language Detection | **Working (Verified)** | `language.py` detects `english`, `hindi` (Devanagari), and `hinglish` with session continuity. |
| | Offline STT (`stt.py`) | **Working (Verified)** | `pywhispercpp` (`ggml-base.bin` verified present) with `16kHz` WAV resampling & multilingual initial prompt. |
| | Online + Offline Soft TTS (`voice.py`) | **Working (Verified)** | 7 Edge Neural presets (`AvaMultilingualNeural`, `EmmaMultilingualNeural`, etc.) + softened Piper ONNX (`en_US-amy-medium`, `hi_IN-priyamvada-medium`). |
| **Web & Research** | Web Search, Fetch, Weather | **Working (Verified)** | `ddgs` search, `BeautifulSoup` extraction (`_is_public_url` SSRF guard), `wttr.in` weather. |
| | Browser Automation (`browser_automate`) | **Working (Verified)** | Playwright multi-step click/fill/extract/screenshot enforces `_is_public_url` + route interceptor SSRF guard and frames output in `[UNTRUSTED_WEB_CONTENT]`. |
| **Security** | Protected Paths & Read-Only Safe Mode | **Working (Verified)** | `safety.is_protected_path` blocks `\windows\`, `\program files\`, `\system32\`, `\.ssh\`, `.gnupg`, `.aws`, `.git\config`, browser profiles, `.env`, keys, and `si_memory.db`. |
| | Destructive / Sensitive Approval Gates | **Working (Verified)** | `shutdown`/`restart`/`sleep`, `fs_delete`, `_DESTRUCTIVE_CMD_RE`, and sensitive `browser_automate` actions ALWAYS require explicit approval regardless of `full_approval`. |
| | Local API Auth & CORS Restriction | **Working (Verified)** | `server.py` binds `127.0.0.1` by default, restricts CORS to localhost origins, checks `Origin`/`Sec-Fetch-Site`, and requires `X-SI-Token`. |
| **Frontend UX** | Agent Mesh UI + Hub + Settings | **Working (Verified)** | Builds cleanly (`vite build`), injects `<meta name="si-api-token">`, and attaches `X-SI-Token` via `utils/apiClient.js`; `SIOrb.jsx` & `SIAnimatedAIWallpaper.jsx` remain unused orphans on disk. |
| **Testing** | Automated Unit / Integration Tests | **Working (Verified)** | `tests/` suite (`13` tests across `test_security_and_hotfixes.py`, `test_telemetry_and_privacy.py`, `test_planner_failover_and_verifier.py`) running via `unittest`. |
