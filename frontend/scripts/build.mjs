// Bundles the app with esbuild. `--serve` starts a dev server on http://localhost:5173
// (the API's default allowed CORS origin).
import { copyFileSync, mkdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const esbuild = require("esbuild");
const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const dist = join(root, "dist");
const serve = process.argv.includes("--serve");

rmSync(dist, { recursive: true, force: true });
mkdirSync(dist, { recursive: true });
copyFileSync(join(root, "index.html"), join(dist, "index.html"));

const options = {
  absWorkingDir: root,
  entryPoints: { app: "src/main.tsx", styles: "src/styles.css" },
  outdir: "dist",
  bundle: true,
  format: "iife",
  jsx: "automatic",
  target: "es2022",
  minify: !serve,
  sourcemap: serve,
  legalComments: "eof",
  logLevel: "info",
  nodePaths: (process.env.NODE_PATH ?? "").split(process.platform === "win32" ? ";" : ":").filter(Boolean),
  define: { "process.env.NODE_ENV": JSON.stringify(serve ? "development" : "production") },
};
const app = { ...options, entryPoints: { app: "src/main.tsx" } };
const css = { ...options, entryPoints: { app: "src/styles.css" } };

if (serve) {
  const contexts = [await esbuild.context(app), await esbuild.context(css)];
  await Promise.all(contexts.map((c) => c.watch()));
  await contexts[0].serve({ servedir: "dist", host: "127.0.0.1", port: 5173 });
  console.log("SupportFlow frontend: http://localhost:5173");
} else {
  await esbuild.build(app);
  await esbuild.build(css);
}
