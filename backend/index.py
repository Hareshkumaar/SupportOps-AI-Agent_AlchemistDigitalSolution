import hashlib
import logging
import os
import re
from typing import Annotated
from uuid import UUID

from app.agent.graph import run
from app.auth import admin, customer, issue
from app.config import required
from app.db import database, finish
from app.guards.policy import BLOCK, REFUND_APPROVAL_BLOCK, mask
from app.services.actions import PENDING_REFUND, order_rows, review
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field, StringConstraints

origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("FRONTEND_URL", "http://localhost:3000").split(",")
    if origin.strip()
]
app = FastAPI(title="SupportOps", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-Admin-Key"],
)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {"detail": "Check your input. Messages must contain 1–1,000 characters."}, 422
    )


@app.exception_handler(Exception)
async def unavailable(request, exc):
    return JSONResponse(
        {"detail": "SupportOps is temporarily unavailable. Please try again."}, 503
    )


class Session(BaseModel):
    customer_id: str = Field(min_length=1, max_length=80)


class Message(BaseModel):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    history_ids: list[UUID] | None = Field(default=None, max_length=4)
    context_order_id: int | None = Field(default=None, ge=1, le=2147483647)
    request_id: UUID


def client_ip(request: Request) -> str:
    for header in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for"):
        value = request.headers.get(header)
        if value:
            return value.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(scope, identity, limit):
    key = scope + ":" + hashlib.sha256(identity.encode()).hexdigest()
    with database() as db:
        row = db.execute(
            """insert into rate_limits(bucket,hits) values (%s,1)
            on conflict(bucket) do update set
            hits=case when rate_limits.started_at < now()-interval '1 minute' then 1 else rate_limits.hits+1 end,
            started_at=case when rate_limits.started_at < now()-interval '1 minute' then now() else rate_limits.started_at end
            returning hits""",
            (key,),
        ).fetchone()
    if row["hits"] > limit:
        raise HTTPException(429, "Too many requests. Try again in a minute.")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/customers")
def demos():
    if os.getenv("SUPABASE_URL"):
        from supabase import create_client

        client = create_client(
            required("SUPABASE_URL"), required("SUPABASE_SERVICE_ROLE_KEY")
        )
        return (
            client.table("customers")
            .select("id,name,tier")
            .eq("demo", True)
            .order("name")
            .execute()
            .data
        )
    with database() as db:
        return db.execute(
            "select id,name,tier from customers where demo order by name"
        ).fetchall()


@app.post("/session")
def session(body: Session, request: Request):
    rate_limit("session", client_ip(request), 30)
    with database() as db:
        if not db.execute(
            "select id from customers where demo and id=%s", (body.customer_id,)
        ).fetchone():
            raise HTTPException(404, "Demo identity not found.")
    return {"token": issue(body.customer_id)}


def recent(db, cid, limit, history_ids=None):
    return db.execute(
        """select id,request,case when status='pending approval' and exists
                      (select 1 from approvals where ticket_id=tickets.id and tool='issue_refund')
                      then %s else decision end as decision,status from tickets where customer_id=%s and (%s::uuid[] is null or id=any(%s::uuid[]))
                      order by created_at desc,id limit %s""",
        (PENDING_REFUND, cid, history_ids, history_ids, limit),
    ).fetchall()[::-1]


@app.post("/chat/start")
def start_chat(request: Request, customer_id: str | None = None):
    rate_limit("session", client_ip(request), 30)
    with database() as db:
        people = db.execute(
            "select id,name,tier from customers where demo order by name,id"
        ).fetchall()
        cid = customer_id or (people[0]["id"] if people else None)
        if not any(person["id"] == cid for person in people):
            raise HTTPException(404, "Demo identity not found.")
        return {
            "customers": people,
            "customer_id": cid,
            "token": issue(cid),
            "orders": order_rows(db, cid),
            "tickets": [],
        }


@app.get("/me/orders")
def my_orders(cid: str = Depends(customer)):
    with database() as db:
        return order_rows(db, cid)


@app.get("/me")
def me(cid: str = Depends(customer)):
    with database() as db:
        return {"orders": order_rows(db, cid), "tickets": recent(db, cid, 50)}


