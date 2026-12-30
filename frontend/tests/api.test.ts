import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";
import { ApiError, askQuestion, createShop, deleteShop, getShop, type Mapping } from "../lib/api.ts";

/** Answers the next calls without a server, and remembers what was sent. */
function answer(reply: () => Response) {
  const sent: { url: string; init?: RequestInit }[] = [];
  mock.method(globalThis, "fetch", async (url: string, init?: RequestInit) => {
    sent.push({ url, init });
    return reply();
  });
  return sent;
}
afterEach(() => mock.restoreAll());

const failsWith = (status: number, message: string) => (error: unknown) =>
  error instanceof ApiError && error.status === status && error.message === message;

test("a question is sent as JSON", async () => {
  const sent = answer(() => Response.json({ answerable: false }));
  assert.deepEqual(await askQuestion("shop1", "Best month?"), { answerable: false });
  assert.equal(sent[0].url, "/api/datasets/shop1/ask");
  assert.equal(sent[0].init?.method, "POST");
  assert.equal(sent[0].init?.body, '{"question":"Best month?"}');
});

test("a file is sent with the chosen columns", async () => {
  const sent = answer(() => Response.json({}, { status: 201 }));
  const mapping: Mapping = { sold_on: 0, product: 1, amount: 2, quantity: null, order_id: null, channel: null, status: null };
  await createShop(new File(["a,b,c"], "shop.csv"), mapping);
  const body = sent[0].init?.body as FormData;
  assert.equal((body.get("file") as File).name, "shop.csv");
  assert.deepEqual(JSON.parse(body.get("mapping") as string), mapping);
});

test("an id from the address bar cannot change the path", async () => {
  const sent = answer(() => Response.json({}));
  await getShop("../health?x");
  assert.equal(sent[0].url, "/api/datasets/..%2Fhealth%3Fx");
});

test("deleting gives nothing back", async () => {
  answer(() => new Response(null, { status: 204 }));
  assert.equal(await deleteShop("shop1"), undefined);
});

const GENERAL = "Something went wrong. Please try again.";

test("the server's own message is shown", async () => {
  answer(() => Response.json({ detail: "This upload does not exist or has expired." }, { status: 404 }));
  await assert.rejects(getShop("a"), failsWith(404, "This upload does not exist or has expired."));
});

test("a technical error becomes a general message", async () => {
  answer(() => Response.json({ detail: [{ msg: "technical" }] }, { status: 422 }));
  await assert.rejects(getShop("a"), failsWith(422, GENERAL));
});

test("an error page that is not JSON becomes a general message", async () => {
  answer(() => new Response("<h1>Bad gateway</h1>", { status: 502 }));
  await assert.rejects(getShop("a"), failsWith(502, GENERAL));
});

test("no connection is explained", async () => {
  answer(() => {
    throw new TypeError("fetch failed");
  });
  await assert.rejects(getShop("a"), failsWith(0, "The server could not be reached. Please try again."));
});
