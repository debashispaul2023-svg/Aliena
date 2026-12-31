"""Compatibility facade over the Feature 8 Desktop Automation Engine."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jarvis.desktop.engine import DesktopAutomationEngine


@dataclass
class DesktopAction:
    name: str
    approved: bool = False  # retained for compatibility; NOT authoritative
    params: dict[str, Any] | None = None


class DesktopAutomation:
    """Legacy-friendly wrapper. Does not claim verified desktop drivers.

    Permission and approval are enforced by DesktopAutomationEngine. A caller
    setting DesktopAction.approved=True cannot grant or approve anything; use
    engine.grant()/engine.approve() (or a real approval flow) first.
    """

    def __init__(self, engine: DesktopAutomationEngine | None = None) -> None:
        self.engine = engine or DesktopAutomationEngine()

    def available(self) -> bool:
        report = self.engine.controller.capabilities()
        return report.is_desktop

    def run(self, action: DesktopAction) -> dict[str, Any]:
        # Do not auto-grant or auto-approve. The engine's PermissionManager and
        # ApprovalManager are the only authority.
        return self.engine.run(action.name, action.params or {})