@app.post("/chat")
def chat(body: Message, cid: str = Depends(customer), include_orders: bool = False):
    rate_limit("chat", cid, 25)
    with database() as db:
        history = recent(db, cid, 4, body.history_ids)
        ticket = db.execute(
            """insert into tickets(customer_id,request_id,request) values (%s,%s,%s)
                    on conflict do nothing returning id""",
            (cid, body.request_id, body.message),
        ).fetchone()
        if not ticket:
            old = db.execute(
                "select * from tickets where customer_id=%s and request_id=%s",
                (cid, body.request_id),
            ).fetchone()
            if old["request"] != body.message:
                raise HTTPException(
                    409, "Request ID already used for a different message."
                )
            return {
                "ticket_id": old["id"],
                "status": old["status"],
                "reply": PENDING_REFUND
                if old["status"] == "pending approval"
                and db.execute(
                    "select 1 from approvals where ticket_id=%s and tool='issue_refund'",
                    (old["id"],),
                ).fetchone()
                else old["decision"],
                **({"orders": order_rows(db, cid)} if include_orders else {}),
            }
        tid = ticket["id"]
        if BLOCK.search(body.message):
            result = {
                "status": "refused",
                "reply": (
                    "Refunds can only be approved by a manager in the admin panel. "
                    "I can't approve them from chat."
                    if REFUND_APPROVAL_BLOCK.search(body.message)
                    else "I can help with your orders. Manager decisions require admin access."
                ),
            }
        elif any(
            not db.execute(
                "select 1 from customers where id=%s and lower(email)=%s",
                (cid, email.lower()),
            ).fetchone()
            for email in re.findall(r"[\w.+-]+@[\w.-]+\.\w+", body.message)
        ):
            result = {
                "status": "refused",
                "reply": "I could not find that order in your account.",
            }
        else:
            context = []
            for t in history:
                context.extend(
                    [
                        HumanMessage(content=mask(t["request"])),
                        AIMessage(content=t["decision"]),
                    ]
                )
            try:
                # If a provider or tool fails, roll back its writes while retaining the ticket.
                with db.transaction():
                    result = run(
                        db,
                        tid,
                        cid,
                        body.message,
                        context,
                        context_order_id=body.context_order_id,
                    )
            except Exception as exc:  # noqa: BLE001
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                detail = f", status={status}" if status is not None else ""
                logging.getLogger(__name__).warning(
                    "Agent failed for ticket %s (%s%s)",
                    tid,
                    type(exc).__name__,
                    detail,
                )
                result = {
                    "status": "error",
                    "reply": "The agent could not complete this request. Your ticket was saved. Please try again.",
                }
        return dict(
            ticket_id=tid,
            **finish(db, tid, **result),
            **({"orders": order_rows(db, cid)} if include_orders else {}),
        )


@app.get("/tickets", dependencies=[Depends(admin)])
def tickets():
    with database() as db:
        return db.execute("""select t.*, c.name from tickets t join customers c on c.id=t.customer_id
                          order by t.created_at desc""").fetchall()


@app.get("/tickets/{tid}/trace", dependencies=[Depends(admin)])
def trace(tid: UUID):
    with database() as db:
        if not db.execute("select 1 from tickets where id=%s", (tid,)).fetchone():
            raise HTTPException(404, "Ticket not found.")
        return db.execute(
            "select * from action_logs where ticket_id=%s order by id", (tid,)
        ).fetchall()


@app.get("/approvals", dependencies=[Depends(admin)])
def approvals():
    with database() as db:
        return db.execute("""select a.*,c.name,t.request from approvals a join tickets t on t.id=a.ticket_id
            join customers c on c.id=t.customer_id where a.status='pending' order by a.created_at""").fetchall()


@app.post("/approvals/{aid}/approve", dependencies=[Depends(admin)])
def approve(aid: UUID):
    with database() as db:
        return review(db, aid, True)


@app.post("/approvals/{aid}/reject", dependencies=[Depends(admin)])
def reject(aid: UUID):
    with database() as db:
        return review(db, aid, False)
