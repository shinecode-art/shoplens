"use client";

import { useState } from "react";
import { FIELDS, type Field, type Inspection, type Mapping } from "@/lib/api";
import { formatNumber } from "@/lib/format";

const LABELS: Record<Field, { name: string; hint: string; required?: boolean }> = {
  sold_on: { name: "Date of sale", hint: "", required: true },
  product: { name: "Product", hint: "", required: true },
  amount: { name: "Money received", hint: "The total for the row, not the price of one unit.", required: true },
  quantity: { name: "Quantity", hint: "" },
  order_id: { name: "Order number", hint: "Lets rows from the same order be counted once." },
  channel: { name: "Where it was sold", hint: "For example a marketplace, Instagram or a bazaar." },
  status: { name: "Order status", hint: "Cancelled, unpaid, returned and refunded rows are left out." },
};

interface Props {
  file: string;
  found: Inspection;
  busy: boolean;
  onConfirm: (mapping: Mapping) => void;
  onCancel: () => void;
}

export default function Mapper({ file, found, busy, onConfirm, onCancel }: Props) {
  const [mapping, setMapping] = useState(found.mapping);
  const missing = FIELDS.some((field) => LABELS[field].required && mapping[field] === null);
  const chosen = Object.values(mapping).filter((index) => index !== null);
  const repeated = new Set(chosen).size !== chosen.length;

  return (
    <form
      className="mapper"
      onSubmit={(event) => {
        event.preventDefault();
        onConfirm(mapping);
      }}
    >
      <h1>Check the columns</h1>
      <p className="lead">
        {file} has {formatNumber(found.rows)} rows. These are our best guesses, so please correct anything that is wrong.
      </p>
      <div className="fields">
        {FIELDS.map((field) => {
          const index = mapping[field];
          const example = index === null ? "" : found.preview.map((row) => row[index]).find(Boolean);
          return (
            <div key={field} className="field">
              <label htmlFor={field}>
                {LABELS[field].name}
                {!LABELS[field].required && <span> (optional)</span>}
              </label>
              <select
                id={field}
                value={index ?? ""}
                aria-describedby={`${field}-note`}
                onChange={(event) =>
                  setMapping({ ...mapping, [field]: event.target.value === "" ? null : Number(event.target.value) })
                }
              >
                <option value="">{LABELS[field].required ? "Choose a column" : "Not in this file"}</option>
                {found.headers.map((header, position) => (
                  <option key={position} value={position}>
                    {header || `Column ${position + 1}`}
                  </option>
                ))}
              </select>
              <p id={`${field}-note`} className="note">
                {[example && `Example: ${example}`, LABELS[field].hint].filter(Boolean).join(". ")}
              </p>
            </div>
          );
        })}
      </div>
      {repeated && <p className="problem">The same column is chosen twice.</p>}
      <div className="actions">
        <button type="submit" className="primary" disabled={missing || repeated || busy}>
          {busy ? "Importing…" : "Show my sales"}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
