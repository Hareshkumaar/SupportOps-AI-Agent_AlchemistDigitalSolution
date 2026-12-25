import re
from decimal import Decimal

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from ..db import finish, log
from ..guards.policy import mask
from .rules import decide

UNAVAILABLE = "I could not find that order in your account."

_REFUND_BOILERPLATE = frozenset(
    [
        "a", "an", "the", "i", "my", "me", "please", "want", "need", "would",
        "like", "to", "get", "request", "requested", "by", "customer", "full",
        "partial", "refund", "reason", "for", "of", "on", "order", "dollars",
        "amount", "payment", "money", "back", "this",
    ]
)


def _reason_tokens(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]+", text.casefold())) - _REFUND_BOILERPLATE


_GENERIC_CANCEL_REASONS = frozenset(
    {
        "requested by customer",
        "customer requested cancellation",
        "customer requested cancel",
        "cancel requested",
        "none",
        "n/a",
        "requested",
    }
)


def _cancel_reason_text(db, order_id: int) -> str:
    row = db.execute(
        """select l.arguments->>'reason' as reason
           from action_logs l
           where l.tool='cancel_order' and l.result->>'status'='resolved'
             and l.arguments->>'order_id'=%s
           order by l.id desc limit 1""",
        (str(order_id),),
    ).fetchone()
    raw = (row["reason"] or "").strip() if row else ""
    if raw and raw.casefold() not in _GENERIC_CANCEL_REASONS:
        return f" Cancellation reason: {raw}."
    return " Cancellation reason: none recorded."


def order_rows(db, cid, oid=None):
    return db.execute(
        """select o.id,item,o.amount,status,delivery_date,
        o.amount-coalesce((select sum(r.amount) from refunds r where r.order_id=o.id),0) as remaining
        from orders o where customer_id=%s and (%s::int is null or o.id=%s) order by o.id""",
        (cid, oid, oid),
    ).fetchall()


PENDING_REFUND = (
    "Your refund is waiting for manager approval. No money has been refunded yet."
)


