#!/bin/bash
# Recheck the fresh agent's app from an ordinary isolated checkout.
set -euo pipefail
app_source=$(cd "$1" && pwd -P)
bun_path=$(cd "$(dirname "$2")" && pwd -P)
fixture=$(mktemp -d "${TMPDIR:-/tmp}/pass4b-bootstrap.XXXXXXXX")
trap 'rm -rf "$fixture"' EXIT
mkdir "$fixture/app" "$fixture/cache"
cd "$fixture/app"
tar -C "$app_source" --exclude './.git' --exclude './.agents' --exclude './.next' \
  --exclude './node_modules' --exclude './next-env.d.ts' --exclude './.husky/_' -cf - . | tar -xf -
export PATH="$bun_path:/usr/bin:/bin:/usr/sbin:/sbin"
export BUN_INSTALL_CACHE_DIR="$fixture/cache" NEXT_TELEMETRY_DISABLED=1
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export NEXT_PUBLIC_SITE_ORIGIN=https://pass4b-bootstrap.example.invalid NEXT_PUBLIC_APP_VERSION=0.1.0
unset HUSKY NODE_ENV APP_SIGNING_KEY APP_LOG_LEVEL

bun --version
bun --no-env-file -e '
  const manifest = require("./package.json");
  if (manifest.packageManager !== "bun@" + Bun.version) process.exit(1);
  console.log(manifest.packageManager, manifest.dependencies.next, manifest.devDependencies.eslint);
'
test -f bun.lock && test ! -e package-lock.json && test ! -e pnpm-lock.yaml && test ! -e yarn.lock
test -f AGENTS.md && test -f README.md && test -f CHANGELOG.md
test -d app && test ! -e src/app
test -f src/modules/pickup-windows/index.ts
test -f src/components/shadcn/button.tsx && test -f src/components/ui/navigation-button.tsx
test ! -e .github/workflows && test ! -e .gitlab-ci.yml && test ! -e vercel.json && test ! -e Dockerfile
printf '%s\n' 'PASS topology, registry and shared UI, docs, one lock and no default hosted automation'
lock_before=$(shasum -a 256 bun.lock)

git init -q -b develop
git config user.name "Pass 4B Fixture"
git config user.email fixture@example.invalid
HUSKY=0 bun install --registry https://registry.npmjs.org --production --frozen-lockfile
test -d node_modules/next && test ! -d node_modules/eslint
test -z "$(git config --get core.hooksPath || true)"
printf '%s\n' 'PASS production-only install from clean dependency state'

rm -r node_modules
bun install --registry https://registry.npmjs.org --frozen-lockfile
test "$(git config --get core.hooksPath)" = '.husky/_'
test "$lock_before" = "$(shasum -a 256 bun.lock)"
printf '%s\n' 'PASS frozen full install and actual local hook activation'

if bun run check-types; then
  printf '%s\n' 'FAIL absent generated types should block'
  exit 1
fi
bun --bun next typegen
bun run check
git add .
git commit -qm ':sparkles: feat: add the fixture pickup schedule'
bun --no-install --no-env-file scripts/git-gates.mjs prepare-checkout
test -f node_modules/.champ-checkout.json

mkdir -p .next/dev/types
printf '%s\n' 'export const staleDevType: never = true;' > .next/dev/types/stale.ts
git init --bare -q "$fixture/remote.git"
git remote add origin "$fixture/remote.git"
receipt_before=$(shasum -a 256 node_modules/.champ-checkout.json)
git push origin 'HEAD:refs/heads/develop'
test "$receipt_before" = "$(shasum -a 256 node_modules/.champ-checkout.json)"
test "$(git ls-remote origin refs/heads/develop | cut -f 1)" = "$(git rev-parse HEAD)"
test -z "$(git status --porcelain)"
printf '%s\n' 'PASS real Next typegen receipt, stale dev types excluded, exact prepared Git push'

bun run build
printf '%s\n' 'PASS independent production build'
