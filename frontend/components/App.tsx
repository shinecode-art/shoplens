"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  createSample,
  createShop,
  deleteShop,
  getShop,
  inspect,
  type Inspection,
  type Mapping,
  type Shop,
} from "@/lib/api";
import Dashboard from "./Dashboard";
import Mapper from "./Mapper";

type View =
  | { name: "start" }
  | { name: "loading" }
  | { name: "mapping"; file: File; found: Inspection }
  | { name: "shop"; shop: Shop };

const MAX_BYTES = 10 * 1024 * 1024;
const messageOf = (cause: unknown) => (cause instanceof ApiError ? cause.message : "Something went wrong. Please try again.");

export default function App() {
  const [view, setView] = useState<View>({ name: "start" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);

  function showStart(message = "") {
    window.history.replaceState(null, "", window.location.pathname);
    setView({ name: "start" });
    setError(message);
  }

  function showShop(shop: Shop) {
    window.history.replaceState(null, "", `#${shop.id}`);
    setView({ name: "shop", shop });
    window.scrollTo(0, 0);
  }

  // The upload id lives after the # so a reload finds it again. Browsers never send that part to a server.
  useEffect(() => {
    const id = window.location.hash.slice(1);
    if (!id) return;
    setView({ name: "loading" });
    getShop(id).then(showShop, (cause) => showStart(messageOf(cause)));
  }, []);

  /** Runs one request at a time and shows its error, leaving the current view in place. */
  async function attempt(work: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (cause) {
      setError(messageOf(cause));
    }
    setBusy(false);
  }

  const choose = (file: File) =>
    attempt(async () => {
      if (file.size > MAX_BYTES) throw new ApiError(413, "The file is larger than 10 MB.");
      setView({ name: "mapping", file, found: await inspect(file) });
    });
  const confirm = (file: File, mapping: Mapping) => attempt(async () => showShop(await createShop(file, mapping)));
  const sample = () => attempt(async () => showShop(await createSample()));
  const remove = (id: string) =>
    attempt(async () => {
      await deleteShop(id);
      showStart();
    });

  return (
    <>
      <header>
        <button type="button" className="brand" onClick={() => showStart()}>
          ShopLens
        </button>
      </header>
      <main>
        <div role="alert">{error && <p className="problem banner">{error}</p>}</div>

        {view.name === "start" && (
          <div className="start">
            <h1>See what your shop is really selling.</h1>
            <p className="lead">
              Upload the sales file from your online shop. You get clear charts, and you can ask questions in your own words.
              Every answer shows the SQL it came from.
            </p>
            <input
              ref={input}
              type="file"
              accept=".csv,.xlsx"
              hidden
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void choose(file);
              }}
            />
            <div className="actions">
              <button type="button" className="primary" disabled={busy} onClick={() => input.current?.click()}>
                {busy ? "Reading…" : "Choose a sales file"}
              </button>
              <button type="button" className="secondary" disabled={busy} onClick={sample}>
                Try an example shop
              </button>
            </div>
            <p className="note">CSV or .xlsx, up to 10 MB and 50,000 rows.</p>
            <p className="note">
              Only the date, product, money, quantity, order number and channel are kept, and they are deleted after 24 hours.
              Customer names, phone numbers and addresses are not stored.
            </p>
          </div>
        )}

        {view.name === "loading" && <p role="status">Opening your sales…</p>}

        {view.name === "mapping" && (
          <Mapper
            file={view.file.name}
            found={view.found}
            busy={busy}
            onConfirm={(mapping) => confirm(view.file, mapping)}
            onCancel={() => showStart()}
          />
        )}

        {view.name === "shop" && (
          <Dashboard key={view.shop.id} shop={view.shop} onDelete={() => remove(view.shop.id)} />
        )}
      </main>
    </>
  );
}
