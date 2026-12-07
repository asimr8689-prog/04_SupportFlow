// Bundles tests/*.test.tsx with esbuild and runs them with Node's built-in test runner.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const esbuild = createRequire(import.meta.url)("esbuild");
const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = mkdtempSync(join(tmpdir(), "sf-tests-"));
const names = readdirSync(join(root, "tests")).filter((f) => /\.test\.tsx?$/.test(f));
await esbuild.build({
  absWorkingDir: root,
  entryPoints: names.map((n) => `tests/${n}`),
  outdir: out,
  outExtension: { ".js": ".cjs" },
  bundle: true,
  platform: "node",
  format: "cjs",
  jsx: "automatic",
  nodePaths: (process.env.NODE_PATH ?? "").split(process.platform === "win32" ? ";" : ":").filter(Boolean),
  logLevel: "warning",
});
const files = names.map((n) => join(out, n.replace(/\.tsx?$/, ".cjs")));
const result = spawnSync(process.execPath, ["--test", "--test-reporter=spec", ...files], {
  stdio: "inherit",
  env: { ...process.env, SF_ROOT: root },
});
rmSync(out, { recursive: true, force: true });
process.exit(result.status ?? 1);
