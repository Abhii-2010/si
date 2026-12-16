"""Typed Structured Task Planner (Plan / PlanStep) & Autonomous Execution Engine."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Callable

from si_core import safety, storage, verifier

_TRANSIENT_ERROR_RE = re.compile(
    r"(timeout|timed out|temporary|transient|try again|rate limit|429|502|503|504|connection reset|busy|locked|stale element)",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def is_transient_error(err: BaseException | str) -> bool:
    """Return True only when an error is plausibly transient and safe to retry."""
    msg = str(err or "")
    if isinstance(err, (TimeoutError, ConnectionError)):
        return True
    return bool(_TRANSIENT_ERROR_RE.search(msg))


@dataclass
class PlanStep:
    id: str
    description: str
    dependencies: list[str] = field(default_factory=list)
    required_tools: list[str] = field(default_factory=list)
    tool_name: str = ""
    tool_args: dict[str, Any] = field(default_factory=dict)
    state: str = "pending"  # pending | running | paused | completed | failed | skipped | cancelled | waiting_approval
    timeout_sec: int = 60
    max_retries: int = 1
    retry_count: int = 0
    precondition: str = "none"
    postcondition: str = "tool_ok_true"
    verification_result: dict[str, Any] | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlanStep:
        return cls(
            id=str(data.get("id") or f"s_{uuid.uuid4().hex[:6]}"),
            description=str(data.get("description") or ""),
            dependencies=list(data.get("dependencies") or []),
            required_tools=list(data.get("required_tools") or []),
            tool_name=str(data.get("tool_name") or ""),
            tool_args=dict(data.get("tool_args") or {}),
            state=str(data.get("state") or "pending"),
            timeout_sec=int(data.get("timeout_sec", 60) or 60),
            max_retries=int(data.get("max_retries", 1) if data.get("max_retries") is not None else 1),
            retry_count=int(data.get("retry_count", 0) or 0),
            precondition=str(data.get("precondition") or "none"),
            postcondition=str(data.get("postcondition") or "tool_ok_true"),
            verification_result=data.get("verification_result"),
            error=str(data.get("error") or ""),
        )


@dataclass
class Plan:
    plan_id: str
    job_id: str
    goal: str
    intent: str
    privacy_level: str = "normal"
    steps: list[PlanStep] = field(default_factory=list)
    status: str = "planned"  # planned | running | paused | completed | failed | cancelled | waiting_approval | interrupted
    checkpoint_step_id: str = ""
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "job_id": self.job_id,
            "goal": self.goal,
            "intent": self.intent,
            "privacy_level": self.privacy_level,
            "status": self.status,
            "checkpoint_step_id": self.checkpoint_step_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "steps": [s.to_dict() for s in self.steps],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Plan:
        raw_plan = data.get("plan") if isinstance(data.get("plan"), dict) and "steps" not in data else data
        steps = [PlanStep.from_dict(s) for s in (raw_plan.get("steps") or []) if isinstance(s, dict)]
        return cls(
            plan_id=str(raw_plan.get("plan_id") or data.get("plan_id") or f"plan_{uuid.uuid4().hex[:10]}"),
            job_id=str(raw_plan.get("job_id") or data.get("job_id") or ""),
            goal=str(raw_plan.get("goal") or data.get("goal") or ""),
            intent=str(raw_plan.get("intent") or data.get("intent") or "general"),
            privacy_level=str(raw_plan.get("privacy_level") or "normal"),
            steps=steps,
            status=str(data.get("status") or raw_plan.get("status") or "planned"),
            checkpoint_step_id=str(data.get("checkpoint_step_id") or raw_plan.get("checkpoint_step_id") or ""),
            created_at=str(raw_plan.get("created_at") or data.get("created_at") or _now_iso()),
            updated_at=str(raw_plan.get("updated_at") or data.get("updated_at") or _now_iso()),
        )

    def get_step(self, step_id: str) -> PlanStep | None:
        for s in self.steps:
            if s.id == step_id:
                return s
        return None

    def ready_steps(self) -> list[PlanStep]:
        completed_ids = {s.id for s in self.steps if s.state == "completed"}
        return [
            s
            for s in self.steps
            if s.state == "pending" and all(dep in completed_ids for dep in s.dependencies)
        ]

    def validate_dag(self) -> tuple[bool, str]:
        """Verify dependencies exist and contain no cycles."""
        ids = {s.id for s in self.steps}
        for s in self.steps:
            missing = [d for d in s.dependencies if d not in ids]
            if missing:
                return False, f"Step '{s.id}' references unknown dependencies: {missing}"
        temp: set[str] = set()
        perm: set[str] = set()
        deps_map = {s.id: s.dependencies for s in self.steps}

        def _visit(nid: str) -> bool:
            if nid in perm:
                return True
            if nid in temp:
                return False
            temp.add(nid)
            for dep in deps_map.get(nid, []):
                if not _visit(dep):
                    return False
            temp.remove(nid)
            perm.add(nid)
            return True

        for s in self.steps:
            if not _visit(s.id):
                return False, f"Dependency cycle detected involving step '{s.id}'"
        return True, ""

    def checkpoint(self, step_id: str = "") -> dict[str, Any]:
        if step_id:
            self.checkpoint_step_id = step_id
        self.updated_at = _now_iso()
        data = self.to_dict()
        storage.save_plan_checkpoint(
            plan_id=self.plan_id,
            job_id=self.job_id,
            goal=self.goal,
            intent=self.intent,
            status=self.status,
            checkpoint_step_id=self.checkpoint_step_id,
            plan_dict=data,
        )
        return data

    def add_or_update_tool_step(
        self,
        *,
        step_id: str,
        tool_name: str,
        description: str,
        state: str,
        verification_result: dict[str, Any] | None = None,
        error: str = "",
        dependencies: list[str] | None = None,
        tool_args: dict[str, Any] | None = None,
    ) -> PlanStep:
        step = self.get_step(step_id)
        if step is None:
            step = PlanStep(
                id=step_id,
                description=description[:180],
                dependencies=list(dependencies or []),
                required_tools=[tool_name] if tool_name else [],
                tool_name=tool_name,
                tool_args=dict(tool_args or {}),
                state=state,
                precondition="pc_control_armed_and_policy_allowed",
                postcondition=f"verified:{tool_name}" if tool_name else "response_nonempty",
                verification_result=verification_result,
                error=error[:240] if error else "",
            )
            synth = self.get_step("s_respond")
            if synth is not None:
                if step.id not in synth.dependencies:
                    synth.dependencies.append(step.id)
                idx = self.steps.index(synth)
                self.steps.insert(idx, step)
            else:
                self.steps.append(step)
        else:
            step.state = state
            if verification_result is not None:
                step.verification_result = verification_result
            if error:
                step.error = error[:240]
        self.checkpoint(step.id)
        return step

    def mark_paused(self) -> dict[str, Any]:
        self.status = "paused"
        for s in self.steps:
            if s.state == "running":
                s.state = "paused"
        return self.checkpoint()

    def mark_resumed(self) -> dict[str, Any]:
        self.status = "running"
        for s in self.steps:
            if s.state in {"paused", "interrupted", "running"}:
                s.state = "pending"
        return self.checkpoint()

    def mark_cancelled(self) -> dict[str, Any]:
        self.status = "cancelled"
        for s in self.steps:
            if s.state in {"pending", "running", "paused"}:
                s.state = "cancelled"
        return self.checkpoint()


class AutonomousPlanExecutor:
    """Dependency-aware, approval-gated Plan executor with postcondition verification and recovery."""

    def __init__(
        self,
        tool_runner: Callable[[str, dict[str, Any]], dict[str, Any]],
        *,
        verifier_fn: Callable[[str, dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
        approval_fn: Callable[[PlanStep, str], dict[str, Any]] | None = None,
    ) -> None:
        self.tool_runner = tool_runner
        self.verifier_fn = verifier_fn or verifier.verify_tool_outcome
        self.approval_fn = approval_fn

    def _propagate_blocked_dependents(self, plan: Plan, failed_id: str) -> None:
        blocked = {failed_id}
        changed = True
        while changed:
            changed = False
            for s in plan.steps:
                if s.state == "pending" and any(dep in blocked for dep in s.dependencies):
                    s.state = "skipped"
                    s.error = f"Skipped because dependency failed: {failed_id}"
                    blocked.add(s.id)
                    changed = True

    def execute_plan(self, plan: Plan, *, require_verification: bool = True) -> dict[str, Any]:
        valid, err = plan.validate_dag()
        if not valid:
            plan.status = "failed"
            plan.checkpoint()
            return {"ok": False, "error": err, "plan": plan.to_dict()}

        # Resume any paused/interrupted steps cleanly without re-running completed ones
        if plan.status in {"paused", "interrupted", "planned"}:
            plan.mark_resumed()
        else:
            plan.status = "running"
            plan.checkpoint()

        step_results: list[dict[str, Any]] = []

        while True:
            if safety.is_aborted(plan.job_id):
                return {"ok": False, "status": "cancelled", "plan": plan.mark_cancelled(), "error": "Execution cancelled."}

            if safety.is_paused(plan.job_id):
                plan.mark_paused()
                aborted_while_paused = safety.wait_while_paused(plan.job_id)
                if aborted_while_paused:
                    return {"ok": False, "status": "cancelled", "plan": plan.mark_cancelled(), "error": "Execution cancelled while paused."}
                plan.mark_resumed()

            ready = plan.ready_steps()
            if not ready:
                break

            for step in ready:
                if safety.is_aborted(plan.job_id):
                    return {"ok": False, "status": "cancelled", "plan": plan.mark_cancelled(), "error": "Cancelled"}
                if safety.is_paused(plan.job_id):
                    plan.mark_paused()
                    if safety.wait_while_paused(plan.job_id):
                        return {"ok": False, "status": "cancelled", "plan": plan.mark_cancelled(), "error": "Cancelled"}
                    plan.mark_resumed()

                tname = step.tool_name or (step.required_tools[0] if step.required_tools else "")
                targs = dict(step.tool_args or {})

                # Enforce safety & approval gates at every step — NEVER treat a plan as authorization
                if tname:
                    decision, reason = safety.assess_tool_call(tname, targs)
                    if decision == "block":
                        step.state = "failed"
                        step.error = reason
                        self._propagate_blocked_dependents(plan, step.id)
                        plan.status = "failed"
                        plan.checkpoint(step.id)
                        return {"ok": False, "status": "blocked", "error": reason, "plan": plan.to_dict()}
                    if decision == "require_approval":
                        app = self.approval_fn(step, reason) if self.approval_fn else storage.create_approval(
                            tool_name=tname,
                            args=targs,
                            reason=reason,
                            job_id=plan.job_id,
                        )
                        step.state = "waiting_approval"
                        step.error = reason
                        plan.status = "waiting_approval"
                        plan.checkpoint(step.id)
                        return {
                            "ok": False,
                            "status": "waiting_approval",
                            "approval": app,
                            "error": reason,
                            "plan": plan.to_dict(),
                        }

                step.state = "running"
                plan.checkpoint(step.id)

                max_att = 1 + max(0, int(step.max_retries))
                exec_res: dict[str, Any] = {}
                exec_err = ""
                for attempt in range(max_att):
                    if attempt > 0:
                        step.retry_count = attempt
                        plan.checkpoint(step.id)
                    try:
                        raw = self.tool_runner(tname, targs) if tname else {"ok": True}
                        exec_res = raw if isinstance(raw, dict) else {"ok": True, "output": raw}
                        if exec_res.get("ok", True) is False:
                            msg = str(exec_res.get("error") or "Tool returned ok=False")
                            if attempt < max_att - 1 and is_transient_error(msg):
                                time.sleep(0.05)
                                continue
                            exec_err = msg
                        else:
                            exec_err = ""
                        break
                    except Exception as exc:
                        exec_err = str(exc)
                        if attempt < max_att - 1 and is_transient_error(exc):
                            time.sleep(0.05)
                            continue
                        break

                if exec_err:
                    step.state = "failed"
                    step.error = exec_err[:240]
                    self._propagate_blocked_dependents(plan, step.id)
                    plan.status = "failed"
                    plan.checkpoint(step.id)
                    return {"ok": False, "status": "failed", "failed_step": step.id, "error": exec_err, "plan": plan.to_dict()}

                ver = self.verifier_fn(tname, targs, exec_res) if tname else {"verified": True, "evidence": "No-op step"}
                step.verification_result = ver
                if require_verification and not bool(ver.get("verified", False)):
                    fail_msg = str(ver.get("evidence") or f"Postcondition verification failed for {tname}")
                    step.state = "failed"
                    step.error = fail_msg[:240]
                    self._propagate_blocked_dependents(plan, step.id)
                    plan.status = "failed"
                    plan.checkpoint(step.id)
                    return {
                        "ok": False,
                        "status": "failed",
                        "failed_step": step.id,
                        "error": fail_msg,
                        "plan": plan.to_dict(),
                    }

                step.state = "completed"
                step.error = ""
                plan.checkpoint(step.id)
                step_results.append({"step_id": step.id, "tool": tname, "result": exec_res, "verification": ver})

        unfinished = [s for s in plan.steps if s.state not in {"completed", "skipped"}]
        if unfinished:
            plan.status = "failed"
            plan.checkpoint()
            return {
                "ok": False,
                "status": "failed",
                "error": f"Unresolved steps remain: {[s.id for s in unfinished]}",
                "plan": plan.to_dict(),
                "step_results": step_results,
            }

        plan.status = "completed"
        plan.checkpoint()
        return {"ok": True, "status": "completed", "plan": plan.to_dict(), "step_results": step_results}


def recover_and_resume_plan(
    plan_id: str,
    tool_runner: Callable[[str, dict[str, Any]], dict[str, Any]],
    *,
    require_verification: bool = True,
) -> dict[str, Any]:
    """Load an interrupted/paused plan checkpoint from SQLite and resume remaining steps safely."""
    rec = storage.get_plan_by_id(plan_id)
    if not rec:
        return {"ok": False, "error": f"Plan '{plan_id}' not found."}
    plan = Plan.from_dict(rec)
    if plan.status not in {"interrupted", "paused", "planned"}:
        return {"ok": False, "error": f"Plan '{plan_id}' is '{plan.status}', not recoverable.", "plan": plan.to_dict()}
    if plan.job_id:
        safety.resume_job(plan.job_id)
    executor = AutonomousPlanExecutor(tool_runner)
    return executor.execute_plan(plan, require_verification=require_verification)


def build_initial_plan(
    *,
    prompt: str,
    intent: str,
    privacy_level: str,
    job_id: str,
    selected_tools: list[Any] | None = None,
    fast_path: bool = False,
) -> Plan:
    """Build a structured Plan adapted to prompt complexity (short-circuit for simple requests)."""
    pid = f"plan_{uuid.uuid4().hex[:10]}"
    tool_names = [getattr(t, "__name__", str(t)) for t in (selected_tools or [])][:6]

    if fast_path or intent == "simple":
        steps = [
            PlanStep(
                id="s_respond",
                description="Execute fast-path or direct conversational response",
                dependencies=[],
                required_tools=tool_names[:2],
                timeout_sec=15,
                max_retries=0,
                precondition="none",
                postcondition="response_ready",
            )
        ]
    else:
        steps = [
            PlanStep(
                id="s_prepare",
                description=f"Evaluate context, privacy ({privacy_level}), and select tools for '{intent}'",
                dependencies=[],
                required_tools=[],
                state="completed",
                timeout_sec=5,
                max_retries=0,
                precondition="input_nonempty",
                postcondition="context_and_policy_ready",
                verification_result={"verified": True, "evidence": f"intent={intent}, privacy={privacy_level}"},
            ),
            PlanStep(
                id="s_respond",
                description="Verify tool outcomes and synthesize final grounded response",
                dependencies=["s_prepare"],
                required_tools=tool_names,
                state="pending",
                timeout_sec=60,
                max_retries=1,
                precondition="all_tool_dependencies_resolved",
                postcondition="verified_response_delivered",
            ),
        ]

    plan = Plan(
        plan_id=pid,
        job_id=job_id,
        goal=prompt.strip()[:240],
        intent=intent,
        privacy_level=privacy_level,
        steps=steps,
        status="running",
        checkpoint_step_id="s_prepare" if not (fast_path or intent == "simple") else "s_respond",
    )
    plan.checkpoint()
    return plan
