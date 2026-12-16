"""Windows UI Automation (UIAutomationCore COM) inspection and semantic interaction layer.

Uses native ``comtypes`` + ``UIAutomationCore.dll`` when available on Windows 11, with
clean isolation so optional COM interfaces can be mocked cleanly in headless tests.
"""

from __future__ import annotations

import contextlib
import ctypes
import time
from collections import deque
from typing import Any, Iterator

try:
    import pyautogui  # type: ignore
except Exception:  # pragma: no cover - headless environments
    pyautogui = None

try:
    import pyperclip  # type: ignore
except Exception:  # pragma: no cover
    pyperclip = None

CONTROL_TYPE_NAMES: dict[int, str] = {
    50000: "Button",
    50001: "Calendar",
    50002: "CheckBox",
    50003: "ComboBox",
    50004: "Edit",
    50005: "Hyperlink",
    50006: "Image",
    50007: "ListItem",
    50008: "List",
    50009: "Menu",
    50010: "MenuBar",
    50011: "MenuItem",
    50012: "ProgressBar",
    50013: "RadioButton",
    50014: "ScrollBar",
    50015: "Slider",
    50016: "Spinner",
    50017: "StatusBar",
    50018: "Tab",
    50019: "TabItem",
    50020: "Text",
    50021: "ToolBar",
    50022: "ToolTip",
    50023: "Tree",
    50024: "TreeItem",
    50025: "Custom",
    50026: "Group",
    50027: "Thumb",
    50028: "DataGrid",
    50029: "DataItem",
    50030: "Document",
    50031: "SplitButton",
    50032: "Window",
    50033: "Pane",
    50034: "Header",
    50035: "HeaderItem",
    50036: "Table",
    50037: "TitleBar",
    50038: "Separator",
}


class UIAUnavailableError(RuntimeError):
    """Raised when Windows UIAutomation COM interfaces cannot be loaded."""


@contextlib.contextmanager
def _com_apartment() -> Iterator[None]:
    """Ensure COM is initialized on worker threads and cleaned up safely."""
    coinit_ok = False
    try:
        import comtypes  # type: ignore

        comtypes.CoInitialize()
        coinit_ok = True
    except Exception:
        pass
    try:
        yield
    finally:
        if coinit_ok:
            try:
                import comtypes  # type: ignore

                comtypes.CoUninitialize()
            except Exception:
                pass


def _get_uia_client() -> tuple[Any, Any]:
    """Load generated ``UIAutomationClient`` module and instantiate ``IUIAutomation``."""
    try:
        import comtypes.client  # type: ignore

        comtypes.client.GetModule("UIAutomationCore.dll")
        import comtypes.gen.UIAutomationClient as uia_mod  # type: ignore

        client = comtypes.client.CreateObject(uia_mod.CUIAutomation, interface=uia_mod.IUIAutomation)
        return client, uia_mod
    except Exception as exc:
        raise UIAUnavailableError(f"Windows UI Automation unavailable: {exc}") from exc


def _safe_prop(fn: Any, default: Any = "") -> Any:
    try:
        val = fn()
        return default if val is None else val
    except Exception:
        return default


def _rect_to_dict(rect: Any) -> dict[str, int]:
    try:
        left = int(rect.left)
        top = int(rect.top)
        right = int(rect.right)
        bottom = int(rect.bottom)
        width = max(0, right - left)
        height = max(0, bottom - top)
        return {
            "left": left,
            "top": top,
            "width": width,
            "height": height,
            "cx": left + width // 2 if width > 0 else left,
            "cy": top + height // 2 if height > 0 else top,
        }
    except Exception:
        return {"left": 0, "top": 0, "width": 0, "height": 0, "cx": 0, "cy": 0}


def _read_value_preview(el: Any, uia_mod: Any, is_password: bool) -> tuple[bool, str]:
    if is_password:
        return True, "[REDACTED_PASSWORD]"
    try:
        pat_ptr = el.GetCurrentPattern(uia_mod.UIA_ValuePatternId)
        if not pat_ptr:
            return False, ""
        val_pat = pat_ptr.QueryInterface(uia_mod.IUIAutomationValuePattern)
        return True, str(val_pat.CurrentValue or "")[:120]
    except Exception:
        return False, ""


def _has_pattern(el: Any, pattern_id: Any) -> bool:
    try:
        return bool(el.GetCurrentPattern(pattern_id))
    except Exception:
        return False


