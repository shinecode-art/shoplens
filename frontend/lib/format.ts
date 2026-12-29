import type { Cell, Result } from "./api";

const money = new Intl.NumberFormat("en-MY", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const plain = new Intl.NumberFormat("en-MY", { maximumFractionDigits: 2 });
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const formatMoney = (value: number) => `RM ${money.format(value)}`;
export const formatNumber = (value: number) => plain.format(value);

export function formatCell(value: Cell, column: string): string {
  if (value === null) return "–";
  if (typeof value === "string") return value;
  return column.endsWith("_rm") ? formatMoney(value) : formatNumber(value);
}

export function formatColumn(name: string): string {
  const text = name.replace(/_rm$/, " (RM)").replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "2026-03" becomes "Mar 2026", and "2026-03-04" becomes "4 Mar 2026". */
export function formatDate(value: string): string {
  const [year, month, day] = value.split("-").map(Number);
  return [day, MONTHS[month - 1], year].filter(Boolean).join(" ");
}

export interface Point {
  label: string;
  value: number;
}
export type Chart = { kind: "time"; slots: (Point | null)[] } | { kind: "bars"; points: Point[] };

const MAX_SLOTS = 62;
const MAX_BARS = 15;

/** Decides whether a result can be drawn honestly. When unsure, returns null and only the table is shown. */
export function chartFor({ columns, rows, truncated }: Result): Chart | null {
  if (columns.length !== 2 || rows.length < 2 || truncated) return null;
  const points: Point[] = [];
  for (const [label, value] of rows) {
    if (typeof label !== "string" || typeof value !== "number" || value < 0) return null;
    points.push({ label, value });
  }
  if (new Set(points.map((point) => point.label)).size !== points.length) return null;

  const monthly = points.every((point) => /^\d{4}-(0[1-9]|1[0-2])$/.test(point.label));
  const daily = points.every((point) => /^\d{4}-\d{2}-\d{2}$/.test(point.label));
  if (monthly || daily) {
    // Missing months or days keep an empty place, so the gaps are visible.
    const position = ({ label }: Point) => {
      const [year, month, day] = label.split("-").map(Number);
      return monthly ? year * 12 + month : Date.UTC(year, month - 1, day) / 86_400_000;
    };
    const places = points.map(position);
    const first = Math.min(...places);
    const length = Math.max(...places) - first + 1;
    if (!Number.isInteger(length) || length > MAX_SLOTS) return null;
    const slots: (Point | null)[] = Array(length).fill(null);
    points.forEach((point, index) => (slots[places[index] - first] = { ...point, label: formatDate(point.label) }));
    return { kind: "time", slots };
  }
  return points.length <= MAX_BARS ? { kind: "bars", points } : null;
}

/** A round number at or above the largest value, for the top of the axis. */
export function axisTop(largest: number): number {
  if (largest <= 0) return 1;
  const unit = 10 ** Math.floor(Math.log10(largest));
  return [1, 2, 3, 4, 5, 6, 8, 10].map((step) => step * unit).find((value) => value >= largest) ?? 10 * unit;
}
