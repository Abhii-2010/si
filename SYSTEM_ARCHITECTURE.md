# SI — System Architecture Assessment

**Repository:** `abhii-2010/si` (Branch: `phase-2/autonomous-windows-intelligence`, built atop Phase 1 commit `1a95674`)  
**Runtime Environment Verified:** Windows 11 (`16` CPU cores, `15.82 GB` RAM, `NVIDIA GeForce RTX 2050 4 GB VRAM`, Python `3.12`, Vite `8.3.5` + React `19.3.1`).

---

## 1. High-Level Topology

SI is a local-first web application backed by a Python FastAPI server (`server.py`) hosting both REST/SSE APIs and the compiled React SPA (`frontend/dist`), backed by SQLite (`si_data/si_memory.db`) and two LLM execution backends:

```text
+-------------------------------------------------------------------------+
| React 19 + Vite UI (frontend/src/App.jsx -> frontend/dist)              |
|  - AgentMeshCanvas.jsx (3D Fibonacci node telemetry canvas)             |
|  - CommandCenterDrawer.jsx (Jobs, Tasks, Brain/Memory, Files, System)   |
|  - ProviderSettingsModal.jsx (Routing, Local/Cloud models, Voice/Lang)  |
|  - utils/audioRecorder.js (16kHz WAV recorder for Whisper.cpp)          |
+------------------------------------+------------------------------------+
                                     | HTTP REST + SSE (/api/chat/stream)
                                     v
+-------------------------------------------------------------------------+
| FastAPI Server (`server.py`, `host=127.0.0.1`)                         |
|  - Auth: `X-SI-Token` + Origin / `Sec-Fetch-Site` CORS/CSRF middleware  |
|  - Background Workers: `threading.Thread` + SQLite restart recovery      |
+------------------------------------+------------------------------------+
                                     |
       +-----------------------------+-----------------------------+
       v                             v                             v
+--------------+            +-----------------+           +----------------+
| Connectivity |            | Agent & Planner |           | Voice & Audio  |
| connectivity |----------->| agent.py        |           | stt.py (Whisp) |
| router.py    |            | language.py     |           | voice.py (TTS) |
+--------------+            +--------+--------+           +----------------+
                                     |
         +---------------------------+---------------------------+
         v                           v                           v
+-----------------+         +-----------------+         +-----------------+
| Providers       |         | Safety & State  |         | 47 Declared     |
| providers.py    |         | safety.py       |         | Tools           |
| - Gemini        |         | storage.py (DB) |         | tools.py        |
| - Ollama (/v1)  |         | memory.py       |         | tools_desktop   |
| - OpenAI-compat |         | brain.py        |         | tools_files_dev |
+-----------------+         | cache.py        |         | tools_web       |
                            | proactive.py    |         | laptop_control  |
                            +-----------------+         +-----------------+
```

---

## 2. Traced Request Lifecycle (`POST /api/chat/stream` -> SSE)

Every chat/voice command currently traverses the following verified code path:

1. **HTTP / SSE Entry (`server.py:390-450`)**:
   - Reads `prompt`, `session_id` (default `"default"`), and `preferred_model`.
   - Spawns a daemon thread running `agent.stream_command(...)`, pushing JSON events into `queue.Queue` consumed by an async `StreamingResponse` (`text/event-stream`).
2. **Pre-Flight Context (`si_core/agent.py:812-845`)**:
   - Calls `safety.clear_emergency_stop()`.
   - Runs `connectivity.refresh_network_fast(max_age_sec=3.0)` (TCP port `443` probe with `0.55s` timeout).
   - Resolves `language.resolve_response_language(...)` (`english` / `hindi` / `hinglish`, persisting last detected session language in `_SESSION_LAST_LANG`).
   - Calls `router.build_execution_plan(...)` (`si_core/router.py:98-210`) using regex intent classification (`classify_task_intent`: `vision`, `app_launch`, `coding`, `reasoning`, `local_op`, `simple`).
3. **Cache & Zero-Latency Fast-Path (`si_core/agent.py:439-610`, `845-900`)**:
   - Checks `cache.RESPONSE_CACHE` (in-memory LRU `128` entries, `300s` TTL, skips dynamic keywords and tool-using runs).
   - Runs `_try_fast_path(...)`: deterministic regex matching for `switch_model`, `laptop_control` / `run_laptop_mode`, `get_system_telemetry`, `get_current_datetime`, `calculate_or_solve`, `list_tasks`, single-app `launch_app`, and common `open_web_url` shortcuts.
4. **Offline No-Model Fallback (`si_core/agent.py:613-650`, `900-945`)**:
   - If `targets` is empty, runs `_offline_deterministic_fallback(...)` (`launch_app`, `open_web_url` if online, `get_system_telemetry`, `get_current_datetime`, `calculate_or_solve`).
5. **Prompt Assembly & Tool Filtering (`si_core/agent.py:147-180`, `946-980`)**:
   - Combines `SYSTEM_INSTRUCTION` + dynamic `trust_directive` + `language.build_language_instruction` + `brain.retrieve_brain_context` (skipped when `intent == "simple"`) + `skills_kb.retrieve_skill_context(compact=True)` + `memory.get_prompt_memory_block`.
   - Calls `_select_tools_for_prompt`: strips tools completely on pure conversational `simple` queries; restricts Ollama to max `5` pattern-matched tools (`2` for app launch); sends `_CORE_TOOLS_CLOUD` (`18` tools) + pattern matches to Gemini.
