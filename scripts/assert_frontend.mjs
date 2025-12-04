#!/usr/bin/env node
/**
 * ForgeRange Agentic Harness v1 – Frontend Assertion Tool
 *
 * Runs:
 *   - npm run lint
 *   - npm run type-check
 *
 * Usage:
 *   node scripts/assert_frontend.mjs
 */

import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Adjust if your frontend dir is named differently
const frontendDir = path.resolve(__dirname, "..", "frontend");

function run(command) {
  console.log(`\n> (${frontendDir}) $ ${command}`);
  execSync(command, {
    cwd: frontendDir,
    stdio: "inherit",
  });
}

function main() {
  console.log("🎨 ForgeRange Agentic Harness v1 – Frontend Assertions");

  try {
    // You can either call lint + type-check separately:
    //   run("npm run lint");
    //   run("npm run type-check");
    // or just a single combined script:
    run("npm run check:frontend");

    console.log("\n✅ Frontend assertion checks passed.");
  } catch (err) {
    console.error("\n❌ Frontend assertion checks failed.");
    process.exit(1);
  }
}

main();
