"""MCP stdio runtime. Handshake must succeed before CONNECTED."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

from jarvis.adapt.approval_center import ApprovalCenter
from jarvis.adapt.mcp_catalog import CATALOG, MCPConfig


class MCPRuntime:
    def __init__(self, config: MCPConfig, approvals: Optional[ApprovalCenter] = None):
        self.config = config
        self.approvals = approvals
        self.proc: Optional[subprocess.Popen] = None
        self.connected = False
        self.tools: list[str] = []
        self.last_error: Optional[str] = None
        self.executed: list[str] = []
        self.authorized = False

    def _trusted_local_script(self) -> Path:
        """Return the bundled local server path only if it is trusted.

        The path is fixed by this module; a caller cannot choose it. Reject
        symlinks, non-regular files, and anything outside this package.
        """
        script = Path(__file__).with_name("local_mcp_server.py")
        if script.is_symlink():
            raise RuntimeError("local MCP server may not be a symlink")
        try:
            resolved = script.resolve(strict=True)
        except OSError as exc:
            raise RuntimeError("local MCP server script missing") from exc
        package_dir = Path(__file__).resolve().parent
        try:
            resolved.relative_to(package_dir)
        except ValueError as exc:
            raise RuntimeError("local MCP server outside package") from exc
        if not resolved.is_file():
            raise RuntimeError("local MCP server is not a regular file")
        return resolved

    def start_local(self, *, approval_key: Optional[str] = None) -> dict:
        if self.config.name != "local":
            return {"ok": False, "status": "BLOCKED", "reason": "only_local_server_in_this_runtime"}

        if self.approvals is not None:
            if not approval_key or not self.approvals.is_allowed(approval_key):
                return {
                    "ok": False,
                    "status": "APPROVAL_REQUIRED",
                    "reason": "mcp_local_start_requires_approval",
                }

        try:
            script = self._trusted_local_script()
        except RuntimeError as exc:
            self.last_error = str(exc)
            return {"ok": False, "status": "BLOCKED", "reason": self.last_error}

        self.authorized = True
        self.proc = subprocess.Popen(
            [sys.executable, str(script)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        init = self._rpc(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "jarvis", "version": "1"},
            },
        )
        if not init or "protocolVersion" not in init:
            self.last_error = "handshake_failed"
            self.stop()
            return {"ok": False, "status": "NOT_CONNECTED", "error": self.last_error}
        self._notify("notifications/initialized")
        listed = self._rpc("tools/list", {})
        self.tools = [t["name"] for t in (listed or {}).get("tools", [])]
        self.connected = True
        return {"ok": True, "status": "CONNECTED", "tools": self.tools}

    def call(
        self,
        tool: str,
        args: Optional[dict] = None,
        *,
        approved: bool = False,
    ) -> dict:
        if not self.connected:
            return {"ok": False, "status": "NOT_CONNECTED"}

        meta = CATALOG.get(self.config.name, {"allow": [], "write_tools": []})
        allowed = set(meta.get("allow", [])) | set(meta.get("write_tools", []))
        if tool not in allowed:
            return {"ok": False, "status": "NOT_ALLOWLISTED", "tool": tool}

        if tool in meta.get("write_tools", []):
            if not approved:
                return {"ok": False, "status": "APPROVAL_REQUIRED", "tool": tool}
            # Caller-supplied approved=True is not sufficient: the bridge must
            # record the tool in config.approved_writes after approval.
            if tool not in self.config.approved_writes:
                return {
                    "ok": False,
                    "status": "APPROVAL_REQUIRED",
                    "tool": tool,
                    "reason": "no_recorded_approval",
                }

        result = self._rpc("tools/call", {"name": tool, "arguments": args or {}})
        if not result:
            return {"ok": False, "status": "CALL_FAILED", "error": self.last_error}
        self.executed.append(tool)
        return {"ok": True, "status": "EXECUTED", "result": result}

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.connected = False

    def _rpc(self, method: str, params: dict) -> Optional[dict]:
        if not self.proc or not self.proc.stdin or not self.proc.stdout:
            return None
        try:
            self.proc.stdin.write(
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n"
            )
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
            data = json.loads(line)
            if "error" in data:
                self.last_error = str(data["error"])
                return None
            return data.get("result")
        except Exception as exc:
            self.last_error = str(exc)
            return None

    def _notify(self, method: str) -> None:
        if self.proc and self.proc.stdin:
            self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
            self.proc.stdin.flush()
