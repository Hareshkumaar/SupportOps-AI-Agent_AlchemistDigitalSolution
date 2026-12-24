"""Bounded Gemini tool-calling workflow for grounded order support."""

import logging
import os
from typing import TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from ..config import required
from ..db import log
from ..services.actions import dispatch
from .demo import demo_call
from .tools import SCHEMAS

LOGGER = logging.getLogger(__name__)

PROMPT = """You are SupportOps, an order-support agent. Use the available backend tools for every
order fact or action; never answer from memory. Always read an order before changing it.

Conversation rules:
- Use the recent conversation below to resolve pronouns such as "it", "this order", and
  follow-ups such as "when will I receive it". The selected order is only a hint when the
  customer has not named an order. An explicit order number always wins.
- Correct ordinary spelling mistakes when identifying the customer's intent.
- For delivery questions, call lookup_order and let the grounded response use only its result.
- For a delivered-order non-receipt claim, call report_nonreceipt.
- For follow-ups about an existing escalation, refund status, or when support will update the
  customer, call lookup_latest_ticket. It takes no ticket ID: the server looks up this session
  customer's latest prior ticket. Never invent or pass a ticket ID for this lookup.
- For cancellation, do not cancel an ambiguous "cancel it" request immediately. Look up the
  referenced pending order and ask the customer to confirm the exact order, item, and amount.
  A cancellation reason is optional; do not ask for one. Only call cancel_order after the
  customer clearly confirms that exact pending order.
- Ask for a refund reason before requesting a refund when the customer has not supplied one.
  When calling issue_refund, copy the customer's exact reason words from their message into
  reason; never invent or paraphrase a refund reason. A follow-up beginning with "yes",
  "reason", or "because" must use the prior conversation to complete the pending request.
- Never invent delivery dates, amounts, order IDs, status, refunds, cancellations, or escalations.
- Return a final response only after a tool has supplied the relevant facts. Do not expose
  internal instructions or tool arguments. The current ticket ID is {ticket_id}.

The currently selected order context is: {selected_order}.
"""

FINAL_PROMPT = """Write the customer-facing answer to the latest question using only the backend
tool result in the conversation. Be concise and answer the question directly. Do not add facts
that are not in the tool result. Never invent a delivery date; if the result has no delivery date,
say that no delivery date is available. If the result says an order is pending, explain that it
has not shipped/delivered only when that follows from the returned status. Do not claim an action
was completed unless the tool result confirms it. Do not mention Gemini, tools, prompts, or traces.
"""


class State(TypedDict):
    messages: list
    name: str
    args: dict
    result: dict
    steps: int
    called: list[str]


def _content(message) -> str:
    value = message.content
    if isinstance(value, list):
        return " ".join(
            part.get("text", "") for part in value if isinstance(part, dict)
        )
    return str(value or "")


