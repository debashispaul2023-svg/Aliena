"""F4 regression: caller-approved flag cannot authorize desktop actions."""
from __future__ import annotations

from jarvis.desktop.automation import DesktopAction, DesktopAutomation
from jarvis.desktop.controller import build_test_controller
from jarvis.desktop.engine import DesktopAutomationEngine


def _facade():
    engine = DesktopAutomationEngine(controller=build_test_controller())
    return engine, DesktopAutomation(engine)


def test_approved_flag_alone_is_denied():
    engine, facade = _facade()
    out = facade.run(DesktopAction("click", approved=True, params={"x": 1, "y": 2}))
    assert out["ok"] is False
    assert out["status"] == "PERMISSION_DENIED"
    assert out["executed"] is False


def test_approved_flag_does_not_approve():
    engine, facade = _facade()
    engine.grant("click")
    out = facade.run(DesktopAction("click", approved=True, params={"x": 1, "y": 2}))
    assert out["status"] == "APPROVAL_REQUIRED"
    assert out["executed"] is False


def test_central_approval_is_authoritative():
    engine, facade = _facade()
    engine.grant("click")
    engine.approve("click")
    out = facade.run(DesktopAction("click", approved=False, params={"x": 1, "y": 2}))
    assert out["status"] == "MOCK_OK"
    assert out["executed"] is False  # mock adapter, not real execution


def test_default_engine_still_fails_closed():
    facade = DesktopAutomation()
    out = facade.run(DesktopAction("click", approved=True, params={"x": 1, "y": 2}))
    assert out["ok"] is False
    assert out["status"] in {"PERMISSION_DENIED", "APPROVAL_REQUIRED", "UNSUPPORTED"}
    assert out["executed"] is False
