"""Install synthetic fixtures once. Re-running preserves existing activity."""

import os
from datetime import date, timedelta
from uuid import NAMESPACE_DNS, uuid5

import psycopg
from dotenv import load_dotenv

load_dotenv()
customers = [
    ("ali", "Ali", "Gold"),
    ("sara", "Sara", "Silver"),
    ("omar", "Omar", "Silver"),
    ("maya", "Maya", "Gold"),
    ("noor", "Noor", "Bronze"),
]
orders = [
    (1001, "ali", "Headphones", 80, "delivered", 5),
    (1002, "ali", "USB cable", 12, "pending", None),
    (1003, "ali", "Travel charger", 60, "shipped", None),
    (1004, "omar", "Desk mat", 49.99, "delivered", 3),
    (1005, "maya", "Reading lamp", 50, "delivered", 8),
    (1006, "sara", "Notebook", 15, "delivered", 12),
    (1007, "sara", "Laptop stand", 30, "delivered", 6),
    (1008, "noor", "Speaker", 28, "disputed", 10),
    (1009, "omar", "Keyboard", 65, "pending", None),
    (1010, "maya", "Mouse", 32, "delivered", 35),
    (1011, "noor", "Camera strap", 18, "cancelled", None),
    (1012, "maya", "Adapter", 9, "pending", None),
]


def seed():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        for cid, name, tier in customers:
            db.execute(
                "insert into customers values (%s,%s,%s,%s,true) on conflict do nothing",
                (cid, name, f"{cid}@example.test", tier),
            )
        for oid, cid, item, amount, status, days in orders:
            delivered = (
                date.today() - timedelta(days=days) if days is not None else None
            )
            db.execute(
                "insert into orders values (%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
                (oid, cid, item, amount, status, delivered, "12 Garden Road"),
            )
        for cid, request, reply, status in [
            (
                "sara",
                "Refund $5 for order #1006",
                "Recorded a $5.00 refund for #1006.",
                "resolved",
            ),
            (
                "omar",
                "Cancel order #1004",
                "Only pending orders can be cancelled.",
                "refused",
            ),
        ]:
            tid = uuid5(NAMESPACE_DNS, "supportops-seed-" + cid)
            row = db.execute(
                """insert into tickets(id,request_id,customer_id,request,decision,status)
                values (%s,%s,%s,%s,%s,%s) on conflict do nothing returning id""",
                (tid, tid, cid, request, reply, status),
            ).fetchone()
            if row:
                db.execute(
                    """insert into action_logs(ticket_id,tool,arguments,result,reason)
                    values (%s,%s,%s,%s,%s)""",
                    (
                        tid,
                        "issue_refund" if cid == "sara" else "cancel_order",
                        '{"order_id":1006,"amount":5}'
                        if cid == "sara"
                        else '{"order_id":1004}',
                        '{"status":"' + status + '"}',
                        reply,
                    ),
                )
                if cid == "sara":
                    db.execute(
                        "insert into refunds(ticket_id,order_id,amount) values (%s,1006,5)",
                        (tid,),
                    )
                    db.execute(
                        "insert into refund_requests(ticket_id,customer_id) values (%s,%s)",
                        (tid, cid),
                    )


if __name__ == "__main__":
    seed()
