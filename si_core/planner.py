"""Typed Structured Task Planner (Plan / PlanStep) with checkpoints, retries, and cancellation."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from si_core import storage


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class PlanStep:
    id: str
    description: str
    dependencies: list[str] = field(default_factory=list)
    required_tools: list[str] = field(default_factory=list)
    state: str = "pending"  # pending | running | completed | failed | skipped | cancelled | waiting_approval
    timeout_sec: int = 60
    max_retries: int = 1
    retry_count: int = 0
    precondition: str = "none"
    postcondition: str = "tool_ok_true"
    verification_result: dict[str, Any] | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Plan:
    plan_id: str
    job_id: str
    goal: str
    intent: str
    privacy_level: str = "normal"
    steps: list[PlanStep] = field(default_factory=list)
    status: str = "planned"  # planned | running | completed | failed | cancelled | waiting_approval | interrupted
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
    ) -> PlanStep:
        step = self.get_step(step_id)
        if step is None:
            step = PlanStep(
                id=step_id,
                description=description[:180],
                dependencies=list(dependencies or []),
                required_tools=[tool_name] if tool_name else [],
                state=state,
                precondition="pc_control_armed_and_policy_allowed",
                postcondition=f"verified:{tool_name}" if tool_name else "response_nonempty",
                verification_result=verification_result,
                error=error[:240] if error else "",
            )
            # Keep final synthesis step dependent on dynamically executed tool steps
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

    def mark_cancelled(self) -> dict[str, Any]:
        self.status = "cancelled"
        for s in self.steps:
            if s.state in {"pending", "running"}:
                s.state = "cancelled"
        return self.checkpoint()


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
