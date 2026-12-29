"use client";

import { useRef, useState } from "react";
import { ApiError, askQuestion, runQuery, type Answer, type Result, type Shop } from "@/lib/api";
import { formatDate, formatMoney, formatNumber } from "@/lib/format";
import ResultView from "./ResultView";

const list = (counts: Record<string, number>) =>
  Object.entries(counts)
    .map(([reason, count]) => `${reason} (${formatNumber(count)})`)
    .join(", ");
const messageOf = (cause: unknown) => (cause instanceof ApiError ? cause.message : "Something went wrong. Please try again.");

export default function Dashboard({ shop, onDelete }: { shop: Shop; onDelete: () => void }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<(Answer & { question: string }) | null>(null);
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState("");

  const [sql, setSql] = useState(shop.cards[0].sql);
  const [output, setOutput] = useState<{ sql: string; result: Result } | null>(null);
  const [running, setRunning] = useState(false);
  const [sqlError, setSqlError] = useState("");
  const editor = useRef<HTMLTextAreaElement>(null);

  const { imported, skipped, excluded, dates_assumed_day_first: assumed } = shop.report;

  async function ask() {
    setAsking(true);
    setAskError("");
    setAnswer(null);
    try {
      setAnswer({ ...(await askQuestion(shop.id, question)), question });
    } catch (cause) {
      setAskError(messageOf(cause));
    }
    setAsking(false);
  }

  async function run() {
    setRunning(true);
    setSqlError("");
    try {
      setOutput({ sql, result: await runQuery(shop.id, sql) });
    } catch (cause) {
      setOutput(null);
      setSqlError(messageOf(cause));
    }
    setRunning(false);
  }

  function edit(text: string) {
    setSql(text);
    setOutput(null);
    setSqlError("");
    editor.current?.focus();
  }

  return (
    <>
      <section className="top">
        <div>
          <h1>{shop.name}</h1>
          <p className="soft">
            {formatDate(shop.first_date)} to {formatDate(shop.last_date)}
          </p>
          <p className="hero">{formatMoney(shop.summary.sales)}</p>
          <p className="soft">
            from {formatNumber(shop.summary.orders)} orders, {formatMoney(shop.summary.average_order)} each on average
          </p>
        </div>
        <div className="import">
          <h2>What was counted</h2>
          <ul>
            <li>{formatNumber(imported)} rows were used.</li>
            {Object.keys(excluded).length > 0 && <li>Left out because of their status: {list(excluded)}.</li>}
            {Object.keys(skipped).length > 0 && <li className="problem">Could not be read: {list(skipped)}.</li>}
            {assumed && <li className="problem">Dates such as 03/04 were read as 3 April. Check that this is right.</li>}
          </ul>
        </div>
      </section>

      <section className="ask">
        <h2>
          <label htmlFor="question">Ask about your sales</label>
        </h2>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void ask();
          }}
        >
          <input
            id="question"
            value={question}
            minLength={3}
            maxLength={500}
            required
            placeholder="Which product sold best on weekends?"
            onChange={(event) => setQuestion(event.target.value)}
          />
          <button type="submit" className="primary" disabled={asking}>
            {asking ? "Working…" : "Ask"}
          </button>
        </form>
        <p className="note">
          Any language works. Your question, the dates covered and your channel names go to Anthropic, the AI provider. Your
          sales rows do not.
        </p>
        <div aria-live="polite">
          {askError && <p className="problem">{askError}</p>}
          {answer && (
            <article className="card">
              <h3>{answer.question}</h3>
              <p>{answer.explanation}</p>
              {answer.result && (
                <ResultView result={answer.result} sql={answer.sql} onEdit={() => edit(answer.sql)} />
              )}
            </article>
          )}
        </div>
      </section>

      <section className="cards">
        {shop.cards.map((card) => (
          <article key={card.title} className="card">
            <h2>{card.title}</h2>
            <ResultView result={card.result} sql={card.sql} onEdit={() => edit(card.sql)} />
          </article>
        ))}
      </section>

      <section className="editor">
        <h2>
          <label htmlFor="sql">Write your own SQL</label>
        </h2>
        <p className="soft">
          There is one table, <code>sales</code>, with <code>order_id</code>, <code>sold_on</code>, <code>product</code>,{" "}
          <code>quantity</code>, <code>amount</code> and <code>channel</code>. It can be read but not changed.
        </p>
        <textarea
          id="sql"
          ref={editor}
          value={sql}
          rows={6}
          maxLength={4000}
          spellCheck={false}
          onChange={(event) => setSql(event.target.value)}
        />
        <button type="button" className="primary" onClick={run} disabled={running || !sql.trim()}>
          {running ? "Running…" : "Run"}
        </button>
        <div aria-live="polite">
          {sqlError && <p className="problem">{sqlError}</p>}
          {output && (
            <div className="card">
              <ResultView result={output.result} sql={output.sql} />
            </div>
          )}
        </div>
      </section>

      <p className="remove">
        This upload is deleted after 24 hours.{" "}
        <button type="button" className="link" onClick={onDelete}>
          Delete it now
        </button>
      </p>
    </>
  );
}
