# SI — System Architecture Assessment (Phase 0 Audit)

**Repository:** `abhii-2010/si` (Branch: `phase-1/windows-app-control`, latest commit: `1502d9cccbbebe928f3e6867f2770f6d7df04a1a`)  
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
| FastAPI Server (server.py)                                              |
|  - Auth: NONE (CORS allow_origins=["*"])                                |
|  - Background Workers: threading.Thread queues (no task recovery)       |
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
| Entry / Launcher | `server.py` (`794` lines) | FastAPI REST + SSE host, static SPA server, background threads, `.env` loader |
| CLI Entry | `main.py` (`36` lines) | Standalone CLI smoke test calling `agent.process_command` |
| Scripts | `start_si.bat`, `start_si.ps1` | Bootstrap `.venv`, frontend build, and server launch (`start_si.bat` has broken `pushd`/`popd`) |
| Orchestrator | `si_core/agent.py` | Fast-path matcher, multi-round streaming tool loop, tool selection, offline fallback |
| Model Router | `si_core/router.py` | `classify_task_intent`, `build_execution_plan`, `switch_active_model` |
| Providers | `si_core/providers.py` | `GeminiProvider`, `OpenAICompatibleProvider` (`<think>` filter, SSE tool accumulation) |
| Connectivity | `si_core/connectivity.py` | TCP internet check, Ollama `/api/tags` & `/api/ps`, Gemini probe, `nvidia-smi` GPU telemetry |
| Safety | `si_core/safety.py` | `assess_tool_call`, `is_protected_path`, `trigger_emergency_stop`, job cancel events |
| Persistence | `si_core/storage.py` | SQLite WAL-less threadsafe store (`messages`, `tasks`, `notes`, `routines`, `activity_log`, `memories`, `jobs`, `approvals`, `preferences`, `brain_skills`, `brain_lessons`) |
| Adaptive Brain | `si_core/brain.py` | Time-bucket episode distillation (`learn_from_episode`), error lessons, curriculum seeding |
| Memory & Cache | `si_core/memory.py`, `si_core/cache.py`, `si_core/skills_kb.py`, `si_core/proactive.py` | Jaccard-deduped memories, LRU/TTL response cache, regex playbooks, proactive insight rules |
| Language & Voice | `si_core/language.py`, `si_core/stt.py`, `si_core/voice.py` | Hinglish/Hindi/English detection, Whisper.cpp `base` STT, Edge Neural + Piper ONNX TTS |
| Tools | `si_core/tools.py`, `tools_desktop.py`, `tools_files_dev.py`, `tools_web.py`, `laptop_control.py` | `47` declared tool functions across Windows automation, FS/PDF/CLI/Git/Docker, Web/Playwright, hardware |
| Frontend SPA | `frontend/src/App.jsx`, `AgentMeshCanvas.jsx`, `CommandCenterDrawer.jsx`, `ProviderSettingsModal.jsx`, `MarkdownView.jsx` | Telemetry Mesh UI, Hub drawer, Settings modal, WAV audio capture (`audioRecorder.js`) |
| Orphaned Frontend | `frontend/src/components/SIOrb.jsx`, `SIAnimatedAIWallpaper.jsx` | Exist on disk; **not imported or rendered** by `App.jsx` |

---

## 4. Architectural Weaknesses Identified

1. **Broken Background Job API (`server.py:460`)**: `_launch_background_job` calls `router.classify_route(...)`, which does not exist in `si_core/router.py`, causing `/api/jobs` and `/api/jobs/{id}/retry` to fail at runtime with `AttributeError`.
2. **Monolithic Prompt + Regex Router (`agent.py`, `router.py`)**: Planning relies on single-shot LLM tool loops and brittle keyword regex (`"Define API"` triggers `"coding"`), without structured multi-step plan DAGs, pre/post-condition assertions, or confidence scoring before execution.
3. **No Server-Restart Job Recovery**: Jobs left in `status='running'` or `'queued'` across restarts remain orphaned in SQLite indefinitely (visible in live DB: job `ac748d1222` stuck `'running'`).
4. **Thread-per-Request Concurrency Without Resource Pools**: Unbounded `threading.Thread` spawning for commands, jobs, brain writes, and TTS/STT; heavy concurrent Whisper + Ollama loads can exhaust 4 GB VRAM / 16 GB RAM.
5. **No Automated Test Suite**: `0` test files exist in the repository (`PYTEST_PATH: None`). Verification has relied on ad-hoc scripts.
