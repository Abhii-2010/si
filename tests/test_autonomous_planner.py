import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import server
from si_core import planner, safety, storage


class AutonomousPlannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = storage.DB_PATH
        storage.DB_PATH = Path(self.tmp.name) / "test_si.db"
        storage.init_db()
        safety.EMERGENCY_STOP_EVENT.clear()

    def tearDown(self):
        safety.EMERGENCY_STOP_EVENT.clear()
        storage.DB_PATH = self.old_db
        self.tmp.cleanup()

    def test_dependency_scheduling_transient_retry_and_postcondition_failure_halt(self):
        calls = []

        def runner(tool_name, args):
            calls.append((tool_name, args))
            if tool_name == "flaky_tool" and calls.count(("flaky_tool", args)) == 1:
                raise TimeoutError("Transient timeout waiting on app")
            if tool_name == "bad_verify_tool":
                return {"ok": True, "fake": True}
            return {"ok": True}

        def verifier_fn(tool_name, _args, _res):
            if tool_name == "bad_verify_tool":
                return {"verified": False, "evidence": "Expected output file missing"}
            return {"verified": True, "evidence": f"{tool_name} confirmed"}

        # 1) Dependency order + transient retry succeeds
        p_ok = planner.Plan(
            plan_id="plan_dag_ok",
            job_id="job_dag_ok",
            goal="Sequential dependency test",
            intent="coding",
            steps=[
                planner.PlanStep(id="s1", description="Flaky step", tool_name="flaky_tool", max_retries=1),
                planner.PlanStep(id="s2", description="Dependent step", dependencies=["s1"], tool_name="fs_list"),
            ],
        )
        ex = planner.AutonomousPlanExecutor(runner, verifier_fn=verifier_fn)
        res_ok = ex.execute_plan(p_ok)
        self.assertTrue(res_ok["ok"])
        self.assertEqual([c[0] for c in calls], ["flaky_tool", "flaky_tool", "fs_list"])
        self.assertEqual([s.state for s in p_ok.steps], ["completed", "completed"])

        # 2) Postcondition failure stops and marks dependent step skipped (never silently continues)
        calls.clear()
        p_fail = planner.Plan(
            plan_id="plan_post_fail",
            job_id="job_post_fail",
            goal="Postcondition halt test",
            intent="coding",
            steps=[
                planner.PlanStep(id="s1", description="Unverified write", tool_name="bad_verify_tool", max_retries=0),
                planner.PlanStep(id="s2", description="Downstream work", dependencies=["s1"], tool_name="fs_list"),
            ],
        )
        res_fail = ex.execute_plan(p_fail)
        self.assertFalse(res_fail["ok"])
        self.assertEqual(res_fail["failed_step"], "s1")
        self.assertEqual(p_fail.get_step("s1").state, "failed")
        self.assertEqual(p_fail.get_step("s2").state, "skipped")
        self.assertNotIn("fs_list", [c[0] for c in calls])

    def test_approval_boundary_enforced_per_step_never_bypassed_by_plan(self):
        safety.set_pc_control_armed(True)
        safety.set_full_approval(True)
        executed = []

        def runner(tool_name, _args):
            executed.append(tool_name)
            return {"ok": True}

        plan = planner.Plan(
            plan_id="plan_app_gate",
            job_id="job_app_gate",
            goal="Delete temporary test file safely",
            intent="files",
            steps=[
                planner.PlanStep(id="s_del", description="Delete path", tool_name="fs_delete", tool_args={"path": "C:/temp/x.txt"}),
                planner.PlanStep(id="s_after", description="Report", dependencies=["s_del"], tool_name="fs_list"),
            ],
        )
        ex = planner.AutonomousPlanExecutor(runner, verifier_fn=lambda *_: {"verified": True, "evidence": "ok"})
        res = ex.execute_plan(plan)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "waiting_approval")
        self.assertEqual(executed, [])
        self.assertEqual(plan.get_step("s_del").state, "waiting_approval")

    def test_pause_resume_cancel_and_interrupted_recovery(self):
        safety.set_pc_control_armed(True)
        ran = []

        def runner(tool_name, args):
            ran.append((tool_name, args.get("step")))
            if args.get("step") == 1:
                # Pause mid-plan right after step 1 completes
                safety.pause_job("job_pr")
            return {"ok": True}

        plan = planner.Plan(
            plan_id="plan_pr",
            job_id="job_pr",
            goal="Pause and resume test",
            intent="general",
            steps=[
                planner.PlanStep(id="s1", description="Step 1", tool_name="fs_list", tool_args={"step": 1}),
                planner.PlanStep(id="s2", description="Step 2", dependencies=["s1"], tool_name="fs_list", tool_args={"step": 2}),
            ],
        )
        ex = planner.AutonomousPlanExecutor(runner, verifier_fn=lambda *_: {"verified": True, "evidence": "ok"})
        out_box = {}

        def _bg():
            out_box["res"] = ex.execute_plan(plan)

        t = threading.Thread(target=_bg, daemon=True)
        t.start()
        # Wait until paused after step 1
        deadline = time.time() + 3.0
        while time.time() < deadline and not safety.is_paused("job_pr"):
            time.sleep(0.05)
        self.assertTrue(safety.is_paused("job_pr"))
        safety.resume_job("job_pr")
        t.join(timeout=3.0)
        self.assertTrue(out_box["res"]["ok"])
        self.assertEqual(ran, [("fs_list", 1), ("fs_list", 2)])

        # Test interrupted recovery: simulates server restart after s1 completed & s2 was interrupted
        p_int = planner.Plan(
            plan_id="plan_int_rec",
            job_id="job_int_rec",
            goal="Recover interrupted plan",
            intent="general",
            status="running",
            steps=[
                planner.PlanStep(id="s1", description="Already finished", state="completed", tool_name="fs_list", tool_args={"step": 1}),
                planner.PlanStep(id="s2", description="Interrupted step", dependencies=["s1"], state="running", tool_name="fs_list", tool_args={"step": 2}),
            ],
        )
        p_int.checkpoint("s2")
        storage.reconcile_interrupted_jobs()
        rec_before = storage.get_plan_by_id("plan_int_rec")
        self.assertEqual(rec_before["status"], "interrupted")

        ran.clear()
        res_rec = planner.recover_and_resume_plan("plan_int_rec", runner)
        # Note: verifier runs default verify_tool_outcome for fs_list which returns ok=True -> verified=True
        self.assertTrue(res_rec["ok"], msg=res_rec)
        # Crucially s1 must NOT be re-executed on recovery; only s2 runs!
        self.assertEqual(ran, [("fs_list", 2)])

        # Test API plan pause/resume/cancel endpoints
        client = TestClient(server.app)
        tok = server.get_local_api_token()
        headers = {"Origin": "http://localhost:8000", "X-SI-Token": tok}
        p_api = planner.Plan(
            plan_id="plan_api_ctl",
            job_id="job_api_ctl",
            goal="API control test",
            intent="general",
            status="running",
            steps=[planner.PlanStep(id="s1", description="Work", state="running")],
        )
        p_api.checkpoint("s1")
        r_pause = client.post("/api/plans/plan_api_ctl/pause", headers=headers)
        self.assertEqual(r_pause.status_code, 200)
        self.assertEqual(r_pause.json()["status"], "paused")
        r_res = client.post("/api/plans/plan_api_ctl/resume", headers=headers)
        self.assertEqual(r_res.status_code, 200)
        self.assertEqual(r_res.json()["status"], "running")
        r_can = client.post("/api/plans/plan_api_ctl/cancel", headers=headers)
        self.assertEqual(r_can.status_code, 200)
        self.assertEqual(r_can.json()["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