def _serialize_element(el: Any, uia_mod: Any, depth: int = 0) -> dict[str, Any]:
    ctrl_id = _safe_prop(lambda: int(el.CurrentControlType), 0)
    is_pwd = bool(_safe_prop(lambda: el.CurrentIsPassword, False))
    rect = _rect_to_dict(_safe_prop(lambda: el.CurrentBoundingRectangle, None))
    can_set_value, value_preview = _read_value_preview(el, uia_mod, is_pwd)
    return {
        "name": str(_safe_prop(lambda: el.CurrentName, ""))[:140],
        "automation_id": str(_safe_prop(lambda: el.CurrentAutomationId, ""))[:100],
        "control_type": CONTROL_TYPE_NAMES.get(ctrl_id, f"Control({ctrl_id})"),
        "control_type_id": ctrl_id,
        "class_name": str(_safe_prop(lambda: el.CurrentClassName, ""))[:80],
        "enabled": bool(_safe_prop(lambda: el.CurrentIsEnabled, True)),
        "offscreen": bool(_safe_prop(lambda: el.CurrentIsOffscreen, False)),
        "is_password": is_pwd,
        "bounds": {
            "left": rect["left"],
            "top": rect["top"],
            "width": rect["width"],
            "height": rect["height"],
        },
        "center": {"x": rect["cx"], "y": rect["cy"]},
        "can_invoke": _has_pattern(el, uia_mod.UIA_InvokePatternId),
        "can_set_value": can_set_value,
        "can_toggle": _has_pattern(el, uia_mod.UIA_TogglePatternId),
        "value": value_preview,
        "depth": depth,
    }


def _find_target_window(client: Any, uia_mod: Any, window_title: str = "") -> tuple[Any, str]:
    """Locate target window element by substring match or current foreground window."""
    q = (window_title or "").strip().lower()
    root = client.GetRootElement()
    if q:
        true_cond = client.CreateTrueCondition()
        children = root.FindAll(uia_mod.TreeScope_Children, true_cond)
        count = int(children.Length) if children else 0
        for i in range(count):
            win = children.GetElement(i)
            title = str(_safe_prop(lambda w=win: w.CurrentName, ""))
            if q in title.lower():
                return win, title
        raise LookupError(f"No UI window matching '{window_title}' found.")

    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if hwnd:
            fg = client.ElementFromHandle(hwnd)
            if fg:
                return fg, str(_safe_prop(lambda: fg.CurrentName, ""))
    except Exception:
        pass

    focused = _safe_prop(lambda: client.GetFocusedElement(), None)
    if focused:
        return focused, str(_safe_prop(lambda: focused.CurrentName, ""))
    return root, str(_safe_prop(lambda: root.CurrentName, "Desktop"))


def _walk_uia_bfs(
    client: Any,
    uia_mod: Any,
    start_el: Any,
    *,
    max_depth: int,
    max_elements: int,
    deadline: float,
) -> list[tuple[Any, dict[str, Any]]]:
    """Traverse UIAutomation elements breadth-first with depth, count, and time bounds."""
    true_cond = client.CreateTrueCondition()
    visited: list[tuple[Any, dict[str, Any]]] = []
    queue: deque[tuple[Any, int]] = deque([(start_el, 0)])

    while queue and len(visited) < max_elements and time.monotonic() < deadline:
        el, depth = queue.popleft()
        meta = _serialize_element(el, uia_mod, depth=depth)
        visited.append((el, meta))
        if depth >= max_depth:
            continue
        try:
            children = el.FindAll(uia_mod.TreeScope_Children, true_cond)
            count = int(children.Length) if children else 0
            for i in range(min(count, max_elements)):
                if len(visited) + len(queue) >= max_elements:
                    break
                queue.append((children.GetElement(i), depth + 1))
        except Exception:
            continue
    return visited


