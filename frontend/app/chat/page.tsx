"use client";
import { useEffect, useRef, useState } from "react";
import { Icon, HomeLink } from "../../components/Nav";
import { api, Customer, Order, Ticket, money, problem } from "../../lib/api";

interface Account {
  orders: Order[];
  tickets: Ticket[];
}
function nextRequestId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function")
    return crypto.randomUUID();
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16);
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}
export default function Chat() {
  const [people, setPeople] = useState<Customer[]>([]);
  const [requested, select] = useState("");
  const [cid, setCid] = useState("");
  const [token, setToken] = useState("");
  const [data, setData] = useState<Account>({ orders: [], tickets: [] });
  const [draft, write] = useState("");
  const [selected, selectOrder] = useState<number>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [reload, retry] = useState(0);
  const [sending, sendText] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null),
    bottom = useRef<HTMLDivElement>(null);
  const attempt = useRef<{ text: string; id: string } | null>(null);
  useEffect(() => {
    let live = true;
    setToken("");
    setData({ orders: [], tickets: [] });
    write("");
    selectOrder(undefined);
    fail("");
    attempt.current = null;
    (async () => {
      const account = await api<
        Account & { customers: Customer[]; customer_id: string; token: string }
      >(
        "/chat/start" +
          (requested ? "?customer_id=" + encodeURIComponent(requested) : ""),
        { method: "POST" },
      );
      if (live) {
        setPeople(account.customers);
        setCid(account.customer_id);
        setToken(account.token);
        setData({ orders: account.orders, tickets: [] });
        selectOrder(account.orders[0]?.id);
      }
    })().catch((e) => {
      if (live) fail(problem(e));
    });
    return () => {
      live = false;
    };
  }, [requested, reload]);
  const pending = data.tickets.some((t) => t.status === "pending approval");
  useEffect(() => {
    if (!token || busy || !pending) return;
    let live = true;
    async function refresh() {
      if (document.hidden) return;
      try {
        const account = await api<Account>("/me", {
          headers: { Authorization: "Bearer " + token },
        });
        if (live)
          setData((old) => ({
            orders: account.orders,
            tickets: old.tickets.map(
              (t) =>
                account.tickets.find((updated) => updated.id === t.id) ?? t,
            ),
          }));
      } catch (e) {
        if (live) fail(problem(e));
      }
    }
    const timer = setInterval(refresh, 10000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [token, busy, pending]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [data.tickets.length, sending]);
  async function send(e: React.FormEvent) {
    e.preventDefault();
    const message = draft.trim();
    if (!message || !token || busy) return;
    if (attempt.current?.text !== message)
      attempt.current = { text: message, id: nextRequestId() };
    wait(true);
    fail("");
    sendText(message);
    try {
      const headers = { Authorization: "Bearer " + token };
      const receipt = await api<{
        ticket_id: string;
        reply: string;
        status: string;
        orders: Order[];
      }>("/chat?include_orders=true", {
        method: "POST",
        headers,
        body: JSON.stringify({
          message,
          request_id: attempt.current.id,
          history_ids: data.tickets.slice(-4).map((t) => t.id),
          context_order_id: selected,
        }),
      });
      setData((old) => ({
        orders: receipt.orders,
        tickets: [
          ...old.tickets.filter((t) => t.id !== receipt.ticket_id),
          {
            id: receipt.ticket_id,
            request: message,
            decision: receipt.reply,
            status: receipt.status,
            name: "",
          },
        ].slice(-50),
      }));
      write("");
      attempt.current = null;
    } catch (e) {
      fail(problem(e));
    } finally {
      wait(false);
      sendText("");
    }
  }
  const person = people.find((p) => p.id === cid);
  return (
    <div className="shell">
      <main className="workspace">
        <aside className="sidebar">
          <div className="sidebar-top">
            <div className="brand">
              <Icon name="Support chat" />
              SupportOps
            </div>
            <button
              className="menu-toggle"
              type="button"
              aria-expanded={menuOpen}
              aria-controls="chat-drawer"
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
          <div className="mobile-drawer" id="chat-drawer">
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
            <button
              disabled={busy || !token}
              onClick={() => {
                retry((n) => n + 1);
                setMenuOpen(false);
              }}
            >
              ＋ New chat
            </button>
            <label htmlFor="customer">Demo customer</label>
            <select
              id="customer"
              value={cid}
              disabled={busy}
              onChange={(e) => {
                select(e.target.value);
                setMenuOpen(false);
              }}
            >
              {!people.length && (
                <option value="">{error ? "Unavailable" : "Loading…"}</option>
              )}
              {people.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.tier})
                </option>
              ))}
            </select>
            <small>Demo identity</small>
            <h2>Your orders</h2>
            {!token && !error && <small role="status">Loading orders…</small>}
            {token && !data.orders.length && <small>No orders yet.</small>}
            <div className="orderList">
              {data.orders.map((o) => (
                <button
                  className="order"
                  key={o.id}
                  aria-pressed={selected === o.id}
                  onClick={() => {
                    selectOrder(o.id);
                    setMenuOpen(false);
                  }}
                >
                  <b>#{o.id}</b>
                  <span>
                    {o.item}, {money(o.amount)}
                  </span>
                  <small>{o.status}</small>
                </button>
              ))}
            </div>
            <HomeLink />
          </div>
        </aside>
        <section className="panel chat" aria-label="Support chat">
          <h1>Support chat</h1>
          <div className="thread" role="log">
            <div className="bubble">
              {person
                ? `Hi ${person.name}, how can I help?`
                : error
                  ? "Unable to connect to SupportOps. Click Reconnect below to try again."
                  : "Connecting to support…"}
            </div>
            {data.tickets.map((t) => (
              <div className="exchange" key={t.id}>
                <div className="bubble mine">{t.request}</div>
                <div className="bubble">{t.decision}</div>
              </div>
            ))}
            {sending && (
              <div className="exchange">
                <div className="bubble mine">{sending}</div>
                <small>Checking your request…</small>
              </div>
            )}
            <div ref={bottom} />
          </div>
          {error && (
            <p className="error" role="alert">
              {error}{" "}
              {!token && (
                <button onClick={() => retry((n) => n + 1)}>Reconnect</button>
              )}
            </p>
          )}
          <div className="actions">
            {[
              ["Track order", "Track"],
              ["Cancel order", "Cancel"],
              ["Request refund", "Refund"],
            ].map(([label, verb]) => (
              <button
                key={label}
                disabled={!selected || busy}
                onClick={() => {
                  write(`${verb} order #${selected}`);
                  input.current?.focus();
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <form onSubmit={send} className="composer">
            <input
              ref={input}
              aria-label="Message"
              maxLength={1000}
              placeholder="Type your message"
              value={draft}
              onChange={(e) => write(e.target.value)}
              disabled={busy}
            />
            <button
              className="primary"
              disabled={!token || busy || !draft.trim()}
            >
              Send
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
