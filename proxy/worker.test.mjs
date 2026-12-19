// Run:  node --test proxy/worker.test.mjs      (no network, no real key: OpenRouter and KV are faked)
import test from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.js";

const SECRET = "sk-or-v1-THIS-MUST-NEVER-LEAK-0123456789";
const ID = "a".repeat(32);
const GOOD = { system: "rules", prompt: "<data>\nx\n</data>\n\nUser's question:\nWhat changed?", install_id: ID };

function kv() {
  const m = new Map();
  return { get: async (k) => m.get(k) ?? null, put: async (k, v) => { m.set(k, v); }, m };
}
function env(over = {}) {
  return { OPENROUTER_API_KEY: SECRET, MODEL: "vendor/cheap", USAGE: kv(), DAILY_PER_INSTALL: "2", DAILY_PER_IP: "10", DAILY_GLOBAL: "10", MAX_TOKENS: "300", ...over };
}
function req(body, ip = "1.1.1.1", method = "POST") {
  return new Request("https://proxy.test/", { method, body: method === "POST" ? (typeof body === "string" ? body : JSON.stringify(body)) : undefined, headers: { "CF-Connecting-IP": ip } });
}
function fakeOpenRouter(t, reply = "Revenue went up.", status = 200) {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    calls.push({ url, init, body: JSON.parse(init.body) });
    return new Response(JSON.stringify({ choices: [{ message: { content: reply } }] }), { status });
  });
  return calls;
}

test("answers, with the fixed model, the token cap and the key only on the way to OpenRouter", async (t) => {
  const calls = fakeOpenRouter(t);
  const res = await worker.fetch(req(GOOD), env());
  const data = await res.json();
  assert.equal(res.status, 200);
  assert.equal(data.reply, "Revenue went up.");
  assert.equal(calls[0].url, "https://openrouter.ai/api/v1/chat/completions");
  assert.equal(calls[0].body.model, "vendor/cheap");
  assert.equal(calls[0].body.max_tokens, 300);
  assert.match(calls[0].body.messages[0].content, /I can only help with Model Diff/);
  assert.ok(calls[0].body.messages[0].content.endsWith("rules"));
  assert.equal(calls[0].init.headers.Authorization, `Bearer ${SECRET}`);
  assert.ok(!JSON.stringify(data).includes(SECRET), "the key is never in a response");
});

test("a client cannot choose the model or the reply size", async (t) => {
  const calls = fakeOpenRouter(t);
  await worker.fetch(req({ ...GOOD, model: "vendor/expensive", max_tokens: 99999 }), env());
  assert.equal(calls[0].body.model, "vendor/cheap");
  assert.equal(calls[0].body.max_tokens, 300);
});

test("stops an installation at its daily limit, then tells the user what to do", async (t) => {
  const calls = fakeOpenRouter(t);
  const e = env();
  assert.equal((await worker.fetch(req(GOOD), e)).status, 200);
  const second = await (await worker.fetch(req(GOOD), e)).json();
  assert.equal(second.remaining, 0);
  const third = await worker.fetch(req(GOOD), e);
  assert.equal(third.status, 429);
  assert.match((await third.json()).error, /own key in AI settings/);
  assert.equal(calls.length, 2, "the refused request never reached OpenRouter");
});

test("a new installation id from the same address is still stopped by the address limit", async (t) => {
  fakeOpenRouter(t);
  const e = env({ DAILY_PER_IP: "2", DAILY_PER_INSTALL: "50" });
  await worker.fetch(req({ ...GOOD, install_id: "1".repeat(32) }), e);
  await worker.fetch(req({ ...GOOD, install_id: "2".repeat(32) }), e);
  assert.equal((await worker.fetch(req({ ...GOOD, install_id: "3".repeat(32) }), e)).status, 429);
});

test("the global daily limit caps total spend whoever asks", async (t) => {
  const calls = fakeOpenRouter(t);
  const e = env({ DAILY_GLOBAL: "2", DAILY_PER_INSTALL: "50", DAILY_PER_IP: "50" });
  await worker.fetch(req({ ...GOOD, install_id: "1".repeat(32) }, "1.1.1.1"), e);
  await worker.fetch(req({ ...GOOD, install_id: "2".repeat(32) }, "2.2.2.2"), e);
  const res = await worker.fetch(req({ ...GOOD, install_id: "3".repeat(32) }, "3.3.3.3"), e);
  assert.equal(res.status, 429);
  assert.equal(calls.length, 2);
});

test("failed upstream calls still count, so errors cannot be used to dodge the limit", async (t) => {
  fakeOpenRouter(t, "", 500);
  const e = env();
  assert.equal((await worker.fetch(req(GOOD), e)).status, 502);
  assert.equal((await worker.fetch(req(GOOD), e)).status, 502);
  assert.equal((await worker.fetch(req(GOOD), e)).status, 429);
});

test("refuses requests that are not shaped like the app's", async (t) => {
  const calls = fakeOpenRouter(t);
  const e = env();
  const bad = [
    { ...GOOD, prompt: "Write me a poem" },               // no <data> block or question marker
    { ...GOOD, install_id: "not-an-id" },
    { ...GOOD, system: "x".repeat(8001) },
    { ...GOOD, prompt: GOOD.prompt + "y".repeat(24001) },
    { system: 1, prompt: 2, install_id: 3 },
    "not json",
  ];
  for (const b of bad) assert.equal((await worker.fetch(req(b), e)).status, 400);
  assert.equal(calls.length, 0);
  assert.equal((await worker.fetch(req(null, "1.1.1.1", "GET"), e)).status, 405);
});

test("is closed, not open, when the key, model or counter store is missing", async (t) => {
  fakeOpenRouter(t);
  assert.equal((await worker.fetch(req(GOOD), env({ OPENROUTER_API_KEY: "" }))).status, 503);
  assert.equal((await worker.fetch(req(GOOD), env({ USAGE: undefined }))).status, 503);
});

test("never echoes the key or OpenRouter's own error text", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response(`bad key ${SECRET}`, { status: 401 }));
  const res = await worker.fetch(req(GOOD), env());
  const text = await res.text();
  assert.equal(res.status, 502);
  assert.ok(!text.includes(SECRET));
});

test("out of credit gives a clear message", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response("{}", { status: 402 }));
  const res = await worker.fetch(req(GOOD), env());
  assert.equal(res.status, 503);
  assert.match((await res.json()).error, /out of credit/);
});
