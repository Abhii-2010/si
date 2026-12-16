"""SI Next-Gen FastAPI Server — Async streaming, background jobs, approvals, memory, and static HUD host."""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import queue
import secrets
import threading
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from si_core import agent, brain, cache, connectivity, laptop_control, memory, planner, privacy, proactive, providers, resources, router, safety, storage, stt, telemetry, tools, voice

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


def load_env_file() -> None:
    if not ENV_PATH.exists():
        return
    try:
        for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip("'").strip('"')
            if key:
                os.environ[key] = val
    except Exception as exc:
        print(f"[Warning] Failed to read .env: {exc}")


def upsert_env_vars(updates: dict[str, str]) -> None:
    lines: list[str] = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in remaining:
                new_lines.append(f"{k}={remaining.pop(k)}")
                continue
        new_lines.append(line)
    for k, v in remaining.items():
        new_lines.append(f"{k}={v}")
    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    for k, v in updates.items():
        os.environ[k] = v


def _get_api_key(body: dict[str, Any] | None = None) -> str:
    raw = os.getenv("GEMINI_API_KEY", "").strip()
    if not raw or raw == "your_gemini_api_key_here":
        raw = str((body or {}).get("api_key") or "").strip()
    return "" if raw == "your_gemini_api_key_here" else raw


load_env_file()
storage.init_db()
storage.reconcile_interrupted_jobs()
resources.submit_background(brain.consolidate_and_train)

_ALLOWED_ORIGINS = {
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}
_LOCAL_API_TOKEN = os.getenv("SI_API_TOKEN", "").strip() or secrets.token_urlsafe(32)


def get_local_api_token() -> str:
    return _LOCAL_API_TOKEN


app = FastAPI(title="SI Autonomous Personal Computer Agent", version="3.0.0")


def _origin_is_allowed(request: Request) -> bool:
    origin = (request.headers.get("origin") or "").strip()
    if origin and origin not in _ALLOWED_ORIGINS:
        return False
    sec_fetch = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch == "cross-site":
        return False
    return True