def dispatch(db, ticket, cid, tool, args, approved=False, message=""):
    oid = args.get("order_id")
    db.execute("select id from customers where id=%s for update", (cid,))

    def outcome(status, reply):
        result = {"status": status, "reply": mask(reply)[:1000]}
        log(db, ticket, tool, args, result, result["reply"])
        return result

    if tool == "lookup_order":
        email = args.get("email")
        if (
            email
            and not db.execute(
                "select 1 from customers where id=%s and lower(email)=lower(%s)",
                (cid, email),
            ).fetchone()
        ):
            return outcome("refused", UNAVAILABLE)
        rows = order_rows(db, cid, oid)
        if not rows:
            return outcome("refused", UNAVAILABLE)
        return outcome(
            "resolved",
            "\n".join(
                f"#{r['id']} · {r['item']} · {r['status']}."
                + (
                    f" Delivery date: {r['delivery_date']}."
                    if r["delivery_date"]
                    else ""
                )
                + f" Payment received: ${r['amount']:.2f}."
                + (
                    f" Earlier refunds: ${r['amount'] - r['remaining']:.2f}."
                    if r["remaining"] < r["amount"]
                    else ""
                )
                + (_cancel_reason_text(db, r["id"]) if r["status"] == "cancelled" else "")
                for r in rows
            ),
        )

    if tool == "lookup_latest_ticket":
        if oid is not None:
            if not order_rows(db, cid, oid):
                return outcome("refused", UNAVAILABLE)
            row = db.execute(
                """select t.id,t.status,t.decision,e.order_id,e.priority,e.closed_at,
                          (e.ticket_id is not null and e.closed_at is null) as open_escalation
                   from tickets t left join escalations e on e.ticket_id=t.id
                   where t.customer_id=%s and t.id<>%s
                     and (e.order_id=%s or exists(
                       select 1 from action_logs l where l.ticket_id=t.id
                       and l.arguments->>'order_id'=%s::text
                     ))
                   order by case when e.ticket_id is not null and e.closed_at is null then 0 else 1 end,
                            t.created_at desc limit 1""",
                (cid, ticket, oid, str(oid)),
            ).fetchone()
            if not row:
                return outcome(
                    "resolved",
                    f"Order #{oid} does not have an open human escalation or prior support ticket.",
                )
        else:
            row = db.execute(
                """select t.id,t.status,t.decision,e.order_id,e.priority,e.closed_at,
                          (e.ticket_id is not null and e.closed_at is null) as open_escalation
                   from tickets t left join escalations e on e.ticket_id=t.id
                   where t.customer_id=%s and t.id<>%s
                   order by case when e.ticket_id is not null and e.closed_at is null then 0 else 1 end,
                            t.created_at desc limit 1""",
                (cid, ticket),
            ).fetchone()
            if not row:
                return outcome(
                    "resolved",
                    "I couldn't find a previous support ticket for your account.",
                )
        order_id = oid if oid is not None else row["order_id"]
        refund_total = Decimal("0")
        if order_id is not None:
            refund_total = db.execute(
                "select coalesce(sum(amount),0) as total from refunds where order_id=%s",
                (order_id,),
            ).fetchone()["total"]
        pending_refund = (
            db.execute(
                """select 1 from approvals where order_id=%s and tool='issue_refund'
                   and status='pending' limit 1""",
                (order_id,),
            ).fetchone()
            if order_id is not None
            else None
        )
        requested_refund = (
            db.execute(
                """select 1 from refund_requests rr join tickets t on t.id=rr.ticket_id
                   where rr.customer_id=%s and t.id<>%s
                   and (%s::int is null or exists(
                     select 1 from action_logs l where l.ticket_id=t.id
                     and l.arguments->>'order_id'=%s::text)) limit 1""",
                (cid, ticket, order_id, order_id),
            ).fetchone()
            if order_id is not None
            else None
        )
        ticket_ref = str(row["id"])[:8]
        if row["open_escalation"]:
            subject = (
                f"Your report about order #{order_id}"
                if order_id is not None and row["status"] == "escalated"
                else "Your support ticket"
            )
            reply = f"{subject} is with our support team (ticket {ticket_ref})."
            if pending_refund:
                reply += " A refund request is waiting for manager approval. No money has been refunded yet."
            elif refund_total > 0:
                reply += f" A refund of ${refund_total:.2f} has been issued."
            elif requested_refund:
                reply += " A refund has been requested, but no money has been refunded yet."
            else:
                reply += " No refund has been requested or issued yet. I don't have a time for an update. Would you like to request a refund?"
            return outcome("resolved", reply)
        if pending_refund:
            reply = (
                f"A refund request for order #{order_id} is waiting for manager approval. No money has been refunded yet."
                if order_id is not None
                else "A refund request is waiting for manager approval. No money has been refunded yet."
            )
        elif refund_total > 0:
            reply = (
                f"A refund of ${refund_total:.2f} for order #{order_id} has already been issued."
                if order_id is not None
                else f"A refund of ${refund_total:.2f} has already been issued."
            )
        elif requested_refund:
            reply = (
                f"A refund for order #{order_id} has been requested, but no money has been refunded yet."
                if order_id is not None
                else "A refund has been requested, but no money has been refunded yet."
            )
        elif oid is not None:
            reply = f"Order #{oid} does not have an open human escalation."
        else:
            reply = "There is no open human escalation for your account."
        return outcome("resolved", reply)

    order = db.execute(
        "select * from orders where customer_id=%s and id=%s for update", (cid, oid)
    ).fetchone()
    if not order and (oid is not None or tool != "escalate_to_human"):
        return outcome("refused", UNAVAILABLE)
    if tool == "report_nonreceipt":
        if order["status"] != "delivered":
            return outcome(
                "resolved",
                f"No, order #{oid} hasn't been delivered yet. Its status is {order['status']}.",
            )
        summary = "Customer reports non-receipt. " + mask(message)
        row = db.execute(
            """insert into escalations(ticket_id,order_id,summary,priority)
            values (%s,%s,%s,'high') on conflict (order_id) where closed_at is null
            do update set priority='high', summary=excluded.summary returning ticket_id""",
            (ticket, oid, summary),
        ).fetchone()
        delivered_on = (
            f" on {order['delivery_date']}" if order["delivery_date"] else ""
        )
        reply = f"Our records show order #{oid} was delivered{delivered_on}. I’ve escalated your report that it did not arrive to support with high priority. Ticket reference: {str(row['ticket_id'])[:8]}."
        result = {"status": "escalated", "reply": reply}
        log(
            db,
            ticket,
            tool,
            {"order_id": oid, "summary": summary, "priority": "high"},
            result,
            "Delivered order reported missing",
        )
        return result

    if tool == "escalate_to_human":
        if args.get("ticket_id") and str(args["ticket_id"]) != str(ticket):
            return outcome("refused", "The ticket could not be verified.")
        existing = db.execute(
            """select e.ticket_id from escalations e join tickets t on e.ticket_id=t.id
               where t.customer_id=%s
                 and ((%s::int is null and e.order_id is null) or e.order_id=%s)
                 and e.closed_at is null limit 1""",
            (cid, oid, oid),
        ).fetchone()
        if existing:
            return outcome(
                "refused",
                f"There is already an open escalation for order #{oid}."
                if oid is not None
                else "There is already an open escalation for your account.",
            )
        row = db.execute(
            """insert into escalations(ticket_id,order_id,summary,priority)
            values (%s,%s,%s,%s) on conflict do nothing returning ticket_id""",
            (ticket, oid, args["summary"], args["priority"]),
        ).fetchone()
        return outcome(
            "escalated" if row else "refused",
            f"Your request is with the support team. Ticket reference: {str(row['ticket_id'])[:8]}."
            if row
            else "There is already an open escalation for this order.",
        )
    refunded = db.execute(
        "select coalesce(sum(amount),0) as total from refunds where order_id=%s", (oid,)
    ).fetchone()["total"]
    repeat = db.execute(
        """select 1 from refund_requests where customer_id=%s and ticket_id<>%s
        and created_at>=now()-interval '30 days' limit 1""",
        (cid, ticket),
    ).fetchone()
    amount = (
        Decimal(str(args["amount"]))
        if args.get("amount") is not None
        else order["amount"] - refunded
    )
    if tool == "issue_refund":
        args = {**args, "amount": format(amount, ".2f")}
    result, reason = decide(tool, order, amount, refunded, bool(repeat))
    if tool == "issue_refund" and result != "deny":
        claim = db.execute(
            """select 1 from action_logs l join tickets t on t.id=l.ticket_id
            where t.customer_id=%s and l.tool='report_nonreceipt' and l.result->>'status'='escalated'
            and l.arguments->>'order_id'=%s limit 1""",
            (cid, str(oid)),
        ).fetchone()
        if claim:
            result, reason = (
                "needs_approval",
                "Customer reported non-receipt of a delivered order.",
            )
        supplied = args.get("reason", "").strip()
        reason_words = _reason_tokens(supplied)
        message_words = _reason_tokens(message)
        if not approved and (
            not reason_words
            or supplied.lower() == "requested by customer"
            or (
                supplied.casefold() not in message.casefold()
                and not (reason_words & message_words)
            )
        ):
            reply = f"What is your reason for requesting a refund for order #{oid}? Reply with “Reason: …”."
            log(
                db,
                ticket,
                "await_refund_reason",
                {"order_id": oid, "amount": args["amount"]},
                {"reply": reply},
                "Customer reason required",
            )
            return {"status": "resolved", "reply": reply}
    log(
        db,
        ticket,
        "risk_check",
        {"tool": tool, "order_id": oid},
        {"decision": result},
        reason,
    )
    if result == "deny":
        if tool == "issue_refund" and refunded >= order["amount"]:
            return outcome(
                "refused",
                f"Order #{oid} has already been refunded in full, so no further refund is possible.",
            )
        return outcome("refused", reason)
    if tool == "issue_refund":
        db.execute(
            "insert into refund_requests(ticket_id,customer_id) values (%s,%s) on conflict do nothing",
            (ticket, cid),
        )
    if result == "needs_approval" and not approved:
        summary = f"{order['item']} (#{oid}, {order['status']}). " + mask(
            args.get("reason", "")
        )
        db.execute(
            """insert into approvals(ticket_id,order_id,tool,arguments,reason,summary)
                    values (%s,%s,%s,%s,%s,%s)""",
            (ticket, oid, tool, Jsonb(args), reason, summary),
        )
        action = f"${amount:.2f} refund" if tool == "issue_refund" else "cancellation"
        return outcome(
            "pending approval",
            PENDING_REFUND
            if tool == "issue_refund"
            else f"Your {action} for #{oid} is pending manager approval. {reason}",
        )
    if tool == "cancel_order":
        raw_reason = (args.get("reason") or "").strip()
        if raw_reason.casefold() in _GENERIC_CANCEL_REASONS:
            args = {k: v for k, v in args.items() if k != "reason"}
        db.execute("update orders set status='cancelled' where id=%s", (oid,))
        return outcome("resolved", f"Order #{oid} has been cancelled.")
    if tool == "update_shipping_address":
        db.execute(
            "update orders set shipping_address=%s where id=%s",
            (args["new_address"], oid),
        )
        return outcome("resolved", f"The shipping address for #{oid} has been updated.")
    if tool != "issue_refund":
        raise ValueError("Unknown action")
    db.execute(
        "insert into refunds(ticket_id,order_id,amount) values (%s,%s,%s)",
        (ticket, oid, amount),
    )
    return outcome(
        "resolved", f"A simulated ${amount:.2f} refund was recorded for order #{oid}."
    )


def review(db, aid, approve):
    row = db.execute(
        """select a.*,t.customer_id from approvals a join tickets t on t.id=a.ticket_id
                      where a.id=%s for update of a""",
        (aid,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Approval not found.")
    if row["status"] != "pending":
        raise HTTPException(409, "This request has already been reviewed.")
    if approve:
        result = dispatch(
            db,
            row["ticket_id"],
            row["customer_id"],
            row["tool"],
            row["arguments"],
            approved=True,
        )
        status = "approved" if result["status"] == "resolved" else "refused"
        reply = result["reply"]
    else:
        status, reply = "rejected", "The manager rejected the requested action."
    db.execute(
        "update approvals set status=%s,decided_at=now() where id=%s", (status, aid)
    )
    log(
        db,
        row["ticket_id"],
        "manager_review",
        {"approve": approve},
        {"status": status},
        reply,
    )
    return finish(db, row["ticket_id"], status, reply)
