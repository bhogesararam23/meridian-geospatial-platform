// Build the static site into dist/: public/ + src/ + vendor/.
// src/geometry.js imports "../vendor/earcut.js", so vendor must sit at
// the site root alongside src/ (no import map — browsers only implement
// inline import maps, which script-src 'self' forbids).
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const dist = join(root, "dist");

rmSync(dist, { recursive: true, force: true });
mkdirSync(dist, { recursive: true });
for (const d of ["public", "src", "vendor"]) {
  cpSync(join(root, d), join(dist, d), { recursive: true });
}
// flatten public/* to dist root (index.html, config.js, …).
// renderer/dev/ is not copied: compare.html is a local reference viewer.
import { readdirSync } from "node:fs";
for (const f of readdirSync(join(dist, "public"))) {
  cpSync(join(dist, "public", f), join(dist, f), { recursive: true });
}
rmSync(join(dist, "public"), { recursive: true, force: true });
console.log("built dist/ — serve with: python -m http.server 8090 -d dist");
