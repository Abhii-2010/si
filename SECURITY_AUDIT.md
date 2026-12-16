# SI — Security & Reliability Audit (Phase 0 Baseline)

**Audit Scope:** All backend Python modules (`server.py`, `si_core/*.py`), startup scripts, `.env`/`.gitignore` hygiene, and frontend API usage inspected at commit `1502d9c`.

---

## Phase 1 Security Remediation Status

All critical/high Phase 0 findings have been resolved and covered by automated `unittest` + `TestClient` checks on branch `phase-1/security-and-intelligence`:

- **SEC-01 [RESOLVED]:** Replaced wildcard CORS with explicit localhost origins (`http://localhost:8000`, `http://127.0.0.1:8000`, `http://localhost:5173`, `http://127.0.0.1:5173`), bound `server.py` to `127.0.0.1` by default, enforced `Origin`/`Sec-Fetch-Site` CSRF validation (`403`), and required `X-SI-Token` via `local_security_middleware` (`401` when missing/invalid).
- **SEC-02 [RESOLVED]:** Moved mandatory gates ahead of `full_approval` in `si_core/safety.py` and changed default `full_approval` to `"false"` in `si_core/storage.py`. Power actions, `fs_delete`, destructive CLI commands, and external purchase/publish browser workflows can no longer auto-approve.
- **SEC-03 [RESOLVED]:** Enforced `_is_public_url` (all `socket.getaddrinfo` results) on `browser_automate` starting URLs, `goto` steps, post-navigation URLs, and every Playwright network request via `page.route("**/*", _ssrf_route_guard)`.
- **SEC-04 [MITIGATED]:** Framed `fetch_webpage` and `browser_automate` outputs inside `[UNTRUSTED_WEB_CONTENT]` data boundaries. *(PDF extraction framing and tool-output taint tracking remain recommended for Phase 2+.)*
- **SEC-05 [RESOLVED]:** Added `si_core/privacy.py` classifying `public`/`normal`/`sensitive`/`local_only`, blocking cloud routing for secrets/PII, and skipping response cache for `sensitive`/`local_only`.
- **SEC-06 & REL-01 [RESOLVED]:** Fixed `server.py` `router.classify_route` crash, fixed `start_si.bat` `pushd frontend`, expanded `is_protected_path` (`.git/config`, `.gnupg`, `.aws`, browser profiles, `.pem`/`.key`/`.pfx`/`.p12`, `si_memory.db`), enabled SQLite `WAL` mode, and added `reconcile_interrupted_jobs()` at startup.

### Phase 2 Security & Reliability Additions (`phase-2/autonomous-windows-intelligence`)
- **UIA Password Protection (`si_core/windows_uia.py`):** Elements with `CurrentIsPassword=True` are redacted (`[REDACTED_PASSWORD]`) during tree inspection, and automated `uia_action` text/value injection into password controls is refused (`blocked_password_field`).
- **Screenshot Cloud Privacy Guard (`si_core/vision.py`, `si_core/tools_desktop.py`):** `capture_screen` runs offline WinRT OCR first and checks window titles (`.env`, password managers, banking, incognito) + `privacy.classify_prompt_privacy` before sending any screenshot bytes to Gemini Vision. `local_only` and strict `sensitive` captures never leave the PC.
- **Software Install Gate Hardening (`si_core/safety.py`):** Moved `install_app_winget` above `if full_trust:` so software installations always require explicit user confirmation even when `full_approval=True` (until publisher/checksum preflight verification is implemented), and fixed `is_full_approval_enabled()` fallback default to `"false"`.
- **Resource & Concurrency Bounds (`si_core/resources.py`):** Replaced unbounded worker thread creation in `server.py` and `agent.py` with fixed-size `ThreadPoolExecutor` pools (`CHAT_POOL`, `BACKGROUND_POOL`, `TOOL_POOL`) and `BoundedSemaphore` limits (`Ollama=1`, `Gemini=3`, `Compat=2`) with RAM/RTX 2050 4GB VRAM capacity monitoring.

### Remaining Security & Resource Items
- Frame extracted PDF contents in `fs_read` cleanly alongside web untrusted envelopes.
- Implement `install_app_winget` package metadata/hash preflight before considering autonomous installs.

---

## Findings & Severity Register

### SEC-01 [CRITICAL] — Unauthenticated Control API + Wildcard CORS
- **Location:** `server.py:73-79` and all `/api/*` mutation routes (`/api/chat`, `/api/chat/stream`, `/api/jobs`, `/api/control/arm`, `/api/config`, `/api/model/switch`, `/api/laptop/command`, `/api/approvals/*`).
- **Detail:** FastAPI configures `CORSMiddleware(allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])` with no authentication token, session secret, or `Origin`/`Host` validation.
- **Impact:** Any untrusted website visited in a browser while `server.py` is running on `localhost:8000` can issue `fetch("http://127.0.0.1:8000/api/chat", ...)` to execute arbitrary terminal commands, modify settings, or exfiltrate workspace files.
- **Remediation:** Restrict CORS to explicit localhost origins (`http://localhost:8000`, `http://127.0.0.1:8000`, `http://localhost:5173`), enforce a per-install local session/bearer token for sensitive routes (served safely to same-origin UI or validated via custom header + `Origin`/`Sec-Fetch-Site` check).

