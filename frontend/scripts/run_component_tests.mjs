import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");
const tmpBase = path.join(frontendRoot, "node_modules", ".tmp");
mkdirSync(tmpBase, { recursive: true });
const outDir = mkdtempSync(path.join(tmpBase, "heatshield-fe-test-"));
const entryPoints = [
  path.join(frontendRoot, "tests", "component_states.test.tsx"),
  path.join(frontendRoot, "tests", "interactive_behavior.test.tsx"),
  path.join(frontendRoot, "tests", "accessibility.test.tsx"),
];

try {
  await build({
    entryPoints,
    outdir: outDir,
    outExtension: { ".js": ".mjs" },
    bundle: true,
    platform: "node",
    format: "esm",
    jsx: "automatic",
    packages: "external",
    define: {
      "import.meta.env": JSON.stringify({ VITE_API_BASE_URL: "/api/v1" }),
    },
  });

  const outFiles = [
    path.join(outDir, "component_states.test.mjs"),
    path.join(outDir, "interactive_behavior.test.mjs"),
    path.join(outDir, "accessibility.test.mjs"),
  ];
  const result = spawnSync(process.execPath, ["--test", ...outFiles], {
    stdio: "inherit",
    cwd: frontendRoot,
  });
  process.exitCode = result.status ?? 1;
} finally {
  rmSync(outDir, { recursive: true, force: true });
}
