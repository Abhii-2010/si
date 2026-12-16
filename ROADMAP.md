# Project SI — Shared Team Roadmap & Task Board

Shared coordination board for the two-AI engineering team.  
**Rule:** Independent feature implementations must work on separate Git branches (`feat/...`, `fix/...`, `sec/...`), include acceptance tests, and never overwrite uncommitted work.

---

## Live Task Status Board

### Completed (Verified at Baseline)
- [x] Inspect repository commit `1502d9c` and uncommitted working tree diffs (`phase-1/windows-app-control`).
- [x] Verify Python compilation (`compileall` exit `0`), live FastAPI server (`http://127.0.0.1:8000/api/status` → `200`), and Vite build (`499ms`).
- [x] Verify `47` declared tools (`si_core/tools.py`), Whisper.cpp `base` + Piper EN/HI models, and Ollama local models (`si-operator:latest`, `qwen3:4b`, `qwen3.5:4b`).
- [x] Author shared baseline docs: `SYSTEM_ARCHITECTURE.md`, `CAPABILITY_MATRIX.md`, `SECURITY_AUDIT.md`, `IMPROVEMENT_ROADMAP.md`, `CHANGELOG.md`, `ROADMAP.md`.

### Pending (Prioritized Queue)
1. **[P0 — Bugfix & Test Baseline] (`fix/bg-jobs-and-tests`)** — **RECOMMENDED NEXT**
   - Fix `server.py:460` (`router.classify_route` → missing symbol breaking `POST /api/jobs` & `/api/jobs/{id}/retry`), reconcile orphaned `running` jobs in SQLite on server startup, repair `start_si.bat` `pushd frontend`, and establish `tests/` unit/API test suite (`unittest` + FastAPI `TestClient`).
2. **[P0 — Security Guardrails] (`sec/api-auth-safety-ssrf`)**
   - Harden CORS + localhost origin/token auth (`SEC-01`), separate irreversible safety gates (`shutdown`, `format`/`diskpart`, permanent `fs_delete`, external purchases/emails) from routine `Full` autonomy (`SEC-02`), add `_is_public_url` SSRF guard to `browser_automate` (`SEC-03`), expand `is_protected_path` (`SEC-06`), and frame untrusted web/PDF outputs (`SEC-04`).
3. **[P1 — Core Intelligence & Structured Planner] (`feat/structured-planner-router`)**
   - Explicit `Plan` -> `Step` decomposition & post-step verification loop (`planner.py`), replace brittle keyword regex (`"Define API"` → `"coding"`) with multi-signal intent + confidence scoring, PII/local-only privacy routing (`SEC-05`), and token/latency telemetry tracking.
4. **[P1 — Verified Windows Control & Offline Vision] (`feat/windows-uia-vision`)**
   - Post-launch window verification in `launch_app`, Windows UI Automation selector support alongside coordinate fallback, and built-in WinRT OCR (`Windows.Media.Ocr`) fallback for offline `capture_screen`.
5. **[P2 — Layered Memory + Developer Intelligence + Evaluation Harness]**
   - 4-layer memory taxonomy (`working`, `episodic`, `semantic`, `procedural`) with decay/TTL, codebase dependency graph & test runner tools (`tools_dev_intel.py`), and `evals/` benchmark & regression suite.
6. **[P3 — Frontend Integration & Resource Governance]**
   - Surface structured plan steps, verification status, token/latency metrics, and layered memory inspector in UI; add VRAM/RAM concurrency guards.

### Blocked / Needs Coordination
- *None blocked at baseline.* Note: Clean checkpoint commit or branch isolation is required before merging edits alongside the existing uncommitted working tree (`App.jsx`, `agent.py`, `brain.py`, `connectivity.py`, `skills_kb.py`, `voice.py`, `start_si.bat`).
