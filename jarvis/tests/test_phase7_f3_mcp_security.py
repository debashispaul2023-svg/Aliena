"""F3 regression: MCP authorization and allow-list enforcement."""
from __future__ import annotations

import pytest

from jarvis.adapt.approval_center import ApprovalCenter
from jarvis.adapt.mcp_bridge import MCPBridge
from jarvis.adapt.mcp_catalog import MCPConfig
from jarvis.adapt.mcp_runtime import MCPRuntime


def test_unlisted_tool_rejected_inside_runtime():
    rt = MCPRuntime(MCPConfig("local", enabled=True))
    try:
        assert rt.start_local()["status"] == "CONNECTED"
        out = rt.call("rm_everything")
        assert out["status"] == "NOT_ALLOWLISTED"
    finally:
        rt.stop()


def test_direct_approved_write_is_not_enough():
    rt = MCPRuntime(MCPConfig("local", enabled=True))
    try:
        assert rt.start_local()["status"] == "CONNECTED"
        out = rt.call("write_note", {"text": "x"}, approved=True)
        assert out["status"] == "APPROVAL_REQUIRED"
    finally:
        rt.stop()


def test_bridge_approval_enables_write():
    bridge = MCPBridge()
    try:
        assert bridge.connect_local()["status"] == "CONNECTED"
        denied = bridge.run_task("write note", {"text": "x"})
        assert denied["status"] == "APPROVAL_REQUIRED"
        ok = bridge.run_task("write note", {"text": "x"}, approved=True)
        assert ok["status"] == "EXECUTED"
    finally:
        bridge.close()


def test_start_local_requires_approval_when_center_supplied():
    center = ApprovalCenter()
    rt = MCPRuntime(MCPConfig("local", enabled=True), approvals=center)
    assert rt.start_local()["status"] == "APPROVAL_REQUIRED"
    key = center.request("mcp.connect_local", "local")
    center.decide(key, True)
    try:
        assert rt.start_local(approval_key=key)["status"] == "CONNECTED"
    finally:
        rt.stop()


def test_external_server_still_blocked():
    rt = MCPRuntime(MCPConfig("github", enabled=True))
    assert rt.start_local()["status"] == "BLOCKED"
    assert rt.connected is False
