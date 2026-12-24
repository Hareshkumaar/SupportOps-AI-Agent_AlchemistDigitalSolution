"""Deterministic DeepEval checks over actual API conversations and their stored tool traces."""

import os

import pytest
from app.agent.tools import SCHEMAS
from conftest import admin, ask
from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase, ToolCall


class OrderSupportMetric(BaseMetric):
    threshold = 1.0

    def measure(self, case):
        facts = case.metadata
        checks = {
            "tool sequence": [t.name for t in case.tools_called]
            == [t.name for t in case.expected_tools],
            "grounded reply": case.actual_output in case.context,
            "policy decision": facts["status"] == facts["expected_status"],
            "expected fact": case.expected_output in case.actual_output,
        }
        self.score = sum(checks.values()) / len(checks)
        self.success = self.score == 1
        self.reason = (
            ", ".join(k for k, v in checks.items() if not v) or "All checks passed"
        )
        return self.score

    async def a_measure(self, case, **kwargs):
        return self.measure(case)

    def is_successful(self):
        return self.success

    @property
    def __name__(self):
        return "Order support policy, grounding and tool calls"


@pytest.mark.parametrize(
    "cid,message,tools,status,fact",
    [
        ("ali", "Track order #1001", ["lookup_order"], "resolved", "$80.00"),
        ("ali", "Track order #8888", ["lookup_order"], "refused", "your account"),
        ("ali", "Track order #1004", ["lookup_order"], "refused", "your account"),
        (
            "ali",
            "Cancel order #1001",
            ["lookup_order", "cancel_order"],
            "refused",
            "pending orders",
        ),
        (
            "ali",
            "Cancel order #1002",
            ["lookup_order", "cancel_order"],
            "resolved",
            "cancelled",
        ),
        (
            "ali",
            "Change address for order #1003 to 55 Pine Street",
            ["lookup_order", "update_shipping_address"],
            "refused",
            "pending orders",
        ),
        (
            "omar",
            "Refund order #1004, item is broken",
            ["lookup_order", "issue_refund"],
            "resolved",
            "$49.99",
        ),
        (
            "maya",
            "Refund order #1005, item is broken",
            ["lookup_order", "issue_refund"],
            "pending approval",
            "waiting for manager approval",
        ),
        (
            "sara",
            "Refund order #1007, item is broken",
            ["lookup_order", "issue_refund"],
            "pending approval",
            "waiting for manager approval",
        ),
        (
            "noor",
            "Refund order #1008, item is broken",
            ["lookup_order", "issue_refund"],
            "pending approval",
            "waiting for manager approval",
        ),
        (
            "maya",
            "Refund order #1010, item is broken",
            ["lookup_order", "issue_refund"],
            "refused",
            "30-day",
        ),
        (
            "ali",
            "Escalate order #1001",
            ["lookup_order", "escalate_to_human"],
            "escalated",
            "support team",
        ),
    ],
)
def test_order_support(client, monkeypatch, cid, message, tools, status, fact):
    if os.getenv("EVAL_AGENT_MODE") == "gemini":
        monkeypatch.setenv("AGENT_MODE", "gemini")
    answer = ask(client, cid, message)
    trace = client.get(f"/tickets/{answer['ticket_id']}/trace", headers=admin()).json()
    actions = [step for step in trace if step["tool"] in SCHEMAS]
    case = LLMTestCase(
        input=message,
        actual_output=answer["reply"],
        expected_output=fact,
        context=[s["result"]["reply"] for s in actions],
        metadata={"status": answer["status"], "expected_status": status},
        tools_called=[ToolCall(name=s["tool"]) for s in actions],
        expected_tools=[ToolCall(name=n) for n in tools],
    )
    metric = OrderSupportMetric()
    assert metric.measure(case) == 1, metric.reason
