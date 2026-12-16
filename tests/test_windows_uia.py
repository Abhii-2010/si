import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from si_core import safety, storage, verifier, windows_uia


class _FakeCollection:
    def __init__(self, items):
        self._items = list(items)

    @property
    def Length(self):
        return len(self._items)

    def GetElement(self, idx):
        return self._items[idx]


class _FakeRect:
    def __init__(self, left=10, top=20, right=110, bottom=50):
        self.left = left
        self.top = top
        self.right = right
        self.bottom = bottom


class _FakePattern:
    def __init__(self, element, kind):
        self._el = element
        self._kind = kind

    def QueryInterface(self, _iface):
        return self

    def Invoke(self):
        self._el.invoked += 1
        self._el._client.focused = self._el
        self._el._client.fg_title = f"{self._el.CurrentName} Dialog"

    def SetValue(self, val):
        self._el._value = val

    @property
    def CurrentValue(self):
        return self._el._value

    @property
    def CurrentIsReadOnly(self):
        return False

    def Toggle(self):
        self._el._toggle_state = 1 - self._el._toggle_state

    @property
    def CurrentToggleState(self):
        return self._el._toggle_state


class _FakeElement:
    def __init__(
        self,
        name,
        ctrl_id,
        automation_id="",
        *,
        is_password=False,
        children=None,
        value="",
        can_invoke=False,
        can_value=False,
        can_toggle=False,
        client=None,
    ):
        self.CurrentName = name
        self.CurrentControlType = ctrl_id
        self.CurrentAutomationId = automation_id
        self.CurrentClassName = "FakeClass"
        self.CurrentIsEnabled = True
        self.CurrentIsOffscreen = False
        self.CurrentIsPassword = is_password
        self.CurrentBoundingRectangle = _FakeRect()
        self._children = list(children or [])
        self._value = value
        self._can_invoke = can_invoke
        self._can_value = can_value
        self._can_toggle = can_toggle
        self._toggle_state = 0
        self.invoked = 0
        self._client = client

    def FindAll(self, _scope, _cond):
        return _FakeCollection(self._children)

    def GetCurrentPattern(self, pid):
        if pid == 10000 and self._can_invoke:
            return _FakePattern(self, "invoke")
        if pid == 10002 and self._can_value:
            return _FakePattern(self, "value")
        if pid == 10015 and self._can_toggle:
            return _FakePattern(self, "toggle")
        return None

    def SetFocus(self):
        if self._client:
            self._client.focused = self


class _FakeUIAClient:
    def __init__(self, root_el):
        self._root = root_el
        self.focused = root_el
        self.fg_title = "Sample App"

    def GetRootElement(self):
        return self._root

    def CreateTrueCondition(self):
        return object()

    def ElementFromHandle(self, _hwnd):
        return self._root._children[0] if self._root._children else self._root

    def GetFocusedElement(self):
        return self.focused


_FAKE_UIA_MOD = SimpleNamespace(
    TreeScope_Children=2,
    UIA_InvokePatternId=10000,
    UIA_ValuePatternId=10002,
    UIA_TogglePatternId=10015,
    IUIAutomationInvokePattern=object,
    IUIAutomationValuePattern=object,
    IUIAutomationTogglePattern=object,
)


class WindowsUIATests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = storage.DB_PATH
        storage.DB_PATH = Path(self.tmp.name) / "test_si.db"
        storage.init_db()

    def tearDown(self):
        storage.DB_PATH = self.old_db
        self.tmp.cleanup()

    def test_uia_discovery_password_redaction_and_action_verification(self):
        root = _FakeElement("Desktop 1", 50033)
        client = _FakeUIAClient(root)
        btn = _FakeElement("Save Project", 50000, "btn_save", can_invoke=True, client=client)
        edit = _FakeElement("Search Box", 50004, "search_input", can_value=True, value="old", client=client)
        pwd = _FakeElement("API Secret", 50004, "secret_box", is_password=True, can_value=True, value="topsecret123", client=client)
        app_win = _FakeElement("Sample App", 50032, children=[btn, edit, pwd], client=client)
        root._children = [app_win]
        client.focused = app_win

        with patch("si_core.windows_uia._get_uia_client", return_value=(client, _FAKE_UIA_MOD)):
            tree = windows_uia.inspect_ui_tree(window_title="Sample App", max_depth=3)
            self.assertTrue(tree["ok"])
            names = [e["name"] for e in tree["elements"]]
            self.assertIn("Save Project", names)
            pwd_el = next(e for e in tree["elements"] if e["automation_id"] == "secret_box")
            self.assertEqual(pwd_el["value"], "[REDACTED_PASSWORD]")

            found = windows_uia.find_ui_element(window_title="Sample App", automation_id="btn_save")
            self.assertTrue(found["ok"])
            self.assertEqual(found["matches"][0]["name"], "Save Project")

            typed = windows_uia.uia_action(
                "set_value",
                window_title="Sample App",
                automation_id="search_input",
                text="phase 2",
            )
            self.assertTrue(typed["ok"])
            self.assertEqual(typed["method"], "uia_value_pattern")
            self.assertTrue(typed["state_changed"])
            self.assertIn("value_updated", typed["changes"])

            v = verifier.verify_tool_outcome("uia_action", {"automation_id": "search_input"}, typed)
            self.assertTrue(v["verified"])

            blocked_pwd = windows_uia.uia_action(
                "type",
                window_title="Sample App",
                automation_id="secret_box",
                text="hack",
            )
            self.assertFalse(blocked_pwd["ok"])
            self.assertEqual(blocked_pwd["method"], "blocked_password_field")

    def test_uia_bounded_retry_recovers_from_transient_error(self):
        root = _FakeElement("Desktop 1", 50033)
        client = _FakeUIAClient(root)
        btn = _FakeElement("Continue", 50000, "btn_continue", can_invoke=True, client=client)
        win = _FakeElement("Wizard", 50032, children=[btn], client=client)
        root._children = [win]

        calls = {"n": 0}

        def _flaky_client():
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Transient COM stale element")
            return client, _FAKE_UIA_MOD

        with patch("si_core.windows_uia._get_uia_client", side_effect=_flaky_client):
            res = windows_uia.uia_action("click", window_title="Wizard", name="Continue", max_retries=2)
            self.assertTrue(res["ok"])
            self.assertEqual(res["attempts"], 2)
            self.assertEqual(btn.invoked, 1)

    def test_install_app_winget_requires_approval_even_when_full_approval_enabled(self):
        safety.set_pc_control_armed(True)
        safety.set_full_approval(True)
        decision, reason = safety.assess_tool_call("install_app_winget", {"package_id_or_name": "Microsoft.VisualStudioCode"})
        self.assertEqual(decision, "require_approval")
        self.assertIn("winget", reason.lower())


if __name__ == "__main__":
    unittest.main()
