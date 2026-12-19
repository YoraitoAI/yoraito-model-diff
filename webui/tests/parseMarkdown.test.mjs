// Run from webui/:  node --test tests/parseMarkdown.test.mjs   (uses the esbuild that Vite already installs)
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { transformSync } from "esbuild";

const code = transformSync(readFileSync(new URL("../src/views/parseMarkdown.ts", import.meta.url), "utf8"), { loader: "ts", format: "esm" }).code;
const { parseMarkdown, parseInline } = await import("data:text/javascript;base64," + Buffer.from(code).toString("base64"));

test("a table becomes a table, with a cell per column", () => {
  const [b] = parseMarkdown("| Cell | Change | Impact |\n|---|---|---|\n| Calculations!B41 | formula | **High** |\n| Inputs!B5 | 0.25 -> 0.28 | Low |");
  assert.equal(b.k, "table");
  assert.equal(b.head.length, 3);
  assert.equal(b.rows.length, 2);
  assert.deepEqual(b.rows[0][2], [{ t: "b", v: "High" }]);
});

test("short rows are padded and the text around a table stays separate", () => {
  const blocks = parseMarkdown("Top changes:\n\n| A | B |\n|---|---|\n| 1 |\n\nThat is all.");
  assert.deepEqual(blocks.map((x) => x.k), ["p", "table", "p"]);
  assert.equal(blocks[1].rows[0].length, 2);
});

test("bold and code in a sentence, and the markers are not left behind", () => {
  assert.deepEqual(parseInline("The **riskiest** is `B41` now"), [
    { t: "text", v: "The " }, { t: "b", v: "riskiest" }, { t: "text", v: " is " }, { t: "code", v: "B41" }, { t: "text", v: " now" },
  ]);
});

test("numbered and bullet lists", () => {
  const blocks = parseMarkdown("1. one\n2. two\n\n- a\n- b");
  assert.deepEqual(blocks.map((x) => [x.k, x.items.length]), [["ol", 2], ["ul", 2]]);
});

test("a pipe in a normal sentence is not a table, and html stays plain text", () => {
  const [b] = parseMarkdown("a | b | c\n<img src=x onerror=alert(1)>");
  assert.equal(b.k, "p");
  assert.equal(b.lines[1][0].v, "<img src=x onerror=alert(1)>");
});

test("a table with no separator row is just text", () => {
  assert.equal(parseMarkdown("| a | b |\n| 1 | 2 |")[0].k, "p");
});