@app.middleware("http")
async def local_security_middleware(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/") or request.method == "OPTIONS":
        return await call_next(request)

    if not _origin_is_allowed(request):
        return JSONResponse({"error": "Forbidden cross-origin request"}, status_code=403)

    public_get_paths = {"/api/status", "/api/auth/session"}
    if request.method == "GET" and (
        path in public_get_paths
        or path.startswith("/api/outputs/")
        or path.startswith("/api/screenshots/")
    ):
        return await call_next(request)

    provided = (request.headers.get("x-si-token") or "").strip()
    if not provided or not hmac.compare_digest(provided, _LOCAL_API_TOKEN):
        return JSONResponse({"error": "Unauthorized: missing or invalid X-SI-Token"}, status_code=401)

    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(_ALLOWED_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-SI-Token"],
)


@app.get("/api/auth/session")
async def get_auth_session(request: Request) -> JSONResponse:
    if not _origin_is_allowed(request):
        raise HTTPException(status_code=403, detail="Cross-site token access denied")
    return JSONResponse({"token": _LOCAL_API_TOKEN}, headers={"Cache-Control": "no-store"})


def _snapshot_state() -> dict[str, Any]:
    return {
        "tasks": storage.list_tasks("all"),
        "notes": storage.search_notes(""),
        "memories": storage.list_memories(limit=60),
        "jobs": storage.list_jobs(limit=25),
        "approvals": storage.list_approvals("pending"),
        "activity": storage.get_activity_log(limit=25),
    }


@app.get("/api/status")
async def get_status() -> dict[str, Any]:
    load_env_file()
    api_key = _get_api_key()
    preferred = os.getenv("SI_MODEL", "auto")
    conn = await asyncio.to_thread(connectivity.get_connectivity_status)
    plan = router.build_execution_plan("check status", preferred, conn_status=conn)
    tel = await asyncio.to_thread(tools.get_system_telemetry)
    prefs = storage.get_preferences()
    first_target = plan["targets"][0] if plan["targets"] else {"provider": "offline", "model": "offline-operator"}
    return {
        "status": "online",
        "core": "SI Hybrid Local + Cloud Operator",
        "model": first_target["model"],
        "active_provider": first_target["provider"],
        "preferred_model": preferred,
        "available_models": router.list_all_selectable_models(conn),
        "has_api_key": bool(api_key and len(api_key) > 5),
        "pc_control_armed": safety.is_pc_control_armed(),
        "full_approval": safety.is_full_approval_enabled(),
        "privacy_policy": prefs.get("privacy_policy", "strict"),
        "operation_mode": prefs.get("operation_mode", "automatic"),
        "preferred_provider": prefs.get("preferred_provider", "auto"),
        "ollama_base_url": prefs.get("ollama_base_url", "http://127.0.0.1:11434/v1"),
        "local_model": prefs.get("local_model", "auto"),
        "cloud_model": prefs.get("cloud_model", "auto"),
        "openai_compat_url": prefs.get("openai_compat_url", ""),
        "openai_compat_model": prefs.get("openai_compat_model", ""),
        "connectivity": conn,
        "theme": prefs.get("theme", "dark"),
        "voice_id": prefs.get("voice_id", "ava"),
        "voice_speed": float(prefs.get("voice_speed", "0.94") or 0.94),
        "voice_presets": voice.list_voice_presets(),
        "recognition_language": prefs.get("recognition_language", "auto"),
        "response_language": prefs.get("response_language", "match_user"),
        "voice_language": prefs.get("voice_language", "auto"),
        "stt_engine": prefs.get("stt_engine", "whisper"),
        "whisper_ready": stt.is_whisper_ready(),
        "piper_ready": voice.is_piper_ready(),
        "cache": cache.RESPONSE_CACHE.stats(),
        "telemetry": tel,
        "task_counts": {
            "pending": len(storage.list_tasks("pending")),
            "done": len(storage.list_tasks("done")),
        },
        "pending_approvals_count": len(storage.list_approvals("pending")),
        "tool_count": len(tools.ALL_TOOLS),
    }


@app.get("/api/providers/status")
async def get_provider_status(probe_gemini: bool = False) -> dict[str, Any]:
    load_env_file()
    conn = await asyncio.to_thread(connectivity.get_connectivity_status, True, probe_gemini)
    prefs = storage.get_preferences()
    return {
        "connectivity": conn,
        "operation_mode": prefs.get("operation_mode", "automatic"),
        "preferred_provider": prefs.get("preferred_provider", "auto"),
        "local_model": prefs.get("local_model", "auto"),
        "cloud_model": prefs.get("cloud_model", "auto"),
        "ollama_base_url": prefs.get("ollama_base_url", "http://127.0.0.1:11434/v1"),
        "openai_compat_url": prefs.get("openai_compat_url", ""),
        "openai_compat_model": prefs.get("openai_compat_model", ""),
    }


@app.post("/api/providers/test")
async def test_provider_connection(request: Request) -> dict[str, Any]:
    import time as _time
    load_env_file()
    body = await request.json()
    prov = str(body.get("provider") or "ollama").strip().lower()
    t0 = _time.time()

    if prov == "gemini":
        key = str(body.get("api_key") or _get_api_key()).strip()
        inet = await asyncio.to_thread(connectivity.check_internet)
        res = await asyncio.to_thread(connectivity.check_gemini, key, inet, True)
        connectivity.mark_gemini_health(res["available"], res.get("error", ""))
        return {
            "ok": res["available"],
            "provider": "gemini",
            "status": res["status"],
            "error": res.get("error", ""),
            "model_count": res.get("model_count", 0),
            "ms": int((_time.time() - t0) * 1000),
        }

    if prov == "ollama":
        prefs = storage.get_preferences()
        url = str(body.get("ollama_base_url") or prefs.get("ollama_base_url", "http://127.0.0.1:11434/v1")).strip()
        info = await asyncio.to_thread(connectivity.check_ollama, url)
        return {
            "ok": info["online"],
            "provider": "ollama",
            "installed_models": info.get("installed_models", []),
            "loaded_models": info.get("loaded_models", []),
            "error": info.get("error", ""),
            "ms": int((_time.time() - t0) * 1000),
        }

    if prov == "openai_compat":
        prefs = storage.get_preferences()
        url = str(body.get("openai_compat_url") or prefs.get("openai_compat_url", "")).strip()
        key = str(body.get("openai_compat_key") or os.getenv("OPENAI_COMPAT_API_KEY", "")).strip()
        model = str(body.get("openai_compat_model") or prefs.get("openai_compat_model", "")).strip()
        if not url or not model:
            return {"ok": False, "provider": "openai_compat", "error": "Base URL and model name are required."}
        try:
            p = providers.OpenAICompatibleProvider("openai_compat", url, key, timeout_sec=10.0, is_ollama=False)
            resp = await asyncio.to_thread(p.generate, model, "Reply OK.", [{"role": "user", "content": "Say OK"}])
            return {"ok": True, "provider": "openai_compat", "reply": resp.text[:80], "ms": int((_time.time() - t0) * 1000)}
        except Exception as exc:
            return {"ok": False, "provider": "openai_compat", "error": str(exc), "ms": int((_time.time() - t0) * 1000)}

    raise HTTPException(status_code=400, detail=f"Unknown provider: {prov}")


@app.get("/api/telemetry")
async def get_telemetry() -> dict[str, Any]:
    return await asyncio.to_thread(tools.get_system_telemetry)


@app.get("/api/intelligence/telemetry")
async def get_intelligence_telemetry(limit: int = 60) -> dict[str, Any]:
    out = await asyncio.to_thread(telemetry.get_telemetry_summary, limit)
    out["resources"] = await asyncio.to_thread(resources.get_resource_status)
    return out


@app.get("/api/resources")
async def get_resources_endpoint() -> dict[str, Any]:
    return await asyncio.to_thread(resources.get_resource_status)


@app.get("/api/insights")
async def get_insights() -> dict[str, Any]:
    tel = await asyncio.to_thread(tools.get_system_telemetry)
    return {"insights": proactive.generate_proactive_insights(tel)}


@app.post("/api/config")
async def update_config(request: Request) -> dict[str, Any]:
    body = await request.json()
    updates: dict[str, str] = {}
    new_key = str(body.get("api_key") or "").strip()
    if new_key:
        updates["GEMINI_API_KEY"] = new_key
    preferred_model = str(body.get("preferred_model") or "").strip()
    if preferred_model:
        updates["SI_MODEL"] = preferred_model
    if updates:
        upsert_env_vars(updates)

    if "theme" in body:
        storage.set_preference("theme", "light" if body["theme"] == "light" else "dark")
    if "operation_mode" in body and body["operation_mode"] in {"automatic", "local", "cloud"}:
        storage.set_preference("operation_mode", body["operation_mode"])
    if "privacy_policy" in body and str(body["privacy_policy"]).strip().lower() in set(privacy.VALID_POLICIES):
        storage.set_preference("privacy_policy", str(body["privacy_policy"]).strip().lower())
    if "preferred_provider" in body and body["preferred_provider"] in {"auto", "ollama", "gemini", "openai_compat"}:
        storage.set_preference("preferred_provider", body["preferred_provider"])
    if "ollama_base_url" in body and str(body["ollama_base_url"]).strip():
        storage.set_preference("ollama_base_url", str(body["ollama_base_url"]).strip())
        upsert_env_vars({"OLLAMA_BASE_URL": str(body["ollama_base_url"]).strip()})
    if "local_model" in body and str(body["local_model"]).strip():
        storage.set_preference("local_model", str(body["local_model"]).strip())
        upsert_env_vars({"OLLAMA_MODEL": str(body["local_model"]).strip()})
    if "cloud_model" in body and str(body["cloud_model"]).strip():
        storage.set_preference("cloud_model", str(body["cloud_model"]).strip())
    if "openai_compat_url" in body:
        storage.set_preference("openai_compat_url", str(body["openai_compat_url"]).strip())
    if "openai_compat_model" in body:
        storage.set_preference("openai_compat_model", str(body["openai_compat_model"]).strip())
    if "openai_compat_key" in body and str(body["openai_compat_key"]).strip():
        upsert_env_vars({"OPENAI_COMPAT_API_KEY": str(body["openai_compat_key"]).strip()})
    if "voice_id" in body and str(body["voice_id"]).strip():
        storage.set_preference("voice_id", str(body["voice_id"]).strip().lower())
    if "voice_speed" in body:
        try:
            spd = max(0.75, min(1.25, float(body["voice_speed"])))
            storage.set_preference("voice_speed", str(spd))
        except (TypeError, ValueError):
            pass
    if "recognition_language" in body and body["recognition_language"] in {"auto", "english", "hindi", "hinglish"}:
        storage.set_preference("recognition_language", body["recognition_language"])
    if "response_language" in body and body["response_language"] in {"match_user", "auto", "english", "hindi", "hinglish"}:
        storage.set_preference("response_language", body["response_language"])
    if "voice_language" in body and body["voice_language"] in {"auto", "english", "hindi", "hinglish"}:
        storage.set_preference("voice_language", body["voice_language"])
    if "stt_engine" in body and body["stt_engine"] in {"whisper", "browser", "auto"}:
        storage.set_preference("stt_engine", body["stt_engine"])

    connectivity.get_connectivity_status(force=True)
    api_key = _get_api_key()
    prefs = storage.get_preferences()
    return {
        "status": "success",
        "has_api_key": bool(api_key and len(api_key) > 5),
        "preferred_model": os.getenv("SI_MODEL", "auto"),
        "operation_mode": prefs.get("operation_mode", "automatic"),
        "privacy_policy": prefs.get("privacy_policy", "strict"),
        "preferred_provider": prefs.get("preferred_provider", "auto"),
        "local_model": prefs.get("local_model", "auto"),
        "cloud_model": prefs.get("cloud_model", "auto"),
        "theme": prefs.get("theme", "dark"),
        "voice_id": prefs.get("voice_id", "ava"),
        "voice_speed": float(prefs.get("voice_speed", "0.94") or 0.94),
        "recognition_language": prefs.get("recognition_language", "auto"),
        "response_language": prefs.get("response_language", "match_user"),
        "voice_language": prefs.get("voice_language", "auto"),
        "stt_engine": prefs.get("stt_engine", "whisper"),
    }


@app.post("/api/model/switch")
async def switch_model_endpoint(request: Request) -> dict[str, Any]:
    body = await request.json()
    target = str(body.get("model") or body.get("preferred_model") or "auto").strip()
    res = await asyncio.to_thread(router.switch_active_model, target)
    if res.get("env_updates"):
        upsert_env_vars(res["env_updates"])
    return res


@app.post("/api/stt")
async def speech_to_text(request: Request, lang: str = "") -> dict[str, Any]:
    wav_bytes = await request.body()
    if not wav_bytes:
        raise HTTPException(status_code=400, detail="Empty audio payload")
    prefs = storage.get_preferences()
    rec_lang = lang.strip() or prefs.get("recognition_language", "auto")
    try:
        return await asyncio.to_thread(stt.transcribe_wav_bytes, wav_bytes, rec_lang)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Whisper STT error: {exc}")


@app.post("/api/tts")
async def text_to_speech(request: Request) -> Response:
    body = await request.json()
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text required")
    conn = connectivity.get_connectivity_status()
    prefs = storage.get_preferences()
    voice_id = str(body.get("voice_id") or prefs.get("voice_id", "ava")).strip()
    voice_lang = str(body.get("voice_language") or prefs.get("voice_language", "auto")).strip()
    speed = float(body.get("voice_speed") or prefs.get("voice_speed", "0.94") or 0.94)
    prefer_offline = not bool(conn.get("internet_online", True))
    try:
        audio_bytes, mime_type = await voice.synthesize_speech(
            text=text,
            voice_id=voice_id,
            speed=speed,
            voice_language=voice_lang,
            prefer_offline=prefer_offline,
        )
        if not audio_bytes:
            raise HTTPException(status_code=503, detail="No TTS audio generated")
        return Response(content=audio_bytes, media_type=mime_type)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"TTS unavailable: {exc}")


