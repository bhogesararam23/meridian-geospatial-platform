// Build the static site into dist/: public/ + src/ + vendor/.
// The importmap in index.html maps "earcut" -> /vendor/earcut.js,
// so vendor must sit at the site root alongside src/.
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
// flatten public/* to dist root (index.html, compare.html)
for (const f of ["index.html", "compare.html"]) {
  const src = join(dist, "public", f);
  try { cpSync(src, join(dist, f)); } catch { /* optional page */ }
}
rmSync(join(dist, "public"), { recursive: true, force: true });
console.log("built dist/ — serve with: python -m http.server 8090 -d dist");
