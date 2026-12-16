# Project SI — Shared Team Roadmap & Task Board

Shared coordination board for the two-AI engineering team.  
**Rule:** Independent feature implementations must work on separate Git branches (`feat/...`, `fix/...`, `sec/...`), include acceptance tests, and never overwrite uncommitted work.

---

## Live Task Status Board

### Completed (Verified)
- [x] **Phase 0 Baseline & Docs:** Architecture/capability/security/roadmap + ADR-001 (`26c406b`).
- [x] **Phase 1 Step 1–3 (`4f1fd81`, `cf3d4b3`):** Bg jobs + startup recovery, `start_si.bat`, SQLite WAL, CORS/CSRF + `X-SI-Token` auth, irreversible safety gates, Playwright SSRF guard, shared provider telemetry, privacy-aware routing (`13` unit tests added).
- [x] **Phase 1 Step 4–6 (`76b64ec`):** Typed `Plan`/`PlanStep` checkpoints, `verifier.py` post-action verification, failover/cancellation/verification regression suite (`13/13` passing).

### Pending (Prioritized Next Phases)
1. **[Phase 2 — Verified Windows UIA Control & Offline Vision]** (`feat/windows-uia-vision`): Add Windows UIA selector actions alongside coordinates and offline WinRT OCR fallback (`Windows.Media.Ocr`).
2. **[Phase 3 — Multi-Agent Supervisor & Layered Knowledge Graph]** (`feat/supervisor-kg`): Scoped role policies (`supervisor.py`), bounded `environment.py`, and SQLite `kg_entities`/`kg_edges` + `SkillCompiler` (`draft` → `validated` → `approved`).
3. **[Phase 4 — Evaluation Lab, Resource Semaphore & Hub Observability]** (`feat/eval-observability`): `evals/` benchmark comparison, RAM/VRAM semaphore, and UI observability views.

### Blocked / Needs Coordination
- *None blocked at baseline.* Note: Clean checkpoint commit or branch isolation is required before merging edits alongside the existing uncommitted working tree (`App.jsx`, `agent.py`, `brain.py`, `connectivity.py`, `skills_kb.py`, `voice.py`, `start_si.bat`).
