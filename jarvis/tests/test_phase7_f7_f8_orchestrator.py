"""F7/F8 regression: isolated parallel context and central transitions."""
from __future__ import annotations

import threading
from typing import Any

from jarvis.core.agent_registry import AgentRegistry
from jarvis.core.agents.base import BaseAgent
from jarvis.core.models import (
    AgentResult,
    OrchestrationResult,
    STATUS_CANCELLED,
    STATUS_REVIEWING,
    TaskRecord,
    TRANSITIONS,
)
from jarvis.core.orchestrator import Orchestrator


class _PathAgent(BaseAgent):
    mode = "DETERMINISTIC"
    role = "Path"
    capabilities = ["path"]

    def __init__(self, name: str, gate: threading.Barrier):
        self.name = name
        self.gate = gate

    def can_handle(self, task: TaskRecord) -> bool:
        return True

    def execute(self, task: TaskRecord, context: dict[str, Any]) -> AgentResult:
        self.gate.wait(timeout=3)
        return AgentResult(success=True, outputs={"path": f"/{self.name}.txt"}, mode=self.mode)


def test_independent_tasks_do_not_share_artifact_path(tmp_path):
    gate = threading.Barrier(2)
    registry = AgentRegistry()
    a = _PathAgent("a", gate)
    b = _PathAgent("b", gate)
    registry.register(a)
    registry.register(b)
    orch = Orchestrator(registry=registry, workspace=tmp_path)
    orch.concurrency_limit = 2
    t1 = TaskRecord.new(description="a", agent_name=a.name)
    t2 = TaskRecord.new(description="b", agent_name=b.name)
    result = orch.run("pair", tasks=[t1, t2])
    assert result.status == "COMPLETED"
    # Neither independent task received the other's path.
    assert "path" not in t1.inputs
    assert "path" not in t2.inputs
    # Merge order follows task order deterministically.
    assert result.final_output["artifacts"][0]["path"] == "/a.txt"
    assert result.final_output["artifacts"][1]["path"] == "/b.txt"


def test_dependency_receives_dependency_artifact(tmp_path):
    class Ordered(BaseAgent):
        name = "ordered"
        role = "Ordered"
        capabilities = ["order"]
        mode = "DETERMINISTIC"

        def __init__(self, label: str):
            self.label = label
            self.name = f"ord_{label}"

        def can_handle(self, task: TaskRecord) -> bool:
            return True

        def execute(self, task: TaskRecord, context: dict[str, Any]) -> AgentResult:
            return AgentResult(success=True, outputs={"path": f"/{self.label}.txt"}, mode=self.mode)

    registry = AgentRegistry()
    first = Ordered("first")
    second = Ordered("second")
    registry.register(first)
    registry.register(second)
    orch = Orchestrator(registry=registry, workspace=tmp_path)
    t1 = TaskRecord.new(description="first", agent_name=first.name)
    t2 = TaskRecord.new(
        description="second", agent_name=second.name, dependencies=[t1.task_id]
    )
    result = orch.run("deps", tasks=[t1, t2])
    assert result.status == "COMPLETED"
    assert t2.inputs.get("path") == "/first.txt"


def test_transition_table_has_needed_edges():
    assert "RUNNING" in TRANSITIONS["PLANNED"]
    assert "REQUIRES_APPROVAL" in TRANSITIONS["PLANNED"]
    assert "CANCELLED" in TRANSITIONS[STATUS_REVIEWING]


def test_cancel_uses_history_and_is_consistent(tmp_path):
    orch = Orchestrator(workspace=tmp_path)
    task = TaskRecord.new(description="t", agent_name="planner")
    task.status = STATUS_REVIEWING
    run = OrchestrationResult(run_id="r1", objective="o", status="RUNNING", tasks=[task])
    orch._runs["r1"] = run
    assert orch.cancel_run("r1") is True
    assert task.status == STATUS_CANCELLED
    assert any(h.get("status") == STATUS_CANCELLED for h in task.history)
    assert run.status == STATUS_CANCELLED


def test_approve_task_uses_transition(tmp_path):
    orch = Orchestrator(workspace=tmp_path)
    task = TaskRecord.new(description="t", agent_name="planner", requires_approval=True)
    task.status = "REQUIRES_APPROVAL"
    run = OrchestrationResult(run_id="r1", objective="o", status="REQUIRES_APPROVAL", tasks=[task])
    orch._runs["r1"] = run
    assert orch.approve_task(task.task_id) is True
    assert task.approved is True
    assert task.status == "READY"
    assert any(h.get("status") == "READY" for h in task.history)