### SEC-02 [HIGH] — Default `full_approval=True` Bypasses All Critical & External Action Gates
- **Location:** `si_core/safety.py:181-183`, `si_core/storage.py:185`.
- **Detail:** `if full_trust: return ("allow", "")` short-circuits `assess_tool_call` before checking:
  - Power actions (`shutdown_laptop`, `restart_laptop`, `sleep_laptop`),
  - Catastrophic CLI commands (`format`, `diskpart`, `reg delete`, `net user`, recursive deletes),
  - Permanent `fs_delete`,
  - External irreversible web actions (`purchase`, `checkout`, `send email`, `publish`, `delete account`).
- **Impact:** An indirect prompt injection (e.g., from a fetched webpage) or LLM misinterpretation can immediately shut down the laptop, wipe non-system user folders, or submit web forms without confirmation.
- **Remediation:** Preserve seamless execution for routine developer/desktop tasks (opening apps, workspace edits, installs, non-destructive commands), while **always** requiring explicit approval for irreversible destructive commands (`format`/`diskpart`/`shutdown`), permanent deletions outside scratch/temp, external messages/purchases/publishing, and security-setting mutations—even when autonomous mode is on.

### SEC-03 [HIGH] — Playwright `browser_automate` Lacks SSRF URL Guard (`_is_public_url`)
- **Location:** `si_core/tools_web.py:116-192`.
- **Detail:** Unlike `fetch_webpage`, `browser_automate` accepts arbitrary `url` and `goto` step targets without calling `_is_public_url(...)`.
- **Impact:** Allows automated Chromium to access `http://127.0.0.1:*`, private LAN endpoints (`192.168.x.x`), cloud metadata IPs, or non-HTTP schemes if passed in `goto`.
- **Remediation:** Validate `clean_url` and every `goto` step URL with `_is_public_url` unless explicitly targeting an approved localhost dev server preview, and cap navigation/extraction boundaries.

### SEC-04 [MEDIUM] — Untrusted Web/PDF Content Not Isolated Against Prompt Injection
- **Location:** `si_core/tools_web.py`, `si_core/tools_files_dev.py` (`fs_read`), `si_core/agent.py`.
- **Detail:** Webpage text (`fetch_webpage`, `browser_automate`) and PDF contents (`fs_read`) are returned as raw strings in tool responses without untrusted-data framing or instruction-override reminders.
- **Impact:** Malicious instructions embedded inside a webpage or PDF can hijack subsequent tool calls.
- **Remediation:** Wrap external web/document content in explicit untrusted-data envelopes (`[UNTRUSTED_WEB_CONTENT] ...`) and add policy enforcement rejecting instruction-derived tool calls targeting sensitive tools (`run_terminal_command`, `fs_delete`, `/api/config`).

### SEC-05 [MEDIUM] — Sensitive Data / PII May Route to Cloud (`Gemini`) Without Redaction or Policy Check
- **Location:** `si_core/router.py`, `si_core/agent.py:950-980`.
- **Detail:** Online requests automatically inject Long-Term User Memory and conversation history into Gemini payloads with no sensitivity/privacy classification toggle.
- **Remediation:** Add a privacy classifier & per-request/memory sensitivity flag (`private_local_only`) that automatically routes sensitive/credential/private prompts to local Ollama (`si-operator:latest`).

### SEC-06 [MEDIUM] — `is_protected_path` & `server.py` Robustness Gaps
- **Location:** `si_core/safety.py:156-163`, `server.py:460`.
- **Detail:**
  1. `server.py:460` crashes `/api/jobs` (`AttributeError: router.classify_route`).
  2. `is_protected_path` checks basename equality for `.env`, `.ssh` paths, Windows/Program Files, **but** misses `.git/config`, browser credential stores (`AppData\Local\Google\Chrome\User Data`), Windows Registry/Startup folders, and `.pem`/`.key`/`.pfx` private keys.
  3. `si_memory.db` can be backed up/deleted via `fs_delete` (`storage.DB_PATH` is not in `is_protected_path`).

### REL-01 [MEDIUM] — Reliability & Resource Risks on 16 GB RAM / 4 GB VRAM Laptop
- Concurrent `Whisper.cpp` (`base` model) + local `Ollama` (`qwen3.5:4b`) + headless Chrome consumes ~3.8–4.0 GB VRAM and >85% RAM if uncoordinated.
- Orphaned `running` jobs in SQLite are never reconciled on startup (`server.py` boot recovery missing).
- `start_si.bat` fails fresh frontend builds (`popd` without `pushd`).
