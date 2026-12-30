import assert from "node:assert/strict";
import { test } from "node:test";
import type { Cell } from "../lib/api.ts";
import { axisTop, chartFor, formatCell, formatColumn, formatDate } from "../lib/format.ts";

const result = (rows: Cell[][], truncated = false) => ({ columns: ["label", "sales_rm"], rows, truncated });

test("money, numbers, text and empty cells are written differently", () => {
  assert.equal(formatCell(1234.5, "sales_rm"), "RM 1,234.50");
  assert.equal(formatCell(1234.5, "units"), "1,234.5");
  assert.equal(formatCell("Kaya", "product"), "Kaya");
  assert.equal(formatCell(null, "sales_rm"), "–");
  assert.equal(formatCell(0, "sales_rm"), "RM 0.00");
});

test("column names and dates are readable", () => {
  assert.equal(formatColumn("average_order_rm"), "Average order (RM)");
  assert.equal(formatColumn("units"), "Units");
  assert.equal(formatDate("2026-03"), "Mar 2026");
  assert.equal(formatDate("2026-03-04"), "4 Mar 2026");
});

test("a missing month keeps an empty place, also across a new year", () => {
  assert.deepEqual(chartFor(result([["2025-11", 10], ["2025-12", 20], ["2026-02", 5]])), {
    kind: "time",
    slots: [{ label: "Nov 2025", value: 10 }, { label: "Dec 2025", value: 20 }, null, { label: "Feb 2026", value: 5 }],
  });
});

test("days are put in order, with gaps", () => {
  assert.deepEqual(chartFor(result([["2026-03-02", 1], ["2026-02-27", 2], ["2026-02-28", 3]])), {
    kind: "time",
    slots: [{ label: "27 Feb 2026", value: 2 }, { label: "28 Feb 2026", value: 3 }, null, { label: "2 Mar 2026", value: 1 }],
  });
});

test("other labels become bars, up to 15", () => {
  const bars = (count: number) => result(Array.from({ length: count }, (_, i) => [`Product ${i}`, i]));
  assert.equal(chartFor(bars(15))?.kind, "bars");
  assert.equal(chartFor(bars(16)), null);
});

test("a result that cannot be drawn honestly is only a table", () => {
  const good: Cell[][] = [["Kaya", 1], ["Kopi", 2]];
  assert.ok(chartFor(result(good)));
  assert.equal(chartFor(result(good, true)), null, "rows are missing");
  assert.equal(chartFor(result([["Kaya", 1]])), null, "one row");
  assert.equal(chartFor(result([["Kaya", 1], ["Kopi", -2]])), null, "below zero");
  assert.equal(chartFor(result([["Kaya", 1], ["Kopi", null]])), null, "an empty value");
  assert.equal(chartFor(result([["Kaya", 1], ["Kaya", 2]])), null, "the same label twice");
  assert.equal(chartFor(result([["2020-01", 1], ["2026-01", 2]])), null, "too long a time");
  assert.equal(chartFor({ columns: ["a", "b", "c"], rows: [["x", 1, 2], ["y", 1, 2]], truncated: false }), null, "three columns");
});

test("the top of the axis is a round number that fits the largest value", () => {
  for (const [largest, top] of [[0, 1], [1, 1], [7, 8], [10, 10], [101, 200], [950, 1000], [4200, 5000]]) assert.equal(axisTop(largest), top);
  for (const largest of [0.3, 0.7, 33.33, 14222.9]) assert.ok(axisTop(largest) >= largest);
});
