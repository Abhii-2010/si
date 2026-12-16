# SI — Prioritized Improvement Roadmap (Phases 0–12)

This roadmap governs incremental engineering execution while keeping existing working features, UI (`http://localhost:8000`), and APIs backward-compatible. Each phase ends with tests, verification, documentation, and a clean Git checkpoint.

---

## Phase 0 — Repository Audit & Baseline *(Completed)*
- **Completed:** Full codebase inspection, runtime/hardware baseline, `SYSTEM_ARCHITECTURE.md`, `CAPABILITY_MATRIX.md`, `SECURITY_AUDIT.md`, `IMPROVEMENT_ROADMAP.md`, and `COGNITIVE_ARCHITECTURE_ADR.md`.

## Phase 1 — Security-First Core Intelligence, Telemetry, Planner & Verification *(Completed)*
- **Completed (`phase-1/security-and-intelligence`):** Fixed `router.classify_route` / `retry_count`, repaired `start_si.bat`, SQLite WAL + startup crash reconciliation, localhost API auth (`X-SI-Token`) + strict CORS/CSRF, mandatory irreversible approval gates, Playwright SSRF guard + untrusted web framing, `telemetry.py`, `privacy.py` data-classification routing, `planner.py` typed `Plan`/`PlanStep` checkpoints, `verifier.py` post-action verification, and `13` automated tests in `tests/`.

## Phase 2 — Real Windows Computer Control, Offline Vision, Autonomous Planner & Governance *(Completed)*
- **Completed (`phase-2/autonomous-windows-intelligence`):**
  - Added frontend visibility in `ProviderSettingsModal.jsx`, `CommandCenterDrawer.jsx`, and `App.jsx` (`privacy_policy` selector, routing explanations, tool verification evidence, active `Plan`/`PlanStep` cards with Pause/Resume/Cancel, and model telemetry dashboard).
  - Implemented `si_core/windows_uia.py` (`comtypes` + `UIAutomationCore.dll`) for accessibility-tree inspection, semantic selector lookup, pattern-first interaction, password redaction, and before/after state verification (`uia_inspect`, `uia_action`).
  - Implemented `si_core/vision.py` (`Windows.Media.Ocr` + Pillow/NumPy) for offline text extraction, coordinate grounding, pixel-diff / unexpected-change checks (`ocr_screen_read`, `verify_screen_change`), and `capture_screen` cloud privacy gating.
  - Upgraded `si_core/planner.py` (`AutonomousPlanExecutor`, `recover_and_resume_plan`), `si_core/safety.py` (pause/resume/cancel events + mandatory `install_app_winget` confirmation), and `server.py` `/api/plans/{id}/{pause,resume,cancel}`.
  - Implemented `si_core/resources.py` bounded worker pools, provider semaphores (`Ollama=1`, `Gemini=3`, `Compat=2`), and RAM/4GB-VRAM capacity scheduling (`/api/resources`).

## Phase 3 — Multi-Agent Supervisor, Layered Memory & Package Preflight *(Next)*
- **Objectives:** Scoped supervisor delegation, unified 4-layer memory API (`working`, `episodic`, `semantic`, `procedural`), lightweight knowledge graph (`kg_entities`/`kg_edges`), untrusted PDF framing in `fs_read`, and `install_app_winget` package verification preflight.
- **Files:** `si_core/supervisor.py` (new), `si_core/memory.py`, `si_core/tools_files_dev.py`, `si_core/tools_desktop.py`.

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
