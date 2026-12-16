# Project SI — Shared Team Roadmap & Task Board

Shared coordination board for the two-AI engineering team.  
**Rule:** Independent feature implementations must work on separate Git branches (`feat/...`, `fix/...`, `sec/...`), include acceptance tests, and never overwrite uncommitted work.

---

## Live Task Status Board

### Completed (Verified)
- [x] **Phase 0 Baseline & Docs:** Architecture/capability/security/roadmap + ADR-001 (`26c406b`).
- [x] **Phase 1 Step 1–3 (`4f1fd81`, `cf3d4b3`):** Bg jobs + startup recovery, `start_si.bat`, SQLite WAL, CORS/CSRF + `X-SI-Token` auth, irreversible safety gates, Playwright SSRF guard, shared provider telemetry, privacy-aware routing (`13` unit tests added).
- [x] **Phase 1 Step 4–6 (`76b64ec`, `1a95674`):** Typed `Plan`/`PlanStep` checkpoints, `verifier.py` post-action verification, failover/cancellation/verification regression suite, and Phase 1 docs (`13/13` passing).
- [x] **Phase 2 Steps 1–5 (`b057dcd`, `727ac12`, `78852ca`, `564293b`, `62e6a8a`):** Frontend intelligence visibility UI, native `comtypes` Windows UIA (`uia_inspect`/`uia_action`), offline WinRT OCR + grounding + diff verification + screenshot privacy guard, autonomous DAG plan executor + pause/resume/cancel + recovery, and bounded worker pools / Ollama-Gemini semaphores (`26/26` tests passing).

### Pending (Prioritized Next Phases)
1. **[Phase 3 — Multi-Agent Supervisor, Layered Memory & Install Preflight]** (`phase-3/...`): Scoped role policies (`supervisor.py`), unified 4-layer memory + lightweight Knowledge Graph, `fs_read` untrusted PDF framing, and `install_app_winget` package verification preflight.
2. **[Phase 4 — Evaluation Lab & Skill Compiler]** (`phase-4/...`): Automated regression benchmarks (`evals/`), model latency/quality comparison, and gated `SkillCompiler` (`draft` → `validated` → `approved`).

### Blocked / Needs Coordination
- *None blocked at baseline.* Note: Clean checkpoint commit or branch isolation is required before merging edits alongside the existing uncommitted working tree (`App.jsx`, `agent.py`, `brain.py`, `connectivity.py`, `skills_kb.py`, `voice.py`, `start_si.bat`).