def inspect_ui_tree(
    window_title: str = "",
    max_depth: int = 3,
    max_elements: int = 60,
    timeout_sec: float = 4.0,
) -> dict[str, Any]:
    """Inspect Windows accessibility tree cleanly and return semantic UI elements."""
    depth_lim = max(1, min(int(max_depth), 5))
    elem_lim = max(5, min(int(max_elements), 120))
    deadline = time.monotonic() + max(1.0, min(float(timeout_sec), 10.0))

    try:
        with _com_apartment():
            client, uia_mod = _get_uia_client()
            target_el, resolved_title = _find_target_window(client, uia_mod, window_title)
            nodes = _walk_uia_bfs(
                client,
                uia_mod,
                target_el,
                max_depth=depth_lim,
                max_elements=elem_lim,
                deadline=deadline,
            )
            elements = [meta for _, meta in nodes]
            return {
                "ok": True,
                "window_title": resolved_title,
                "element_count": len(elements),
                "elements": elements,
                "truncated": len(elements) >= elem_lim or time.monotonic() >= deadline,
            }
    except LookupError as exc:
        return {"ok": False, "error": str(exc), "elements": []}
    except UIAUnavailableError as exc:
        return {"ok": False, "error": str(exc), "elements": []}
    except Exception as exc:
        return {"ok": False, "error": f"UI inspection failed: {exc}", "elements": []}


def _score_element(
    meta: dict[str, Any],
    *,
    name: str,
    automation_id: str,
    control_type: str,
) -> int:
    score = 0
    el_name = (meta.get("name") or "").lower()
    el_aid = (meta.get("automation_id") or "").lower()
    el_type = (meta.get("control_type") or "").lower()

    if automation_id:
        aid_q = automation_id.strip().lower()
        if el_aid == aid_q:
            score += 100
        elif aid_q in el_aid:
            score += 60
        else:
            return 0

    if control_type:
        ct_q = control_type.strip().lower()
        if el_type == ct_q:
            score += 35
        elif ct_q in el_type:
            score += 20
        else:
            return 0

    if name:
        nq = name.strip().lower()
        if el_name == nq:
            score += 80
        elif nq in el_name:
            score += 45
        else:
            return 0

    if meta.get("enabled", True):
        score += 5
    if not meta.get("offscreen", False):
        score += 3
    return score


def find_ui_element(
    window_title: str = "",
    name: str = "",
    automation_id: str = "",
    control_type: str = "",
    max_depth: int = 4,
    timeout_sec: float = 4.0,
) -> dict[str, Any]:
    """Find UI elements matching semantic selectors without relying on fixed coordinates."""
    if not any([name.strip(), automation_id.strip(), control_type.strip()]):
        return {"ok": False, "error": "Provide at least one selector: name, automation_id, or control_type.", "matches": []}

    depth_lim = max(1, min(int(max_depth), 6))
    deadline = time.monotonic() + max(1.0, min(float(timeout_sec), 10.0))

    try:
        with _com_apartment():
            client, uia_mod = _get_uia_client()
            target_el, resolved_title = _find_target_window(client, uia_mod, window_title)
            nodes = _walk_uia_bfs(
                client,
                uia_mod,
                target_el,
                max_depth=depth_lim,
                max_elements=120,
                deadline=deadline,
            )
            scored: list[tuple[int, dict[str, Any]]] = []
            for _, meta in nodes:
                sc = _score_element(meta, name=name, automation_id=automation_id, control_type=control_type)
                if sc > 0:
                    scored.append((sc, meta))
            scored.sort(key=lambda item: item[0], reverse=True)
            matches = [m for _, m in scored[:10]]
            return {
                "ok": bool(matches),
                "window_title": resolved_title,
                "match_count": len(matches),
                "matches": matches,
                **({"error": "No matching UI element found."} if not matches else {}),
            }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "matches": []}


def _capture_state_snapshot(client: Any, el: Any, uia_mod: Any) -> dict[str, Any]:
    meta = _serialize_element(el, uia_mod, depth=0)
    fg_title = ""
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if hwnd:
            fg = client.ElementFromHandle(hwnd)
            if fg:
                fg_title = str(_safe_prop(lambda: fg.CurrentName, ""))
    except Exception:
        pass
    focused_name = ""
    try:
        foc = client.GetFocusedElement()
        if foc:
            focused_name = str(_safe_prop(lambda: foc.CurrentName, ""))
    except Exception:
        pass
    toggle_state = None
    try:
        tptr = el.GetCurrentPattern(uia_mod.UIA_TogglePatternId)
        if tptr:
            toggle_state = int(tptr.QueryInterface(uia_mod.IUIAutomationTogglePattern).CurrentToggleState)
    except Exception:
        pass
    return {
        "foreground_title": fg_title,
        "focused_name": focused_name,
        "element_name": meta["name"],
        "element_value": meta["value"],
        "toggle_state": toggle_state,
        "enabled": meta["enabled"],
        "bounds": meta["bounds"],
    }