@app.post("/api/control/arm")
async def set_control_arm(request: Request) -> dict[str, Any]:
    body = await request.json()
    trust_mode = str(body.get("trust_mode") or "").strip().lower()
    if trust_mode == "full":
        armed = safety.set_pc_control_armed(True)
        full_app = safety.set_full_approval(True)
    elif trust_mode == "guarded":
        armed = safety.set_pc_control_armed(True)
        full_app = safety.set_full_approval(False)
    elif trust_mode == "safe":
        armed = safety.set_pc_control_armed(False)
        full_app = safety.is_full_approval_enabled()
    else:
        armed = safety.set_pc_control_armed(bool(body["armed"])) if "armed" in body else safety.is_pc_control_armed()
        full_app = safety.set_full_approval(bool(body["full_approval"])) if "full_approval" in body else safety.is_full_approval_enabled()
    return {"status": "success", "pc_control_armed": armed, "full_approval": full_app}


@app.post("/api/laptop/command")
async def laptop_single_command(request: Request) -> dict[str, Any]:
    body = await request.json()
    mode_name = str(body.get("mode") or "").strip()
    action = str(body.get("action") or "").strip()
    value = str(body.get("value") or "")
    if mode_name:
        res = await asyncio.to_thread(laptop_control.run_laptop_mode, mode_name)
        storage.log_activity("run_laptop_mode", f"Mode '{mode_name}': {'ok' if res.get('ok') else res.get('error')}")
        return res
    if not action:
        raise HTTPException(status_code=400, detail="action or mode required")
    decision, reason = safety.assess_tool_call("laptop_control", {"action": action, "value": value})
    if decision == "block":
        return {"ok": False, "blocked": True, "error": reason}
    if decision == "require_approval":
        app_req = storage.create_approval("laptop_control", {"action": action, "value": value}, reason, "high")
        return {"ok": False, "pending_approval": True, "approval": app_req}
    res = await asyncio.to_thread(laptop_control.laptop_control, action, value)
    storage.log_activity("laptop_control", f"{action} {value}".strip())
    return res


