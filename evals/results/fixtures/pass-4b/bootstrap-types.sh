#!/bin/sh
# Reproduce the TypeScript 6 typing failure and verify the updated bootstrap recipe.
set -eu

repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
fixture=$(mktemp -d "${TMPDIR:-/tmp}/champ-pass4b-types.XXXXXXXX")
trap 'rm -rf "$fixture"' EXIT HUP INT TERM

python3 - "$repo" "$fixture" <<'PY'
import json
from pathlib import Path
import re
import subprocess
import sys

repo, fixture = map(Path, sys.argv[1:])
recipe = "skills/frameworks/next/app-router-discipline/references/bootstrap.md"
candidate = "83a97ac1c607b04f0a3ecd8e1c313a1cc0ed5681"
original = subprocess.check_output(
    ["git", "show", f"{candidate}:{recipe}"], cwd=repo, text=True
)
updated = (repo / recipe).read_text()
for label, source in [("before", original), ("after", updated)]:
    tsconfig = re.search(r'```json\n(\{\n  "compilerOptions".*?\n\})\n```', source, re.S)[1]
    (fixture / f"tsconfig.{label}.json").write_text(tsconfig + "\n")

bun = subprocess.check_output(["bun", "--version"], text=True).strip()
manifest = {
    "name": "champ-pass4b-ts-regression",
    "version": "1.0.0",
    "private": True,
    "packageManager": f"bun@{bun}",
    "devDependencies": {
        "@types/bun": "1.4.5",
        "@types/node": "26.6.11",
        "typescript": "6.0.3",
    },
}
(fixture / "package.json").write_text(json.dumps(manifest, indent=2) + "\n")
(fixture / "counter.test.ts").write_text(
    """import { expect, test } from "bun:test";

test("reads the Node process global and Bun version", () => {
  expect(process.versions.bun).toBe(Bun.version);
});
"""
)
PY

cd "$fixture"
: "${BUN_INSTALL_CACHE_DIR:=$fixture/cache}"
export BUN_INSTALL_CACHE_DIR
bun install --no-env-file
if bun --no-install --no-env-file node_modules/typescript/bin/tsc --noEmit --incremental false --project tsconfig.before.json >before.log 2>&1; then
  printf '%s\n' 'Expected the committed bootstrap example to fail with TypeScript 6.' >&2
  exit 1
fi
cat before.log
rg -q "TS2307: Cannot find module 'bun:test'" before.log
rg -q "TS2591: Cannot find name 'process'" before.log
rg -q "TS2868: Cannot find name 'Bun'" before.log

bun --no-install --no-env-file node_modules/typescript/bin/tsc --noEmit --incremental false --project tsconfig.after.json
bun --no-env-file test
printf '%s\n' 'PASS updated bootstrap example includes the ambient types for Node globals and Bun Test.'