6. **Multi-Round Streaming Tool Loop (`si_core/agent.py:655-815`)**:
   - Iterates `targets` in order (failover loop).
   - Invokes `GeminiProvider.generate_stream` (`11000ms` timeout, max `12` rounds) or `OpenAICompatibleProvider.generate_stream` (`65s` timeout for Ollama with `/no_think` strip for Qwen3, max `6` rounds).
   - Executes returned `resp.tool_calls` concurrently via `ThreadPoolExecutor(max_workers<=4)` through `_execute_single_tool(...)`, which gates via `safety.assess_tool_call(...)`, runs the tool, attaches `brain.find_fix_for_error` hints on error, and logs to `activity_log`.
7. **Persistence & Async Brain Distillation (`si_core/agent.py:1005-1045`)**:
   - Updates `jobs` and `messages` in `si_data/si_memory.db`.
   - Launches background daemon thread calling `brain.learn_from_episode(...)` to update `brain_skills` and `brain_lessons`.

---

## 3. Module Inventory & Dependencies

| Layer | File | Observed Responsibility & Key Symbols |
|---|---|---|
| Entry / Launcher | `server.py` | FastAPI REST + SSE host, `local_security_middleware` (`X-SI-Token` + CORS/CSRF), `/api/plans/{pause,resume,cancel}`, `/api/intelligence/telemetry`, `/api/resources`, `reconcile_interrupted_jobs()`, bounded worker submission |
| CLI & Scripts | `main.py`, `start_si.bat`, `start_si.ps1` | Standalone CLI quick-test; fixed `pushd`/`popd` frontend build flow in `start_si.bat` |
| Orchestrator & Planner | `si_core/agent.py`, `si_core/planner.py`, `si_core/verifier.py` | Fast-path matcher, `AutonomousPlanExecutor` dependency scheduler, pause/resume/cancel & `recover_and_resume_plan`, transient-only retry, `verify_tool_outcome` postcondition checks (incl. `uia_action`), streaming tool loop |
| Resource Governance | `si_core/resources.py` | Bounded pools (`CHAT_POOL=4`, `BACKGROUND_POOL=3`, `TOOL_POOL=4`), provider concurrency semaphores (`Ollama=1`, `Gemini=3`, `Compat=2`), RAM/RTX 2050 4GB VRAM capacity checks |
| Routing & Privacy | `si_core/router.py`, `si_core/privacy.py` | `classify_route`, `classify_task_intent`, `build_execution_plan` (RAM/VRAM-aware local selection), secret/PII classifier blocking cloud routing for `local_only` / strict `sensitive` |
| Providers & Telemetry | `si_core/providers.py`, `si_core/telemetry.py` | `GeminiProvider`, `OpenAICompatibleProvider`, semaphore-governed streaming, real `ttft_ms`/`latency_ms`/usage tokens (`None` when absent), cost estimator |
| Connectivity | `si_core/connectivity.py` | TCP internet check, Ollama `/api/tags` & `/api/ps`, Gemini probe, `nvidia-smi` GPU telemetry |
| Windows Control & Vision | `si_core/windows_uia.py`, `si_core/vision.py` | Native `comtypes` `UIAutomationCore.dll` tree inspection/semantic selectors/state-diff verification (`REDACTED_PASSWORD`), Windows WinRT offline OCR + bounding-box grounding + pixel-diff verification + screenshot cloud privacy guard |
| Safety | `si_core/safety.py` | Mandatory irreversible/destructive/external/`install_app_winget` approval gates, pause/resume/cancel events, extended `is_protected_path`, Emergency STOP |
| Persistence | `si_core/storage.py` | SQLite WAL store (`messages`, `tasks`, `notes`, `routines`, `activity_log`, `memories`, `jobs`, `approvals`, `preferences`, `brain_skills`, `brain_lessons`, `provider_telemetry`, `task_plans`) |
| Adaptive Brain & Cache | `si_core/brain.py`, `si_core/memory.py`, `si_core/cache.py`, `si_core/skills_kb.py`, `si_core/proactive.py` | Episode distillation, curriculum playbooks, Jaccard-deduped memories, LRU/TTL response cache (skipped for sensitive/local_only) |
| Language & Voice | `si_core/language.py`, `si_core/stt.py`, `si_core/voice.py` | Hinglish/Hindi/English detection, Whisper.cpp `base` STT, 7 Edge Neural + softened Piper ONNX presets |
| Tools | `si_core/tools.py`, `tools_desktop.py`, `tools_files_dev.py`, `tools_web.py`, `laptop_control.py` | `51` declared tool functions (`uia_inspect`, `uia_action`, `ocr_screen_read`, `verify_screen_change` added) + Playwright SSRF guard + untrusted web framing |
| Frontend SPA & Auth | `frontend/src/App.jsx`, `utils/apiClient.js`, `AgentMeshCanvas.jsx`, `CommandCenterDrawer.jsx`, `ProviderSettingsModal.jsx` | Telemetry Mesh UI + privacy policy selector, routing reasons, live verification pills, active plan controls (pause/resume/cancel), model telemetry panel, and transparent `X-SI-Token` injection |
| Tests | `tests/` (`6` test modules) | `26` automated `unittest` + `TestClient` tests across security, telemetry/privacy, UIA, WinRT OCR/vision, autonomous planner, and resource governance |

---

## 4. Remaining Architectural Items (Scheduled Next Phases)

1. **Regex Intent Limits (`router.classify_task_intent`)**: Still uses regex heuristics before structured planning; Phase 3+ will add multi-agent supervisor delegation (`supervisor.py`) and 4-layer Knowledge Graph retrieval.
2. **Untrusted Document/PDF Envelope (`fs_read`)**: Web scraping/browser output is wrapped in `[UNTRUSTED_WEB_CONTENT]`, while extracted PDF text in `fs_read` remains raw text until Phase 3/7 hardening.
3. **Package Preflight Verification (`install_app_winget`)**: Explicitly gated behind user approval even when `full_approval=True` until hash/winget publisher preflight verification is implemented.
