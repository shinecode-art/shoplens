"use client";

import { useState } from "react";
import type { Result } from "@/lib/api";
import { axisTop, chartFor, formatCell, formatColumn, formatNumber, type Point } from "@/lib/format";

function TimeChart({ slots, column }: { slots: (Point | null)[]; column: string }) {
  const [active, setActive] = useState<number | null>(null);
  const top = axisTop(Math.max(...slots.map((slot) => slot?.value ?? 0)));
  const shown = active === null ? null : slots[active];
  const first = slots[0]?.label;
  const last = slots[slots.length - 1]?.label;

  return (
    <div className="time" onPointerLeave={() => setActive(null)}>
      <div className="axis" aria-hidden="true">
        {[top, top / 2, 0].map((tick) => (
          <span key={tick}>{formatNumber(tick)}</span>
        ))}
      </div>
      <div className="plot">
        {slots.map((slot, index) => (
          <div
            key={index}
            className="slot"
            tabIndex={slot ? 0 : undefined}
            role={slot ? "img" : undefined}
            aria-label={slot ? `${slot.label}: ${formatCell(slot.value, column)}` : undefined}
            onPointerEnter={() => setActive(slot ? index : null)}
            onFocus={() => setActive(slot ? index : null)}
            onBlur={() => setActive(null)}
          >
            {slot && <div className="column" style={{ height: `${(slot.value / top) * 100}%` }} />}
          </div>
        ))}
        {shown && active !== null && (
          <div
            className="tooltip"
            aria-hidden="true"
            style={{ left: `clamp(4.5rem, ${((active + 0.5) / slots.length) * 100}%, calc(100% - 4.5rem))` }}
          >
            <strong>{formatCell(shown.value, column)}</strong>
            <span>{shown.label}</span>
          </div>
        )}
      </div>
      <div className="ends" aria-hidden="true">
        <span>{first}</span>
        <span>{last}</span>
      </div>
    </div>
  );
}

function BarChart({ points, column }: { points: Point[]; column: string }) {
  const largest = Math.max(...points.map((point) => point.value), Number.MIN_VALUE);
  return (
    <ul className="bars">
      {points.map((point) => (
        <li key={point.label}>
          <span className="bar-label">{point.label}</span>
          <span className="bar-track">
            <span className="bar" style={{ width: `calc((100% - 7.5rem) * ${point.value / largest})` }} />
            <span className="bar-value">{formatCell(point.value, column)}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function Table({ result }: { result: Result }) {
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Result table">
      <table>
        <thead>
          <tr>
            {result.columns.map((name, index) => (
              <th key={index} className={typeof result.rows[0]?.[index] === "number" ? "number" : undefined}>
                {formatColumn(name)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, position) => (
                <td key={position} className={typeof cell === "number" ? "number" : undefined}>
                  {formatCell(cell, result.columns[position])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ResultView({ result, sql, onEdit }: { result: Result; sql: string; onEdit?: () => void }) {
  const chart = chartFor(result);
  const single = result.rows.length === 1 && result.columns.length === 1;
  return (
    <div className="result">
      {result.rows.length === 0 && <p>No rows matched.</p>}
      {single && <p className="figure">{formatCell(result.rows[0][0], result.columns[0])}</p>}
      {chart && <p className="measure">{formatColumn(result.columns[1])}</p>}
      {chart?.kind === "time" && <TimeChart slots={chart.slots} column={result.columns[1]} />}
      {chart?.kind === "bars" && <BarChart points={chart.points} column={result.columns[1]} />}
      {!chart && !single && result.rows.length > 0 && <Table result={result} />}
      {result.truncated && <p className="note">Only the first {result.rows.length} rows are shown.</p>}
      <div className="details">
        {chart && (
          <details>
            <summary>Table</summary>
            <Table result={result} />
          </details>
        )}
        <details>
          <summary>SQL behind this</summary>
          <pre tabIndex={0}>{sql}</pre>
          {onEdit && (
            <button type="button" className="link" onClick={onEdit}>
              Edit and run it
            </button>
          )}
        </details>
      </div>
    </div>
  );
}
