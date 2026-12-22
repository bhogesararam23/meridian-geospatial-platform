// Local demo only. Production `npm run build` does not copy this page.
import { copyFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "dev", "compare.html");
const dest = join(root, "dist", "compare.html");
if (!existsSync(src)) {
  throw new Error("renderer/dev/compare.html is missing");
}
copyFileSync(src, dest);
console.log("copied renderer/dev/compare.html into dist/ for local demo");
