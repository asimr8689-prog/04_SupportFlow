// Seeds a throw-away database, starts the real API and runs api.integration.ts against it.
// Set PYTHON to choose the interpreter (default: python).
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { delimiter, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const esbuild = createRequire(import.meta.url)("esbuild");
const frontend = join(dirname(fileURLToPath(import.meta.url)), "..");
const root = join(frontend, "..");
const python = process.env.PYTHON ?? "python";
const tmp = mkdtempSync(join(tmpdir(), "sf-int-"));
const port = "8765";
const env = {
  ...process.env,
  PYTHONPATH: [root, process.env.PYTHONPATH].filter(Boolean).join(delimiter),
  PYTHONDONTWRITEBYTECODE: "1",
  DATABASE_URL: `sqlite:///${join(tmp, "int.db").replaceAll("\\", "/")}`,
  SUPPORTFLOW_SECRET_KEY: "integration-secret-".repeat(3),
  SUPPORTFLOW_SEED_PASSWORD: "integration-only-password",
  SUPPORTFLOW_LOG_LEVEL: "WARNING",
};
let server;
let status = 1;
try {
  const seeded = spawnSync(python, ["-m", "supportflow.cli", "seed"], { cwd: tmp, env, stdio: "inherit" });
  if (seeded.status !== 0) throw new Error("seed failed");
  const bundle = join(tmp, "integration.cjs");
  await esbuild.build({ entryPoints: [join(frontend, "e2e", "api.integration.ts")], outfile: bundle, bundle: true, platform: "node", logLevel: "warning" });
  server = spawn(python, ["-m", "supportflow.api.server", "--port", port], { cwd: tmp, env, stdio: ["ignore", "inherit", "inherit"] });
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; ; i++) {
    try { if ((await fetch(`${base}/health`)).ok) break; } catch { /* starting */ }
    if (i > 100) throw new Error("API did not start");
    await new Promise((r) => setTimeout(r, 100));
  }
  status = spawnSync(process.execPath, [bundle], { stdio: "inherit", env: { ...env, SF_API: base, SF_PASSWORD: env.SUPPORTFLOW_SEED_PASSWORD } }).status ?? 1;
} finally {
  if (server) { const done = new Promise((r) => server.once("exit", r)); server.kill(); await done; }
  rmSync(tmp, { recursive: true, force: true });
}
process.exit(status);
