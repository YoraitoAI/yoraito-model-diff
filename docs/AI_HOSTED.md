# The included AI (Yoraito AI): how the key stays off users' computers

Customers should be able to switch AI on and ask, using your OpenRouter credit, **without the key ever being on their
computer**. Anything inside an installer can be extracted, so the key lives on a small server you run (a Cloudflare
Worker in `proxy/`) and the app only knows that server's address.

```
Desktop app ──{system, prompt, install_id}──▶ proxy/worker.js ──adds key, fixed model, token cap──▶ OpenRouter
 (no key)                                      (key = Worker secret)
```

## What it limits

| Control | Where | Default |
|---|---|---|
| One fixed model, chosen by you | `MODEL` in `proxy/wrangler.toml` | none: you pick a cheap one |
| Longest reply | `MAX_TOKENS` | 600 |
| Questions per installation per day | `DAILY_PER_INSTALL` | 20 |
| Questions per network address per day | `DAILY_PER_IP` | 40 |
| Questions for everyone per day (total budget) | `DAILY_GLOBAL` | 500 |
| Off-topic use | A guard prompt the proxy puts in front of the app's own rules, and requests must look like the app's (a `<data>` block plus a question) | always on |
| Spending | A **credit limit on the OpenRouter key** (OpenRouter dashboard) | you set it |

Worst case for a day is roughly `DAILY_GLOBAL x (cost of one reply of MAX_TOKENS)`. Put the OpenRouter key's own limit
at or below what you are willing to lose.

## Deploy once

1. `cd proxy`
2. `npx wrangler kv namespace create USAGE`, then paste the id it prints into `wrangler.toml`.
3. Set `MODEL` in `wrangler.toml` (pick a cheap model from openrouter.ai/models).
4. `npx wrangler secret put OPENROUTER_API_KEY` and paste the key. It is stored by Cloudflare, not in any file.
5. `npx wrangler deploy`. It prints the Worker's `https://....workers.dev` address.
6. Put that address in `DEFAULT_PROXY_URL` in `src/yoraito_model_diff/ai_config.py` and rebuild the installer. (An
   address is not a secret.) To try it without rebuilding, put `YORAITO_AI_PROXY_URL=https://...` in
   `%LOCALAPPDATA%\Yoraito\.env`.
7. Create the OpenRouter key **with a credit limit**, and revoke and replace it if you ever suspect a leak: nothing on
   customers' computers has to change.

Test before you ship: `node --test proxy/worker.test.mjs` (no network, no real key).

## What users see

* The app has no key setting to fill in: AI switch on, ask. The chat header says **Yoraito AI**.
* At the daily limit the proxy's own sentence appears in the chat ("...used today's included AI questions... add your
  own key in AI settings"). Users who want more choose OpenRouter, OpenAI, Anthropic or Ollama in **AI settings**
  with their own key; that keeps working exactly as before and the included AI is not used.
* A user who picked **Off** in AI settings stays off.

## What is sent, and what is not

The same text as with any provider (see `AI_ASSISTANT.md` and the in-app **What is shared?**), but it now passes
through **your** server on its way to OpenRouter. Excel files themselves are never sent. The Worker does not store
prompts or answers; it only keeps three counters per day. Tell customers this in your privacy notice.

## Known limits

* The `install_id` is a random number the app makes up, so someone can fake many. The per-address and global limits
  are what hold the line; the per-installation limit is the fair-use limit for honest users.
* KV counters are not atomic: a burst can overshoot a limit by a few requests. If that matters, move the counters
  to a Durable Object.
* A determined person can send requests that look right and use the global allowance. They cannot read the key or
  spend more than the limits and the OpenRouter credit limit allow.
* If you later want per-customer limits or to cut off one customer, add a licence code or login and count by that.
