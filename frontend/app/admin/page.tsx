"use client";
import { useEffect, useRef, useState } from "react";
import { Icon, HomeLink } from "../../components/Nav";
import { api, Approval, Ticket, Step, problem } from "../../lib/api";

export default function Admin() {
  const [key, unlock] = useState("");
  const [entry, type] = useState("");
  const [tab, choose] = useState("Approvals");
  const [queue, setQueue] = useState<Approval[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selected, select] = useState("");
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [loadingTickets, setLoadingTickets] = useState(true);
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [notice, announce] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const reuseLogin = useRef(false);
  const [version, refresh] = useState(0);
  function logout() {
    unlock("");
    type("");
    setQueue([]);
    setTickets([]);
    setLoadingTickets(true);
    select("");
    setSteps(null);
    announce("");
    fail("");
    choose("Approvals");
  }
  async function login(e: React.FormEvent) {
    e.preventDefault();
    wait(true);
    fail("");
    try {
      const rows = await api<Approval[]>("/approvals", {
        headers: { "X-Admin-Key": entry },
      });
      setQueue(rows);
      reuseLogin.current = true;
      unlock(entry);
      type("");
    } catch (e) {
      fail(problem(e));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    if (!key) return;
    let live = true;
    async function load() {
      try {
        const headers = { "X-Admin-Key": key };
        if (tab === "Approvals") {
          const rows = await api<Approval[]>("/approvals", { headers });
          if (live) {
            fail("");
            setQueue(rows);
          }
        } else {
          const rows = await api<Ticket[]>("/tickets", { headers });
          if (live) {
            fail("");
            setTickets(rows);
            setLoadingTickets(false);
            select((s) =>
              rows.some((t) => t.id === s) ? s : "",
            );
          }
        }
      } catch (e) {
        if (live) fail(problem(e));
      }
    }
    if (reuseLogin.current) reuseLogin.current = false;
    else load();
    const timer = setInterval(() => {
      if (!document.hidden) load();
    }, 30000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [key, tab, version]);
  const selectedStatus = tickets.find((t) => t.id === selected)?.status;
  useEffect(() => {
    if (!key || !selected || tab !== "Tickets") return;
    let live = true;
    setSteps(null);
    async function load() {
      try {
        const rows = await api<Step[]>("/tickets/" + selected + "/trace", {
          headers: { "X-Admin-Key": key },
        });
        if (live) setSteps(rows);
      } catch (e) {
        if (live) fail(problem(e));
      }
    }
    load();
    return () => {
      live = false;
    };
  }, [key, selected, tab, selectedStatus]);
  async function decide(id: string, action: string) {
    wait(true);
    fail("");
    announce("");
    try {
      const result = await api<{ reply: string }>(
        "/approvals/" + id + "/" + action,
        { method: "POST", headers: { "X-Admin-Key": key } },
      );
      announce(result.reply);
      setQueue((rows) => rows.filter((a) => a.id !== id));
    } catch (e) {
      fail(problem(e));
      refresh((n) => n + 1);
    } finally {
      wait(false);
    }
  }
  if (!key)
    return (
      <div className="shell">
        <main className="login panel">
          <div className="brand">
            <Icon name="Admin" />
            SupportOps
          </div>
          <h1>Admin access</h1>
          <p>Enter the admin key to see approvals and tickets.</p>
          <form onSubmit={login}>
            <label htmlFor="key">Admin key</label>
            <input
              autoComplete="off"
              type="password"
              id="key"
              value={entry}
              onChange={(e) => type(e.target.value)}
              required
            />
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <button className="primary" disabled={busy}>
              {busy ? "Checking…" : "Unlock dashboard"}
            </button>
          </form>
          <HomeLink label="Back to home" />
        </main>
      </div>
    );
  return (
    <div className="workspace admin-workspace">
      <nav className="sidebar" aria-label="Administration">
        <div className="sidebar-top">
          <div className="brand">
            <Icon name="Admin" />
            SupportOps
          </div>
          <button
            className="menu-toggle"
            type="button"
            aria-expanded={menuOpen}
            aria-controls="admin-drawer"
            onClick={() => setMenuOpen((open) => !open)}
          >
            Menu
          </button>
        </div>
        {menuOpen && (
          <button
            className="drawer-backdrop"
            type="button"
            aria-label="Close menu"
            onClick={() => setMenuOpen(false)}
          />
        )}
        <div className="mobile-drawer" id="admin-drawer">
          <div className="drawer-head">
            <span>Menu</span>
            <button
              className="drawer-close"
              type="button"
              onClick={() => setMenuOpen(false)}
            >
              Close
            </button>
          </div>
          {["Approvals", "Tickets", "Log out"].map((label) => (
            <button
              key={label}
              disabled={busy}
              aria-current={tab === label ? "page" : undefined}
              onClick={() => {
                setMenuOpen(false);
                if (label === "Log out") logout();
                else {
                  choose(label);
                  fail("");
                  announce("");
                }
              }}
            >
              <Icon name={label} />
              {label}
            </button>
          ))}
          <HomeLink />
        </div>
      </nav>
      <main className="admin-main">
        <h1>
          {tab === "Approvals"
            ? `Pending approvals (${queue.length})`
            : "Tickets and tool-call trace"}
        </h1>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {notice && (
          <p role="status" className="panel notice">
            {notice}
          </p>
        )}
        {tab === "Approvals" ? (
          <div className="cards">
            {queue.map((a) => (
              <article key={a.id} className="panel">
                <h2>
                  {a.tool === "issue_refund"
                    ? "Refund $" + a.arguments.amount
                    : "Cancel order"}
                  , {a.name}
                </h2>
                <p>
                  <b>Exact action</b>{" "}
                  <code>
                    {a.tool}({JSON.stringify(a.arguments)})
                  </code>
                </p>
                <p>
                  <b>Why paused</b> {a.reason}
                </p>
                <p>
                  <b>Agent summary</b> {a.summary}
                </p>
                <details>
                  <summary>Customer request</summary>
                  <p>{a.request}</p>
                </details>
                <div className="actions">
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => decide(a.id, "approve")}
                  >
                    Approve
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => decide(a.id, "reject")}
                  >
                    Reject
                  </button>
                </div>
              </article>
            ))}
            {!queue.length && (
              <div className="panel">No requests are waiting for approval.</div>
            )}
          </div>
        ) : (
          <div className={`columns ${selected ? "trace-open" : ""}`}>
            <aside className="panel ticketList">
              {tickets.map((t) => (
                <button
                  key={t.id}
                  aria-pressed={selected === t.id}
                  onClick={() => select(t.id)}
                >
                  <b>T-{t.id.slice(0, 8)}</b> {t.name}
                  <span>{t.request}</span>
                  <small>{t.status}</small>
                </button>
              ))}
              {!tickets.length &&
                !error &&
                (loadingTickets ? "Loading tickets…" : "No tickets yet.")}
            </aside>
            <section className="panel">
              <button
                className="back-button"
                type="button"
                onClick={() => select("")}
              >
                Back to tickets
              </button>
              <h2>
                {selected
                  ? "T-" + selected.slice(0, 8) + " trace"
                  : "Ticket trace"}
              </h2>
              <ol>
                {selected && !error && !steps && <li>Loading trace…</li>}
                {steps && !steps.length && <li>No recorded steps.</li>}
                {steps?.map((s) => (
                  <li key={s.id}>
                    <b>{s.tool}</b>
                    <p>{s.reason}</p>
                    <details>
                      <summary>Arguments and result</summary>
                      <pre>
                        {JSON.stringify(
                          { arguments: s.arguments, result: s.result },
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  </li>
                ))}
              </ol>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
