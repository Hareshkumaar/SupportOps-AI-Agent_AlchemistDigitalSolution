from contextlib import contextmanager

from threading import Lock
from psycopg_pool import ConnectionPool
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import required


_pool = None
_lock = Lock()


@contextmanager
def database():
    global _pool
    dsn = required("DATABASE_URL")
    with _lock:
        if _pool is None or _pool.conninfo != dsn:
            if _pool is not None:
                _pool.close()
            _pool = ConnectionPool(
                dsn,
                min_size=0,
                max_size=4,
                max_idle=60,
                kwargs={
                    "row_factory": dict_row,
                    "prepare_threshold": None,
                    "connect_timeout": 8,
                },
                open=True,
                timeout=15,
            )
        pool = _pool
    with pool.connection() as conn:
        yield conn


def log(db, ticket, tool, arguments, result, reason):
    db.execute(
        "insert into action_logs(ticket_id,tool,arguments,result,reason) values (%s,%s,%s,%s,%s)",
        (ticket, tool, Jsonb(arguments), Jsonb(result), reason),
    )


def finish(db, ticket, status, reply):
    db.execute(
        "update tickets set status=%s, decision=%s where id=%s", (status, reply, ticket)
    )
    log(
        db, ticket, "reply", {}, {"status": status, "reply": reply}, "Customer response"
    )
    return {"status": status, "reply": reply}