def _execute_element_interaction(
    el: Any,
    meta: dict[str, Any],
    uia_mod: Any,
    *,
    action: str,
    text: str,
    press_enter: bool,
    scroll_amount: int,
) -> tuple[bool, str, str]:
    """Execute interaction preferring UIA patterns over coordinate mouse/keyboard fallback."""
    if not meta.get("enabled", True):
        return False, "none", f"Target element '{meta.get('name')}' is disabled."

    if action == "read":
        return True, "uia_read", f"Read element '{meta.get('name')}'."

    if action == "focus":
        try:
            el.SetFocus()
            return True, "uia_set_focus", f"Focused '{meta.get('name')}'."
        except Exception as exc:
            return False, "uia_set_focus", f"Focus failed: {exc}"

    if action == "toggle":
        try:
            tptr = el.GetCurrentPattern(uia_mod.UIA_TogglePatternId)
            if tptr:
                tpat = tptr.QueryInterface(uia_mod.IUIAutomationTogglePattern)
                tpat.Toggle()
                return True, "uia_toggle_pattern", f"Toggled '{meta.get('name')}'."
        except Exception:
            pass
        action = "click"

    if action == "click":
        try:
            iptr = el.GetCurrentPattern(uia_mod.UIA_InvokePatternId)
            if iptr:
                ipat = iptr.QueryInterface(uia_mod.IUIAutomationInvokePattern)
                ipat.Invoke()
                return True, "uia_invoke_pattern", f"Invoked '{meta.get('name')}'."
        except Exception:
            pass
        center = meta.get("center") or {}
        bounds = meta.get("bounds") or {}
        if pyautogui is not None and not meta.get("offscreen") and bounds.get("width", 0) > 0:
            try:
                _safe_prop(lambda: el.SetFocus())
                pyautogui.click(int(center["x"]), int(center["y"]))
                return True, "bounds_center_click", f"Clicked '{meta.get('name')}' at ({center['x']}, {center['y']})."
            except Exception as exc:
                return False, "bounds_center_click", f"Click fallback failed: {exc}"
        return False, "none", f"Element '{meta.get('name')}' has neither InvokePattern nor clickable bounds."

    if action in {"type", "set_value"}:
        if meta.get("is_password"):
            return False, "blocked_password_field", "Refusing automated value injection into password fields."
        try:
            vptr = el.GetCurrentPattern(uia_mod.UIA_ValuePatternId)
            if vptr:
                vpat = vptr.QueryInterface(uia_mod.IUIAutomationValuePattern)
                if not bool(_safe_prop(lambda: vpat.CurrentIsReadOnly, False)):
                    vpat.SetValue(str(text))
                    if press_enter and pyautogui is not None:
                        _safe_prop(lambda: el.SetFocus())
                        pyautogui.press("enter")
                    return True, "uia_value_pattern", f"Set value on '{meta.get('name')}'."
        except Exception:
            pass

        bounds = meta.get("bounds") or {}
        center = meta.get("center") or {}
        if pyautogui is not None and bounds.get("width", 0) > 0:
            try:
                _safe_prop(lambda: el.SetFocus())
                pyautogui.click(int(center["x"]), int(center["y"]))
                if any(ord(c) > 127 for c in text) or "\n" in text:
                    if pyperclip is not None:
                        pyperclip.copy(text)
                        pyautogui.hotkey("ctrl", "v")
                    else:
                        pyautogui.write(text.encode("ascii", "ignore").decode(), interval=0.01)
                else:
                    pyautogui.write(text, interval=0.01)
                if press_enter:
                    pyautogui.press("enter")
                return True, "focus_type_fallback", f"Focused and typed into '{meta.get('name')}'."
            except Exception as exc:
                return False, "focus_type_fallback", f"Type fallback failed: {exc}"
        return False, "none", f"Element '{meta.get('name')}' does not support SetValue or focus-type."

    if action == "scroll":
        bounds = meta.get("bounds") or {}
        center = meta.get("center") or {}
        if pyautogui is not None:
            _safe_prop(lambda: el.SetFocus())
            if bounds.get("width", 0) > 0:
                pyautogui.scroll(int(scroll_amount), x=int(center["x"]), y=int(center["y"]))
            else:
                pyautogui.scroll(int(scroll_amount))
            return True, "uia_focus_scroll", f"Scrolled {scroll_amount} on '{meta.get('name')}'."
        return False, "none", "Scrolling unavailable in headless mode."

    return False, "none", f"Unsupported UIA action: {action}"


