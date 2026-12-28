// Every script and stylesheet named in index.html exists.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";

const web = new URL("../../web/", import.meta.url);

test("every script and stylesheet in index.html exists", () => {
  const html = readFileSync(new URL("index.html", web), "utf8");
  const files = [...html.matchAll(/<(?:script|link)\b[^>]*?(?:src|href)="([^"]+)"/g)]
    .map((match) => match[1]);
  assert.ok(files.some((file) => file.endsWith(".js")), "no script found");
  for (const file of files) assert.ok(existsSync(new URL(file, web)), `${file} is missing`);
});
