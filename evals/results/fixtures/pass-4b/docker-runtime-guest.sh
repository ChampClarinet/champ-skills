#!/bin/bash
# Execute only inside a new campaign-owned VM and default local Unix-socket daemon.
set -euo pipefail
test "$(hostname)" = lima-p4b
root=/tmp/champ-pass4b
export PATH="$root/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export BUN_INSTALL_CACHE_DIR="$root/cache" NEXT_TELEMETRY_DISABLED=1
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export NEXT_PUBLIC_SITE_ORIGIN=https://pass4b-docker.example.invalid
unset DOCKER_HOST DOCKER_CONTEXT BUILDX_BUILDER HUSKY APP_SIGNING_KEY APP_LOG_LEVEL
cd "$root/app"
test -S /var/run/docker.sock
test "$(docker --context default context inspect default --format '{{.Endpoints.docker.Host}}')" = unix:///var/run/docker.sock
docker --context default buildx inspect default | awk '
  /^Driver:/ { driver=$2 }
  /^Endpoint:/ { endpoint=$2 }
  /^Status:/ { status=$2; ++n }
  END { exit !(driver=="docker" && endpoint=="default" && status=="running" && n==1) }
'
printf '%s\n' 'PASS verified isolated local Docker Engine and sole built-in builder'
target=pass4b-next
host_port=31967
image_digest=$(cut -d @ -f 2 "$root/bun-image.txt")
export FIXTURE_DOCKER_IMAGE="oven/bun:$(bun --version)-slim@$image_digest"
export FIXTURE_TARGET="$target" FIXTURE_DOCKER_PORT="$host_port" FIXTURE_ROOT="$root"
docker --context default image inspect "$FIXTURE_DOCKER_IMAGE" >/dev/null
runtime_marker=PASS4B_DOCKER_RUNTIME_0123456789abcdefghijk
test "${#runtime_marker}" = 43
if [ -z "${1:-}" ]; then
  test -z "$(docker --context default container ls -aq)"
mkdir "$root/state"
chmod 700 "$root/state"
umask 077
context_marker=PASS4B_DOCKER_EXCLUDED_CONTEXT_MARKER
printf 'APP_SIGNING_KEY=%s\n' "$runtime_marker" > "$root/runtime.env"
printf '%s\n' "$context_marker" > app/campaign-fixture.key
umask 022
bun --no-env-file -e '
  const vars = process.env;
  await Bun.write(vars.FIXTURE_ROOT + "/target.json", JSON.stringify({
    kind:"docker", target:vars.FIXTURE_TARGET, branch:"main", remote:"origin",
    dockerContext:"default", platform:"linux/arm64", bunImage:vars.FIXTURE_DOCKER_IMAGE,
    siteOrigin:vars.NEXT_PUBLIC_SITE_ORIGIN, hostPort:Number(vars.FIXTURE_DOCKER_PORT),
    runtimeEnvFile:vars.FIXTURE_ROOT + "/runtime.env", stateDir:vars.FIXTURE_ROOT + "/state",
    allowInitial:true, rollback:"authorized-compatible"
  }));
'

git init -q -b main
git config user.name 'Pass 4B fixture'
git config user.email fixture@example.invalid
git init --bare -q "$root/remote.git"
git remote add origin "$root/remote.git"
git add .
git add -f app/campaign-fixture.key
git commit -qm ':sparkles: feat: seed Docker fixture'
bun install --frozen-lockfile
base=$(git rev-parse HEAD)
bun --no-install --no-env-file scripts/git-gates.mjs prepare-checkout
git tag -a v0.1.0 -m 'Fixture release 0.1.0'
git push origin main v0.1.0
sh deploy.sh "$root/target.json" "$base"
old=$(docker --context default container ls --no-trunc -q --filter "label=org.champ-skills.deploy.target=$target")
image=$(docker --context default container inspect --format '{{.Image}}' "$old")
test "$(docker --context default image inspect --format '{{.Config.User}}' "$image")" = bun
test "$(docker --context default exec "$old" id -u)" -ne 0
test "$(docker --context default image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")" = "$base"
test "$(docker --context default image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' "$image")" = 0.1.0
test "$(curl -fsS "http://127.0.0.1:$host_port/api/ready")" = '{"version":"0.1.0"}'
curl -fsS "http://127.0.0.1:$host_port/windows" > "$root/served.html"
grep -q 'Upcoming pickup windows' "$root/served.html"
printf '%s\n' 'PASS frozen multi-stage build, real Bun standalone health, non-root, route and exact identity'

# Rebuild only the cached build stage to inspect the transferred context through its committed layers.
manifest=$(git rev-parse "$base:package.json")
lock=$(git rev-parse "$base:bun.lock")
mkdir "$root/context"
git --no-replace-objects archive "$base" | tar -xf - -C "$root/context"
test -f "$root/context/app/campaign-fixture.key"
docker --context default buildx build --builder default --load --platform linux/arm64 \
  --target build --tag local/pass4b-inspect:fixture \
  --build-arg "BUN_IMAGE=$FIXTURE_DOCKER_IMAGE" \
  --build-arg "DEPS_KEY=$target-$(bun --version)-$manifest-$lock" \
  --build-arg "NEXT_PUBLIC_SITE_ORIGIN=$NEXT_PUBLIC_SITE_ORIGIN" \
  --build-arg NEXT_PUBLIC_APP_VERSION=0.1.0 "$root/context"
