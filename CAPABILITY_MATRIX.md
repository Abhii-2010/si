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
| | Cost / Token Usage Telemetry | **Missing** | Neither `GeminiProvider` nor `OpenAICompatibleProvider` captures token counts or latency histograms per model. |
| | Privacy-Aware Local-Only Filter | **Missing** | `automatic` mode sends prompts (plus injected user memories) to Gemini Cloud whenever online, without PII/privacy sensitivity detection. |
| **Agent Engine** | Streaming Multi-Round Tool Loop | **Working (Verified)** | `agent._run_provider_loop` streams chunks (`max_rounds=12` Gemini, `6` Ollama) with `ThreadPoolExecutor` tool execution. |
| | Deterministic Fast-Path (`<150ms`) | **Working (Verified)** | `_try_fast_path` handles volume/brightness/modes, telemetry, time, math, pending tasks, `switch_model`, single apps, URLs. |
| | Structured Planner & Checkpoints | **Missing** | No explicit Plan object, step dependency graph, pre/post-assertions, or crash recovery for interrupted jobs. |
| | Background Jobs (`BG` / Retry) | **Broken** | `server.py:460` calls nonexistent `router.classify_route(...)`, breaking `POST /api/jobs` and `POST /api/jobs/{id}/retry`. |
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
| | Browser Automation (`browser_automate`) | **Partial / Weak** | Playwright multi-step click/fill/extract/screenshot works, **missing SSRF public-URL check** and untrusted-content isolation. |
| **Security** | Protected Paths & Read-Only Safe Mode | **Working (Verified)** | Blocks writes/deletes to `\windows\`, `\program files\`, `\system32\`, `\.ssh\`, `.env`, `id_rsa`, `id_ed25519`. |
| | Destructive / Sensitive Approval Gates | **Weak / Bypassed** | Default `full_approval=True` bypasses **all** `require_approval` checks (including `shutdown_laptop`, `fs_delete`, `rm -rf`, browser purchases). |
| | Local API Auth & CORS Restriction | **Missing** | Wide-open `allow_origins=["*"]` + unauthenticated `/api/*` endpoints allow cross-origin local exploitation. |
| **Frontend UX** | Agent Mesh UI + Hub + Settings | **Working (Verified)** | Builds cleanly (`499ms`), serves at `:8000`; `SIOrb.jsx` & `SIAnimatedAIWallpaper.jsx` are unused orphans on disk. |
| **Testing** | Automated Unit / Integration Tests | **Missing** | `0` test files in repo (`pytest` not installed). |