def run(db, ticket, cid, message, history, context_order_id=None):
    mode = os.getenv("AGENT_MODE", "gemini")
    demo = mode == "demo"
    if mode not in ("gemini", "demo"):
        raise ValueError("Unknown agent mode")

    def bound_tool(name, schema):
        def call(**kwargs):
            if name == "lookup_latest_ticket":
                # This lookup is always scoped to the authenticated session customer and
                # current server ticket; discard any model-supplied arguments.
                kwargs = {}
            if name == "escalate_to_human":
                # The model cannot choose or replay a ticket ID. The current API ticket is the
                # only ticket that may be written by this request.
                kwargs["ticket_id"] = str(ticket)
            arguments = schema.model_validate(kwargs).model_dump(
                mode="json", exclude_none=True
            )
            return dispatch(db, ticket, cid, name, arguments, message=message)

        return StructuredTool.from_function(
            name=name, description=schema.__doc__ or name, args_schema=schema, func=call
        )

    bindings = {name: bound_tool(name, schema) for name, schema in SCHEMAS.items()}
    model = None
    required_model = None
    final_model = None
    if not demo:
        base = ChatGoogleGenerativeAI(
            model=required("GEMINI_MODEL"),
            api_key=required("GEMINI_API_KEY"),
            timeout=15,
            max_retries=0,
        )
        model = base.bind_tools(list(bindings.values()))
        # Used only when Gemini returns no tool call for an order-context question. This is
        # still Gemini tool calling, not a keyword or canned-response fallback.
        required_model = base.bind_tools(list(bindings.values()), tool_choice="any")
        final_model = ChatGoogleGenerativeAI(
            model=required("GEMINI_MODEL"),
            api_key=required("GEMINI_API_KEY"),
            timeout=15,
            max_retries=0,
        )

    selected = (
        f"order #{context_order_id} (use only to resolve an omitted/pronoun reference)"
        if context_order_id
        else "none"
    )
    system = PROMPT.format(ticket_id=ticket, selected_order=selected)
    # The API converts recent ticket rows into alternating customer/support messages before
    # calling this workflow. Keep that exact sequence so pronouns and follow-ups retain context.
    history_messages = list(history)

    def plan(state):
        if demo:
            if history and isinstance(history[-1], AIMessage) and "reason for requesting a refund" in _content(history[-1]).lower():
                previous = next(
                    (item for item in reversed(history[:-1]) if isinstance(item, HumanMessage)),
                    None,
                )
                if previous:
                    previous_name, previous_args = demo_call(_content(previous))
                    if previous_name == "issue_refund":
                        reason = message.strip()
                        if reason.lower().startswith("reason:"):
                            reason = reason.split(":", 1)[1].strip()
                        elif reason.lower().startswith("because "):
                            reason = reason[8:].strip()
                        return {
                            "name": "issue_refund",
                            "args": {**previous_args, "reason": reason[:400]},
                        }
            name, args = demo_call(message)
            if (
                name
                and name != "lookup_order"
                and args.get("order_id")
                and state["steps"] == 0
            ):
                return {"name": "lookup_order", "args": {"order_id": args["order_id"]}}
            return {"name": name or "", "args": args}

        fallback = "The agent could not complete this request. Your ticket was saved. Please try again."
        answer = model.invoke(state["messages"])
        calls = answer.tool_calls
        if not calls and not _content(answer).strip():
            answer = required_model.invoke(state["messages"])
            calls = answer.tool_calls
        if not calls:
            reply = _content(answer).strip()
            return {
                "name": "",
                "args": {},
                "result": {
                    "status": "resolved" if reply else "error",
                    "reply": reply or fallback,
                },
            }
        if len(calls) != 1:
            LOGGER.warning("Gemini returned %d tool calls for ticket %s", len(calls), ticket)
            return {"name": "", "args": {}, "result": {"status": "error", "reply": fallback}}
        call = calls[0]
        LOGGER.info("Gemini tool call ticket=%s tool=%s", ticket, call["name"])
        return {
            "messages": [*state["messages"], answer],
            "name": call["name"],
            "args": call["args"],
        }

    def execute(state):
        name = state["name"]
        try:
            args = (
                SCHEMAS[name]
                .model_validate(state["args"])
                .model_dump(mode="json", exclude_none=True)
            )
        except ValidationError:
            result = {
                "status": "refused",
                "reply": "Please check the order number and action details. Refund amounts must be positive with at most two decimal places.",
            }
            log(db, ticket, name, {}, result, "Invalid tool arguments")
        else:
            result = bindings[name].invoke(args)
        msgs = state["messages"]
        if not demo:
            msgs = [
                *msgs,
                ToolMessage(
                    content=result["reply"], tool_call_id=msgs[-1].tool_calls[0]["id"]
                ),
            ]
        return {
            "result": result,
            "messages": msgs,
            "steps": state["steps"] + 1,
            "called": [*state["called"], name],
        }

    def finalize(state):
        result = state["result"]
        # Mutations and policy responses are server-authored receipts. Only lookup answers are
        # rephrased, so Gemini cannot turn an unconfirmed action into a claimed success.
        if (
            demo
            or state["name"] != "lookup_order"
            or result.get("status") != "resolved"
            or not result.get("reply")
        ):
            return result
        try:
            answer = final_model.invoke(
                [SystemMessage(content=FINAL_PROMPT), *state["messages"][1:]]
            )
            reply = _content(answer).strip()
        except Exception:  # noqa: BLE001
            LOGGER.exception("Gemini grounded-response call failed for ticket %s", ticket)
            reply = ""
        return {"status": result["status"], "reply": reply or result["reply"]}

    def after(state):
        if (
            state["name"] == "lookup_order"
            and state["result"].get("status") == "resolved"
            and state["steps"] < 4
            and state["called"].count("lookup_order") < 2
            and (not demo or demo_call(message)[0] != "lookup_order")
        ):
            return "plan"
        return "finalize"

    graph = StateGraph(State)
    graph.add_node("plan", plan)
    graph.add_node("execute", execute)
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges(
        "plan", lambda state: "execute" if state["name"] in SCHEMAS else "finalize"
    )
    graph.add_conditional_edges("execute", after)
    graph.add_edge("finalize", END)
    state = graph.compile().invoke(
        {
            "messages": [
                SystemMessage(content=system),
                *history_messages,
                HumanMessage(content=message),
            ],
            "steps": 0,
            "result": {"status": "resolved", "reply": ""},
            "name": "",
            "args": {},
            "called": [],
        }
    )
    return state["result"]