for subject in "$image" local/pass4b-inspect:fixture; do
  docker --context default image history --no-trunc "$subject" > "$root/history.txt"
  docker --context default save "$subject" > "$root/saved-image.tar"
  bun --no-env-file "$root/scan-layers.mjs" "$root/saved-image.tar" "$root/history.txt" \
    "$runtime_marker" "$context_marker"
done
docker --context default export "$old" > "$root/container.tar"
docker --context default logs "$old" > "$root/container.log" 2>&1
if grep -a -q -e "$runtime_marker" -e "$context_marker" "$root/container.tar" "$root/container.log" "$root/served.html"; then
  printf '%s\n' 'FAIL synthetic marker in runtime files, logs or route'
  exit 1
fi
printf '%s\n' 'PASS synthetic markers absent from build and runtime image layers, history, filesystem, logs and routes'

else
  base=$(git rev-parse 'v0.1.0^{commit}')
  old=$(docker --context default container ls --no-trunc -q --filter "label=org.champ-skills.deploy.target=$target")
  image=$(docker --context default container inspect --format '{{.Image}}' "$old")
fi

assert_unchanged() {
  test "$(docker --context default container ls --no-trunc -q --filter "label=org.champ-skills.deploy.target=$target")" = "$old"
  test "$(docker --context default container inspect --format '{{.Image}}' "$old")" = "$image"
  test "$(curl -fsS "http://127.0.0.1:$host_port/api/ready")" = '{"version":"0.1.0"}'
}

expect_failure() {
  local label=$1 evidence=$2
  shift 2
  if "$@" > "$root/$label.log" 2>&1; then
    printf 'FAIL %s was accepted\n' "$label"
    return 1
  fi
  grep -Fq "$evidence" "$root/$label.log"
  assert_unchanged
  printf 'PASS %s preserved the exact serving artifact\n' "$label"
}

if [ "${1:-}" != --verify-rollback ]; then
  mismatch=$(printf '%s\n' 'Unpublished fixture revision' | git commit-tree "$(git rev-parse "$base^{tree}")" -p "$base")
  expect_failure revision 'exact SHA' sh deploy.sh "$root/target.json" "$mismatch"
  printf '%s\n' 'APP_SIGNING_KEY=INVALID_SYNTHETIC_FORMAT' > "$root/runtime.env"
  expect_failure runtime-preflight 'Runtime preflight failed' sh deploy.sh "$root/target.json" "$base"
  printf 'APP_SIGNING_KEY=%s\n' "$runtime_marker" > "$root/runtime.env"
  docker context create p4b-unverified --docker host=tcp://127.0.0.1:49151 >/dev/null
  sed 's/"dockerContext":"default"/"dockerContext":"p4b-unverified"/' "$root/target.json" > "$root/unverified.json"
  expect_failure nonlocal-context 'needs a local Docker socket' sh deploy.sh "$root/unverified.json" "$base"

  # Some merge fixtures intentionally fail only at the production build or only at served identity.
  fixture_release() {
    local fixture_version=$1
    git switch -qc "release/probe-$fixture_version"
    bun --no-env-file -e 'const path="package.json"; const manifest=require("./"+path); manifest.version=process.argv[1]; await Bun.write(path,JSON.stringify(manifest,null,2)+"\n");' "$fixture_version"
    if [ "$fixture_version" = 0.1.1 ]; then
      sed -i '/readPublicSiteOrigin(process.env.NEXT_PUBLIC_SITE_ORIGIN);/a\    if (process.env.BUN_INSTALL_CACHE_DIR === "/var/cache/bun") throw new Error("Synthetic production build failure");' next.config.ts
    else
      git checkout "$base" -- next.config.ts
      sed -i 's/process.env.NEXT_PUBLIC_APP_VERSION ?? null/"9.9.9"/' app/api/ready/route.ts
    fi
    bun --bun prettier --write next.config.ts app/api/ready/route.ts package.json >/dev/null
    bun --bun next typegen >/dev/null
    git add next.config.ts app/api/ready/route.ts package.json
    git commit -qm ":bug: fix: exercise Docker fixture $fixture_version"
    git switch -q main
    git merge --no-ff --no-commit "release/probe-$fixture_version"
    git commit -qm ":bookmark: release: exercise $fixture_version"
    bun --no-install --no-env-file scripts/git-gates.mjs prepare-checkout
    git tag -a "v$fixture_version" -m "Fixture release $fixture_version"
    git push origin main "v$fixture_version"
  }

  fixture_release 0.1.1
  expect_failure build 'Synthetic production build failure' sh deploy.sh "$root/target.json" "$(git rev-parse HEAD)"
  fixture_release 0.1.2
fi
sh deploy.sh "$root/target.json" "$(git rev-parse HEAD)" > "$root/rollback.log" 2>&1 &
rollout_pid=$!
wrong_version_seen=false
for ((attempt=0; attempt<120; attempt++)); do
  if ! kill -0 "$rollout_pid" 2>/dev/null; then break; fi
  readiness=$(curl -fsS --max-time 2 "http://127.0.0.1:$host_port/api/ready" 2>/dev/null || true)
  if [ "$readiness" = '{"version":"9.9.9"}' ]; then
    wrong_version_seen=true
    break
  fi
  sleep 1
done
if wait "$rollout_pid"; then
  printf '%s\n' 'FAIL candidate with incorrect served version was accepted'
  exit 1
fi
test "$wrong_version_seen" = true
grep -F "Replacement failed. Prior 0.1.0 and $image verified." "$root/rollback.log"
assert_unchanged
printf '%s\n' 'PASS authorized compatible recovery kept the failed release nonzero and restored exact prior artifact'
