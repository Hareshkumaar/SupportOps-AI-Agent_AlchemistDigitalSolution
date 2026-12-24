import Link from "next/link";
import { Icon } from "../components/Nav";
export default function Home() {
  return (
    <div className="landing">
      <main>
        <header>
          <div className="brand">
            <Icon name="Admin" />
            SupportOps
          </div>
          <h1>
            Support that <em>acts</em>, safely
          </h1>
          <p>
            An AI agent that checks live orders, handles small requests and asks
            a manager before risky ones.
          </p>
          <div className="actions">
            <Link className="button sky" href="/chat">
              Start support chat
            </Link>
            <Link className="button outline" href="/admin">
              Open admin panel
            </Link>
          </div>
        </header>
        <div className="cards">
          {[
            [
              "Ask",
              "Track, change, cancel or request a refund in plain words.",
            ],
            [
              "Agent checks",
              "It verifies ownership, live status and company rules.",
            ],
            [
              "Act or approve",
              "Low risk runs at once. High risk waits for a manager.",
            ],
          ].map(([title, body]) => (
            <section key={title}>
              <Icon
                name={
                  title === "Ask"
                    ? "Support chat"
                    : title === "Agent checks"
                      ? "Admin"
                      : "Approvals"
                }
              />
              <h2>{title}</h2>
              <p>{body}</p>
            </section>
          ))}
        </div>
      </main>
    </div>
  );
}
