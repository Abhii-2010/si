# SI — Prioritized Improvement Roadmap (Phases 0–12)

This roadmap governs incremental engineering execution while keeping existing working features, UI (`http://localhost:8000`), and APIs backward-compatible. Each phase ends with tests, verification, documentation, and a clean Git checkpoint.

---

## Phase 0 — Repository Audit & Baseline *(Current Phase)*
- **Delivered:** Full codebase inspection, runtime/hardware baseline, `SYSTEM_ARCHITECTURE.md`, `CAPABILITY_MATRIX.md`, `SECURITY_AUDIT.md`, `IMPROVEMENT_ROADMAP.md`.
- **Immediate P0 Hotfixes Entering Phase 1:**
  - Fix broken `router.classify_route` crash in `server.py:460` (`POST /api/jobs`, `POST /api/jobs/{id}/retry`).
  - Fix `start_si.bat` `pushd`/`popd` frontend build flow.
  - Initialize `tests/` test harness (`unittest`/`pytest`) so every phase adds automated regression checks.

## Phase 1 — Core Intelligence, Structured Planning & Model Router
- **Objectives:** Modular intent & ambiguity classification, task decomposition (`Plan` -> steps), confidence estimation, privacy-aware cloud vs. local routing, token/latency tracking per model, OpenAI-compatible & Gemini/Ollama adapters.
- **Files:** `si_core/router.py`, `si_core/providers.py`, `si_core/planner.py` (new), `si_core/agent.py`.

## Phase 2 — Real Windows Computer Control & Verification
- **Objectives:** Verify `launch_app` window spawn (`pygetwindow`/PID poll), add Windows UI Automation (`uiautomation`/`pywinauto` optional clean adapter or PowerShell UIA helper) for selector-based UI actions alongside coordinate fallback, reliable `winget` pre-flight/verification, and file verification checks.
- **Files:** `si_core/tools_desktop.py`, `si_core/laptop_control.py`, `si_core/tools_files_dev.py`.

## Phase 3 — Autonomous Agent Execution Engine & Recovery
- **Objectives:** Persistent Plan/State Manager, startup recovery of interrupted jobs, checkpointed sequential + safe-parallel step runner, verification assertions after mutations, bounded retry/recovery engine, cancellation propagation.
- **Files:** `si_core/agent.py`, `si_core/storage.py`, `server.py`.

## Phase 4 — Layered Memory Architecture (Working, Episodic, Semantic, Procedural)
- **Objectives:** Explicit 4-layer memory API (`working`, `episodic`, `semantic`, `procedural`), relevance + recency + confidence decay, TTL expiration for transient working/episodic entries, privacy tags (`local_only`), user inspection/deletion parity.
- **Files:** `si_core/memory.py`, `si_core/brain.py`, `si_core/storage.py`.

## Phase 5 — Vision & Offline/Online Screen Understanding
- **Objectives:** Ground desktop actions in active window + screen captures, Windows built-in WinRT OCR (`Windows.Media.Ocr` via PowerShell/WinRT — zero extra heavy installs!) for 100% offline screen text reading + Gemini multimodal vision when online, post-action visual verification.
- **Files:** `si_core/vision.py` (new), `si_core/tools_desktop.py`.

## Phase 6 — Voice Intelligence Hardening
- **Objectives:** Improve Web Audio VAD & barge-in interruption, clean microphone permission & error feedback, Whisper.cpp model lifecycle & streaming TTS chunking, unified audio controls.
- **Files:** `si_core/voice.py`, `si_core/stt.py`, `frontend/src/utils/audioRecorder.js`, `frontend/src/App.jsx`.

## Phase 7 — Secure Web Intelligence & Prompt-Injection Defense
- **Objectives:** Apply `_is_public_url` SSRF guard to `browser_automate` (including `goto` steps), frame extracted web/PDF content inside untrusted-data envelopes, structured source citations & claim-vs-assumption distinction, browser session cleanup.
- **Files:** `si_core/tools_web.py`, `si_core/agent.py`.

## Phase 8 — Developer Intelligence
- **Objectives:** Repository mapper & Python/JS import dependency graph builder, symbol/code search (`rg`/Python AST), log inspector, structured patch generation + test runner integration, safe Git workflow helpers.
- **Files:** `si_core/tools_dev_intel.py` (new), `si_core/tools_files_dev.py`, `si_core/tools.py`.

## Phase 9 — Controlled Self-Evaluation & Continuous Improvement Loop
- **Objectives:** Capability benchmark suite (`evals/`), tool reliability tracker, model A/B latency & success metrics, failure analyzer, proposal-and-approval workflow (`Observe -> Evaluate -> Propose -> Test -> Approve -> Apply`) without modifying core code unapproved or claiming unperformed fine-tuning.
- **Files:** `si_core/evaluator.py` (new), `si_core/brain.py`, `server.py`.

## Phase 10 — Frontend UX Refinements (Preserving Existing Visual Design)
- **Objectives:** Surface structured Plan steps & verification state in Execution Card, model latency/token stats, 4-layer memory inspector, evaluation/benchmark views, accessibility & responsive polish while preserving `AgentMeshCanvas.jsx`, `CommandCenterDrawer.jsx`, `ProviderSettingsModal.jsx`, and existing CSS themes.
- **Files:** `frontend/src/App.jsx`, `frontend/src/components/CommandCenterDrawer.jsx`, `frontend/src/components/ProviderSettingsModal.jsx`.

## Phase 11 — Security Hardening, Performance & Resource Governance
- **Objectives:** Local origin/CSRF & token auth hardening in `server.py`, split irreversible safety gates (`shutdown`, `format`, external send/purchase, security-policy edits) from seamless routine autonomy, extended `is_protected_path` (`.git/config`, browser creds, DB file, keys), concurrency semaphores for 16 GB RAM / 4 GB VRAM stability.
- **Files:** `server.py`, `si_core/safety.py`, `si_core/providers.py`, `si_core/cache.py`.

## Phase 12 — End-to-End Integration Testing & Production Readiness
- **Objectives:** Full automated test suite (`unittest`/Playwright E2E), regression checks across offline/online/degraded scenarios, startup script polish, final release checklist, and clean Git tags.