@app.post("/api/stop")
async def emergency_stop() -> dict[str, Any]:
    res = await asyncio.to_thread(safety.trigger_emergency_stop)
    return {"status": "stopped", **res}


@app.post("/api/chat")
async def chat_sync(request: Request) -> dict[str, Any]:
    load_env_file()
    body = await request.json()
    prompt = str(body.get("prompt") or "").strip()
    session_id = str(body.get("session_id") or "default").strip() or "default"
    preferred_model = str(body.get("preferred_model") or os.getenv("SI_MODEL", "auto")).strip()
    api_key = _get_api_key(body)

    result = await asyncio.to_thread(
        agent.process_command,
        prompt=prompt,
        api_key=api_key,
        preferred_model=preferred_model,
        session_id=session_id,
    )
    result.update(_snapshot_state())
    return result


@app.post("/api/chat/stream")
async def chat_stream(request: Request) -> StreamingResponse:
    load_env_file()
    body = await request.json()
    prompt = str(body.get("prompt") or "").strip()
    session_id = str(body.get("session_id") or "default").strip() or "default"
    preferred_model = str(body.get("preferred_model") or os.getenv("SI_MODEL", "auto")).strip()
    api_key = _get_api_key(body)

    q: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def worker() -> None:
        try:
            for ev in agent.stream_command(
                prompt=prompt,
                api_key=api_key,
                preferred_model=preferred_model,
                session_id=session_id,
            ):
                if ev.get("type") in {"done", "error"}:
                    ev.update(_snapshot_state())
                q.put(ev)
        except Exception as exc:
            q.put({"type": "error", "status": "error", "error": str(exc)})
        finally:
            q.put(None)

    resources.submit_chat_worker(worker)

    async def event_gen():
        while True:
            item = await asyncio.to_thread(q.get)
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Background Jobs (Concurrent execution + Cancel + Retry)
# ---------------------------------------------------------------------------

