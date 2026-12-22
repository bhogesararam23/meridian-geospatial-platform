import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, out);
    else out.push(path);
  }
  return out;
}

test("production build ships no third-party script or style URLs", () => {
  execFileSync(process.execPath, [join(root, "scripts", "build.mjs")], { cwd: root });
  const dist = join(root, "dist");
  assert.equal(statSync(join(dist, "index.html")).isFile(), true);
  assert.throws(() => statSync(join(dist, "compare.html")));

  const offenders = [];
  for (const file of walk(dist)) {
    const rel = relative(dist, file).replaceAll("\\", "/");
    if (rel === "config.js" || rel === "config.example.js") continue;
    if (!/\.(html|js|css)$/i.test(file)) continue;
    const text = readFileSync(file, "utf8");
    if (/https:\/\//i.test(text) && /(src|href)\s*=\s*["']https:\/\//i.test(text)) {
      offenders.push(rel);
    }
    if (/unpkg\.com/i.test(text)) offenders.push(rel);
  }
  assert.deepEqual(offenders, []);
});