def _diff_states(before: dict[str, Any], after: dict[str, Any], method: str, action: str) -> tuple[bool, list[str]]:
    changes: list[str] = []
    if before.get("element_value") != after.get("element_value"):
        changes.append("value_updated")
    if before.get("toggle_state") != after.get("toggle_state"):
        changes.append("toggle_state_changed")
    if before.get("focused_name") != after.get("focused_name"):
        changes.append("focus_shifted")
    if before.get("foreground_title") != after.get("foreground_title"):
        changes.append("foreground_window_changed")
    if not changes and action == "read":
        changes.append("element_read")
    # InvokePattern returns S_OK only when target control handles Invoke synchronously/asynchronously.
    if not changes and method == "uia_invoke_pattern":
        changes.append("invoke_dispatched")
    if not changes and action == "scroll":
        changes.append("scroll_dispatched")
    return bool(changes), changes


def uia_action(
    action: str,
    window_title: str = "",
    name: str = "",
    automation_id: str = "",
    control_type: str = "",
    text: str = "",
    press_enter: bool = False,
    scroll_amount: int = -300,
    max_retries: int = 2,
    timeout_sec: float = 6.0,
) -> dict[str, Any]:
    """Perform semantic Windows UI Automation action with bounded retries and state verification."""
    act = (action or "").strip().lower()
    if act not in {"click", "type", "set_value", "toggle", "focus", "scroll", "read"}:
        return {"ok": False, "error": f"Unsupported uia_action '{action}'. Use click, type, set_value, toggle, focus, scroll, or read."}
    if not any([name.strip(), automation_id.strip(), control_type.strip()]):
        return {"ok": False, "error": "Provide at least one semantic selector: name, automation_id, or control_type."}

    retries = max(0, min(int(max_retries), 3))
    deadline = time.monotonic() + max(1.5, min(float(timeout_sec), 15.0))
    last_err = ""

    for attempt in range(retries + 1):
        if time.monotonic() >= deadline:
            break
        try:
            with _com_apartment():
                client, uia_mod = _get_uia_client()
                target_win, resolved_title = _find_target_window(client, uia_mod, window_title)
                nodes = _walk_uia_bfs(
                    client,
                    uia_mod,
                    target_win,
                    max_depth=4,
                    max_elements=120,
                    deadline=deadline,
                )
                best: tuple[int, Any, dict[str, Any]] | None = None
                for el, meta in nodes:
                    sc = _score_element(meta, name=name, automation_id=automation_id, control_type=control_type)
                    if sc > 0 and (best is None or sc > best[0]):
                        best = (sc, el, meta)

                if best is None:
                    last_err = f"Element matching name='{name}', automation_id='{automation_id}', control_type='{control_type}' not found in '{resolved_title}'."
                    if attempt < retries:
                        time.sleep(0.25)
                        continue
                    return {"ok": False, "window_title": resolved_title, "attempts": attempt + 1, "error": last_err}

                _, chosen_el, chosen_meta = best
                before = _capture_state_snapshot(client, chosen_el, uia_mod)
                ok_exec, method, summary = _execute_element_interaction(
                    chosen_el,
                    chosen_meta,
                    uia_mod,
                    action=act,
                    text=text,
                    press_enter=press_enter,
                    scroll_amount=scroll_amount,
                )
                if not ok_exec:
                    return {
                        "ok": False,
                        "window_title": resolved_title,
                        "element": chosen_meta,
                        "method": method,
                        "attempts": attempt + 1,
                        "error": summary,
                    }

                time.sleep(0.18)
                after = _capture_state_snapshot(client, chosen_el, uia_mod)
                state_changed, changes = _diff_states(before, after, method, act)
                return {
                    "ok": True,
                    "action": act,
                    "window_title": resolved_title,
                    "element": chosen_meta,
                    "method": method,
                    "attempts": attempt + 1,
                    "state_changed": state_changed,
                    "changes": changes,
                    "before": before,
                    "after": after,
                    "summary": summary,
                }
        except UIAUnavailableError as exc:
            return {"ok": False, "error": str(exc), "attempts": attempt + 1}
        except Exception as exc:
            last_err = str(exc)
            if attempt < retries:
                time.sleep(0.2)
                continue
            return {"ok": False, "error": f"UIA interaction failed after {attempt + 1} attempts: {last_err}", "attempts": attempt + 1}

    return {"ok": False, "error": last_err or "UIA interaction timed out.", "attempts": retries + 1}