def _launch_background_job(prompt: str, preferred_model: str, session_id: str, retry_count: int = 0) -> dict[str, Any]:
    load_env_file()
    api_key = _get_api_key()
    route = router.classify_route(prompt, preferred_model)
    job = storage.create_job(title=prompt[:80], prompt=prompt, route_tier=route["tier"])
    if retry_count:
        job = storage.update_job(job["id"], retry_count=retry_count) or job

    def runner() -> None:
        agent.process_command(
            prompt=prompt,
            api_key=api_key,
            preferred_model=preferred_model,
            session_id=session_id,
            job_id=job["id"],
        )

    resources.submit_background(runner)
    return job


@app.get("/api/jobs")
async def get_jobs() -> dict[str, Any]:
    return {"jobs": storage.list_jobs(limit=30)}


@app.get("/api/plans")
async def get_plans(limit: int = 20) -> dict[str, Any]:
    return {"plans": storage.list_plans(limit=limit)}


@app.get("/api/plans/{job_id}")
async def get_job_plan(job_id: str) -> dict[str, Any]:
    rec = storage.get_plan_by_job(job_id) or storage.get_plan_by_id(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Plan not found")
    return rec


@app.post("/api/plans/{plan_id}/pause")
async def pause_plan(plan_id: str) -> dict[str, Any]:
    rec = storage.get_plan_by_id(plan_id) or storage.get_plan_by_job(plan_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Plan not found")
    plan = planner.Plan.from_dict(rec)
    if plan.job_id:
        safety.pause_job(plan.job_id)
    snap = plan.mark_paused()
    return {"status": "paused", "plan": snap, "plans": storage.list_plans(limit=20)}


@app.post("/api/plans/{plan_id}/resume")
async def resume_plan(plan_id: str) -> dict[str, Any]:
    rec = storage.get_plan_by_id(plan_id) or storage.get_plan_by_job(plan_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Plan not found")
    plan = planner.Plan.from_dict(rec)
    if plan.job_id:
        safety.resume_job(plan.job_id)
    snap = plan.mark_resumed()
    return {"status": "running", "plan": snap, "plans": storage.list_plans(limit=20)}


@app.post("/api/plans/{plan_id}/cancel")
async def cancel_plan(plan_id: str) -> dict[str, Any]:
    rec = storage.get_plan_by_id(plan_id) or storage.get_plan_by_job(plan_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Plan not found")
    plan = planner.Plan.from_dict(rec)
    if plan.job_id:
        safety.cancel_job(plan.job_id)
    snap = plan.mark_cancelled()
    return {"status": "cancelled", "plan": snap, "plans": storage.list_plans(limit=20)}


@app.post("/api/jobs")
async def create_bg_job(request: Request) -> dict[str, Any]:
    body = await request.json()
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt required")
    preferred = str(body.get("preferred_model") or os.getenv("SI_MODEL", "auto")).strip()
    session_id = str(body.get("session_id") or "default").strip() or "default"
    job = _launch_background_job(prompt, preferred, session_id)
    return {"status": "queued", "job": job, "jobs": storage.list_jobs(limit=30)}


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_bg_job(job_id: str) -> dict[str, Any]:
    ok = safety.cancel_job(job_id)
    return {"status": "cancelled" if ok else "ignored", "jobs": storage.list_jobs(limit=30)}


@app.post("/api/jobs/{job_id}/retry")
async def retry_bg_job(job_id: str) -> dict[str, Any]:
    old = storage.get_job(job_id)
    if not old:
        raise HTTPException(status_code=404, detail="Job not found")
    preferred = os.getenv("SI_MODEL", "auto")
    new_job = _launch_background_job(old["prompt"], preferred, "default", retry_count=old.get("retry_count", 0) + 1)
    return {"status": "queued", "job": new_job, "jobs": storage.list_jobs(limit=30)}


# ---------------------------------------------------------------------------
# Approvals (Security Confirmation Gate)
# ---------------------------------------------------------------------------

@app.get("/api/approvals")
async def get_approvals(status: str = "pending") -> dict[str, Any]:
    return {"approvals": storage.list_approvals(status=status)}


@app.post("/api/approvals/{approval_id}/decide")
async def decide_approval(approval_id: str, request: Request) -> dict[str, Any]:
    body = await request.json()
    approve = bool(body.get("approve", False))
    if bool(body.get("enable_full_approval", False)):
        safety.set_pc_control_armed(True)
        safety.set_full_approval(True)
    res = await asyncio.to_thread(agent.execute_approved_tool, approval_id, approve)
    res["full_approval"] = safety.is_full_approval_enabled()
    res["pc_control_armed"] = safety.is_pc_control_armed()
    res.update(_snapshot_state())
    return res


@app.post("/api/approvals/approve-all")
async def approve_all_pending() -> dict[str, Any]:
    pending = storage.list_approvals(status="pending")
    results = []
    for item in pending:
        res = await asyncio.to_thread(agent.execute_approved_tool, item["id"], True)
        results.append(res)
    snap = _snapshot_state()
    snap["ok"] = True
    snap["count"] = len(results)
    snap["full_approval"] = safety.is_full_approval_enabled()
    snap["pc_control_armed"] = safety.is_pc_control_armed()
    return snap


# ---------------------------------------------------------------------------
# History, Tasks, Notes, Routines, Long-Term Memories, Outputs & Screenshots
# ---------------------------------------------------------------------------

@app.get("/api/history")
async def get_history(session_id: str = "default") -> dict[str, Any]:
    return {"messages": storage.get_messages(session_id=session_id)}


@app.post("/api/history/clear")
async def clear_history(request: Request) -> dict[str, Any]:
    body = await request.json()
    session_id = str(body.get("session_id") or "default").strip() or "default"
    storage.clear_messages(session_id=session_id)
    return {"status": "success"}


@app.get("/api/tasks")
async def get_tasks(status: str = "all") -> dict[str, Any]:
    return {"tasks": storage.list_tasks(status=status)}


@app.post("/api/tasks")
async def add_task(request: Request) -> dict[str, Any]:
    body = await request.json()
    title = str(body.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title required")
    task = storage.create_task(
        title=title,
        priority=str(body.get("priority", "normal")),
        category=str(body.get("category", "general")),
        due_at=str(body.get("due_at", "")),
    )
    storage.log_activity("add_task", f"Created task #{task['id']}: {task['title']}")
    return {"status": "success", "task": task, "tasks": storage.list_tasks("all")}


@app.patch("/api/tasks/{task_id}")
async def patch_task(task_id: int, request: Request) -> dict[str, Any]:
    body = await request.json()
    updated = storage.update_task_status(task_id, str(body.get("status", "done")))
    if not updated:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"status": "success", "task": updated, "tasks": storage.list_tasks("all")}


@app.delete("/api/tasks/{task_id}")
async def del_task(task_id: int) -> dict[str, Any]:
    ok = storage.delete_task(task_id)
    return {"status": "success" if ok else "error", "tasks": storage.list_tasks("all")}


@app.get("/api/notes")
async def get_notes(q: str = "") -> dict[str, Any]:
    return {"notes": storage.search_notes(query=q)}


@app.post("/api/notes")
async def add_note(request: Request) -> dict[str, Any]:
    body = await request.json()
    title = str(body.get("title") or "").strip()
    content = str(body.get("content") or "").strip()
    if not title or not content:
        raise HTTPException(status_code=400, detail="Title and content required")
    note = storage.upsert_note(title=title, content=content, tags=str(body.get("tags", "")))
    return {"status": "success", "note": note, "notes": storage.search_notes("")}


@app.delete("/api/notes/{note_id}")
async def del_note(note_id: int) -> dict[str, Any]:
    ok = storage.delete_note(note_id)
    return {"status": "success" if ok else "error", "notes": storage.search_notes("")}


@app.get("/api/memories")
async def get_memories(category: str = "") -> dict[str, Any]:
    return {"memories": storage.list_memories(category=category)}


@app.post("/api/memories")
async def add_memory(request: Request) -> dict[str, Any]:
    body = await request.json()
    content = str(body.get("content") or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="Content required")
    res = memory.remember(
        content=content,
        category=str(body.get("category", "preference")),
        importance=int(body.get("importance", 3)),
    )
    return {**res, "memories": storage.list_memories()}


@app.delete("/api/memories/{memory_id}")
async def del_memory(memory_id: int) -> dict[str, Any]:
    ok = storage.delete_memory(memory_id)
    return {"status": "success" if ok else "error", "memories": storage.list_memories()}


@app.get("/api/brain/status")
async def get_brain_status() -> dict[str, Any]:
    return await asyncio.to_thread(brain.get_brain_overview)


@app.post("/api/brain/train")
async def train_brain_endpoint() -> dict[str, Any]:
    res = await asyncio.to_thread(brain.consolidate_and_train)
    overview = await asyncio.to_thread(brain.get_brain_overview)
    return {**res, **overview}


@app.post("/api/brain/teach")
async def teach_brain_endpoint(request: Request) -> dict[str, Any]:
    body = await request.json()
    task_pattern = str(body.get("task_pattern") or "").strip()
    solution_recipe = str(body.get("solution_recipe") or "").strip()
    if not task_pattern or not solution_recipe:
        raise HTTPException(status_code=400, detail="task_pattern and solution_recipe required")
    res = await asyncio.to_thread(brain.teach_skill, task_pattern, solution_recipe)
    overview = await asyncio.to_thread(brain.get_brain_overview)
    return {**res, **overview}


@app.delete("/api/brain/skills/{skill_id}")
async def del_brain_skill(skill_id: int) -> dict[str, Any]:
    ok = storage.delete_brain_skill(skill_id)
    overview = await asyncio.to_thread(brain.get_brain_overview)
    return {"status": "success" if ok else "error", **overview}


@app.get("/api/routines")
async def get_routines() -> dict[str, Any]:
    return {"routines": storage.list_routines()}


@app.post("/api/routines")
async def add_routine(request: Request) -> dict[str, Any]:
    body = await request.json()
    name = str(body.get("name") or "").strip()
    prompt = str(body.get("prompt") or "").strip()
    if not name or not prompt:
        raise HTTPException(status_code=400, detail="Name and prompt required")
    routine = storage.upsert_routine(name=name, description=str(body.get("description", "")), prompt=prompt)
    return {"status": "success", "routine": routine, "routines": storage.list_routines()}


@app.post("/api/routines/{routine_id}/run")
async def run_routine(routine_id: int, request: Request) -> dict[str, Any]:
    load_env_file()
    routine = storage.get_routine(routine_id)
    if not routine:
        raise HTTPException(status_code=404, detail="Routine not found")
    storage.mark_routine_run(routine_id)
    body = await request.json() if request.headers.get("content-length") else {}
    api_key = _get_api_key(body)
    session_id = str((body or {}).get("session_id") or "default").strip() or "default"
    result = await asyncio.to_thread(
        agent.process_command,
        prompt=routine["prompt"],
        api_key=api_key,
        preferred_model=os.getenv("SI_MODEL", "auto"),
        session_id=session_id,
    )
    result["routine"] = routine["name"]
    result["routines"] = storage.list_routines()
    result.update(_snapshot_state())
    return result


@app.delete("/api/routines/{routine_id}")
async def del_routine(routine_id: int) -> dict[str, Any]:
    ok = storage.delete_routine(routine_id)
    return {"status": "success" if ok else "error", "routines": storage.list_routines()}


@app.get("/api/activity")
async def get_activity() -> dict[str, Any]:
    return {"activity": storage.get_activity_log(limit=40)}


@app.get("/api/files")
async def list_generated_files() -> dict[str, Any]:
    storage.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    storage.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        {"name": p.name, "bytes": p.stat().st_size, "url": f"/api/outputs/{p.name}"}
        for p in sorted(storage.OUTPUTS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)
        if p.is_file()
    ][:25]
    shots = [
        {"name": p.name, "bytes": p.stat().st_size, "url": f"/api/screenshots/{p.name}"}
        for p in sorted(storage.SCREENSHOTS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)
        if p.is_file()
    ][:15]
    return {"outputs": outputs, "screenshots": shots}


@app.get("/api/outputs/{filename}")
async def serve_output(filename: str) -> FileResponse:
    target = (storage.OUTPUTS_DIR / Path(filename).name).resolve()
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Output file not found")
    return FileResponse(str(target), filename=target.name)


@app.get("/api/screenshots/{filename}")
async def serve_screenshot(filename: str) -> FileResponse:
    target = (storage.SCREENSHOTS_DIR / Path(filename).name).resolve()
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(str(target), media_type="image/png")


if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"error": "Not found"}, status_code=404)
        candidate = (FRONTEND_DIST / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
        except ValueError:
            pass
        index_file = FRONTEND_DIST / "index.html"
        if index_file.exists():
            html = index_file.read_text(encoding="utf-8")
            meta_tag = f'<meta name="si-api-token" content="{_LOCAL_API_TOKEN}" />'
            if "</head>" in html:
                html = html.replace("</head>", f"  {meta_tag}\n</head>", 1)
            else:
                html = meta_tag + html
            return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})
        return JSONResponse({"error": "Frontend build missing"}, status_code=404)


def run_server() -> None:
    load_env_file()
    storage.init_db()
    storage.reconcile_interrupted_jobs()
    host = os.getenv("SI_BIND_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("PORT", "8000") or 8000)
    print(f"SI Next-Gen Operator Server online at http://localhost:{port} ({len(tools.ALL_TOOLS)} tools armed)")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    run_server()
