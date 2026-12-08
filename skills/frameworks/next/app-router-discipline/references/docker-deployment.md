# Next.js Docker deployment

Use for an approved self-hosted Docker target. Start from the [bootstrap recipe](bootstrap.md) and the [configuration and readiness example](configuration.md). Use `git-workflow` for release identity and `scope-discipline` for authorization. The examples assume one app per image and a host reverse proxy to a loopback port. SELEN's audited script supplies the exact-ref preflight and build-before-replacement ordering. Environment files, Compose configuration, and service replacement belong to the project.

## Image and build context

Merge `output: "standalone"` into `next.config.ts` for this target. Confirm that the selected Next.js version, native dependencies and pinned Bun runtime support standalone execution on the target platform. Next.js traces the server's runtime files. Copy its output, static assets, and public files explicitly. Start the assembled artifact with `bun --no-install --no-env-file server.js` from the standalone app root. If starting from the local build, copy `public/` and `.next/static/` into their corresponding paths under `.next/standalone/` first. Workspaces may need project-local tracing paths. Use an approved runtime exception if the traces or dependencies require one. [Next.js standalone output](https://nextjs.org/docs/app/api-reference/config/next-config-js/output)

Choose an official compatible slim Bun image with the exact project Bun version and a verified content digest for the target platform. Prefer the same OS family for build and execution. Keep the pin in project-local target config. The baseline cache is for lockfile-pinned public package downloads. The build receives only the sample's two public inputs. [Dockerfile mounts](https://docs.docker.com/reference/dockerfile/#run---mount)

```dockerfile
# syntax=docker/dockerfile:1
ARG BUN_IMAGE
FROM ${BUN_IMAGE} AS deps
USER root
WORKDIR /app
ARG TARGETPLATFORM
ARG DEPS_KEY
ENV HUSKY=0 BUN_INSTALL_CACHE_DIR=/var/cache/bun
COPY package.json bun.lock bunfig.toml ./
COPY .husky/install.mjs .husky/install.mjs
RUN test -n "$DEPS_KEY" && \
    test "bun@$(bun --version)" = \
      "$(bun --no-env-file -e 'process.stdout.write(require("./package.json").packageManager)')"
RUN --mount=type=cache,id=bun-${TARGETPLATFORM}-${DEPS_KEY},target=/var/cache/bun,sharing=locked \
    bun install --frozen-lockfile

FROM deps AS build
COPY . .
ARG NEXT_PUBLIC_SITE_ORIGIN
ARG NEXT_PUBLIC_APP_VERSION
RUN test -n "$NEXT_PUBLIC_SITE_ORIGIN" && test -n "$NEXT_PUBLIC_APP_VERSION" && \
    mkdir -p public && bun run build

FROM ${BUN_IMAGE} AS runtime
USER root
WORKDIR /app
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=bun:bun /app/.next/standalone ./
COPY --from=build --chown=bun:bun /app/.next/static ./.next/static
COPY --from=build --chown=bun:bun /app/public ./public
RUN mkdir -p .next/cache && chown bun:bun .next/cache
USER bun
EXPOSE 3000
HEALTHCHECK --interval=5s --timeout=4s --start-period=10s --retries=3 \
  CMD ["bun", "--no-install", "--no-env-file", "-e", "const r = await fetch('http://127.0.0.1:3000/api/ready', {signal: AbortSignal.timeout(3000)}); if (!r.ok) process.exitCode = 1"]
CMD ["bun", "--no-install", "--no-env-file", "server.js"]
```

```dockerignore
**
!Dockerfile
!.dockerignore
!package.json
!bun.lock
!bunfig.toml
!tsconfig*.json
!next.config.ts
!postcss.config.*
!.husky/
!.husky/install.mjs
!app/
!app/**
!src/
!src/**
!public/
!public/**
**/.git
**/.env
**/.env.*
**/.npmrc
**/*.pem
**/*.key
**/secrets
**/secrets/**
**/node_modules
**/.next
**/coverage
```

Keep the build allowlist narrow and add only tracked paths needed by the actual build. Keep server runtime files outside the repository and builder context. Neither Docker build args nor image environment settings are secret transport. Server secrets go to the running container through the approved host provider. Keep build and runtime configs separate. If a build truly needs a credential, mount it only on the consuming step with BuildKit `--secret`. For example, a private dependency install can replace the public cache step with the following. Keep private dependency caches and resulting build layers within the approved builder trust boundary. Avoid exporting secret-consuming caches, copying the mount, or logging its values. Next output and the runtime image must contain no credential. [Build secrets](https://docs.docker.com/build/building/secrets/)

```dockerfile
RUN --mount=type=secret,id=npmrc,target=/root/.npmrc,required=true \
    --mount=type=tmpfs,target=/var/cache/bun \
    bun install --frozen-lockfile
```

For that conditional step, supply `--secret id=npmrc,src=/server/owned/npmrc` to the build. Keep the authenticated input outside the context. Confirm that package or build scripts cannot copy the file or expose credentials. A secret mount protects transport into the build step and still requires safe code in that step.

## Host preparation

Use Git, a local Docker Engine with Buildx, and the project's pinned Bun. Copy the version resolver and [exact deployment source helper](../../../../engineering/git-workflow/references/release.md#exact-deployment-source). Prepare their frozen dependencies from the chosen revision. The deploy command builds from the verified Git snapshot and uses the prepared dependencies without installing or changing the checkout. Make the pinned base image available on the local Engine before preflight. The script uses the context's built-in single-node Docker builder and checks its driver, endpoint and status before sending the source. Keep the context and builder stable during rollout. The builder may access approved upstream base and dependency sources. Keep the app image local unless the project explicitly selects a registry. [Docker builder selection](https://docs.docker.com/build/builders/)

Keep the target JSON, runtime env file and existing state directory in server-owned storage outside the checkout. Use one immutable runtime input file revision for the attempt. Restrict access to the files, Docker daemon, and state directory. Keep the runtime file to Docker's supported `KEY=value` syntax and documented server settings. Keep host, port, and retention policy project-local. Keep historical containers and images until the operator has another verified recovery point. The example runs no migrations. Use `"rollback": "manual"` unless this release has explicit rollback authorization and compatibility with the current data, migrations and external state has been established.

```json
{
  "kind": "docker",
  "target": "sample-production",
  "branch": "main",
  "remote": "origin",
  "dockerContext": "default",
  "platform": "linux/amd64",
  "bunImage": "oven/bun:REPLACE_WITH_PROJECT_PIN-slim@sha256:REPLACE_WITH_DIGEST",
  "siteOrigin": "https://example.invalid",
  "hostPort": 3010,
  "runtimeEnvFile": "/srv/sample/config/runtime-REV.env",
  "stateDir": "/srv/sample/deploy-state",
  "allowInitial": false,
  "rollback": "manual"
}
```

Run the following entrypoint from the root of the prepared checkout, with the server-owned target file and explicitly authorized full release SHA. The reverse proxy must target the configured port and honor failed readiness. The script checks exact Git and tag evidence twice, including before replacement. A separate external routing check is required if a proxy or load balancer serves users.

```sh
#!/bin/sh
# deploy.sh
set -eu
exec bun --no-install --no-env-file scripts/deploy.mjs "$@"
```

```js
// scripts/deploy.mjs
import { spawnSync } from "node:child_process";
import {
  existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, renameSync, rmdirSync, rmSync,
  statSync, writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { basename, isAbsolute, join, sep } from "node:path";

import { readPublicSiteOrigin } from "../src/config/env.public.ts";
import {
  git, oidPattern, requireRemoteReleaseTag, resolveVersion,
} from "./release-version.mjs";
import { createReleaseSnapshot } from "./release-snapshot.mjs";

const targetLabel = "org.champ-skills.deploy.target";
const versionLabel = "org.opencontainers.image.version";
const revisionLabel = "org.opencontainers.image.revision";
const namePattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/u;
const imageIdPattern = /^sha256:[a-f0-9]{64}$/u;
const containerIdPattern = /^[a-f0-9]{64}$/u;
const root = realpathSync(process.cwd());

function exact(pattern, value) {
  return typeof value === "string" && pattern.exec(value)?.[0] === value;
}

function command(executable, args, { cwd, timeout, buildLog = false } = {}) {
  const result = spawnSync(executable, args, {
    cwd,
    timeout,
    killSignal: "SIGKILL",
    encoding: "utf8",
    stdio: ["ignore", buildLog ? "inherit" : "pipe", buildLog ? "inherit" : "pipe"],
  });
  if (result.error || result.status !== 0) {
    throw new Error(`${executable} ${args.slice(0, executable === "docker" ? 4 : 1).join(" ")} failed.`);
  }
  return result.stdout?.trim() ?? "";
}

function outsideCheckout(path, label, directory = false) {
  if (typeof path !== "string" || !isAbsolute(path)) throw new Error(`Invalid ${label} path.`);
  let resolved;
  try {
    resolved = realpathSync(path);
    const stat = statSync(resolved);
    if (directory ? !stat.isDirectory() : !stat.isFile()) throw new Error();
  } catch {
    throw new Error(`Unavailable ${label}.`);
  }
  if (resolved === root || resolved.startsWith(`${root}${sep}`)) {
    throw new Error(`${label} must be outside the checkout.`);
  }
  return resolved;
}

function readTarget(path) {
  const file = outsideCheckout(path, "deployment target");
  let target;
  try {
    target = JSON.parse(readFileSync(file, "utf8"));
  } catch {
    throw new Error("Invalid deployment target JSON.");
  }
  if (target?.kind !== "docker" || !exact(namePattern, target.target) ||
      !exact(/^(main|prod\/[a-z0-9]+(?:-[a-z0-9]+)*)$/u, target.branch) ||
      !exact(/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/u, target.remote) ||
      !exact(/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/u, target.dockerContext) ||
      !exact(/^linux\/(?:amd64|arm64)$/u, target.platform) ||
      !exact(/^oven\/bun:[0-9]+\.[0-9]+\.[0-9]+-slim@sha256:[a-f0-9]{64}$/u, target.bunImage) ||
      !Number.isInteger(target.hostPort) || target.hostPort < 1024 || target.hostPort > 65535 ||
      typeof target.allowInitial !== "boolean" ||
      !["manual", "authorized-compatible"].includes(target.rollback)) {
    throw new Error("Invalid or unapproved Docker target settings.");
  }
  return {
    ...target,
    siteOrigin: readPublicSiteOrigin(target.siteOrigin),
    runtimeEnvFile: outsideCheckout(target.runtimeEnvFile, "runtime environment"),
    stateDir: outsideCheckout(target.stateDir, "deployment state directory", true),
  };
}

function checkRelease(target, commit) {
  if (realpathSync(git(["rev-parse", "--show-toplevel"]).trimEnd()) !== root ||
      git(["symbolic-ref", "--short", "HEAD"]).trim() !== target.branch ||
      git(["rev-parse", "--verify", "HEAD"]).trim() !== commit) {
    throw new Error("Use the approved branch and exact SHA in the project root.");
  }
  if (git(["status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none"]) !== "") {
    throw new Error("Deployment requires a clean checkout.");
  }
  const ref = `refs/heads/${target.branch}`;
  if (git(["ls-remote", "--exit-code", "--refs", "--", target.remote, ref]).trim() !== `${commit}\t${ref}`) {
    throw new Error("The approved commit does not match the remote branch tip.");
  }
  const release = resolveVersion({ branch: target.branch, commit, release: true });
  requireRemoteReleaseTag(target.remote, release);
  return release;
}

function checkBun(target, commit) {
  const { packageManager } = JSON.parse(git(["show", `${commit}:package.json`]));
  const bun = process.versions.bun;
  if (packageManager !== `bun@${bun}` || !target.bunImage.startsWith(`oven/bun:${bun}-slim@`)) {
    throw new Error("Host Bun and the pinned base image must match packageManager.");
  }
}

function checkRuntime(docker, target, source) {
  try {
    const allowedKeys = new Set(["APP_SIGNING_KEY", "APP_LOG_LEVEL"]);
    for (const line of readFileSync(target.runtimeEnvFile, "utf8").split(/\r?\n/u)) {
      if (!line.trim() || line.trimStart().startsWith("#")) continue;
      const key = /^([A-Z_][A-Z0-9_]*)=/u.exec(line)?.[1];
      if (!allowedKeys.delete(key)) throw new Error();
    }
    docker([
      "run", "--rm", "--pull=never", "--network", "none", "--read-only",
      "--env-file", target.runtimeEnvFile,
      "--mount", `type=bind,source=${join(source, "src/config/env.server.schema.ts")},target=/check/env.server.schema.ts,readonly`,
      "--entrypoint", "bun", target.bunImage,
      "--no-install", "--no-env-file", "-e",
      'import { parseServerEnv } from "/check/env.server.schema.ts"; parseServerEnv(process.env);',
    ], { timeout: 20_000 });
  } catch {
    throw new Error("Runtime preflight failed. Check the allowed keys, value formats, and pinned base image.");
  }
}

function imageInfo(docker, image) {
  const format = `{{.Id}} {{index .Config.Labels "${versionLabel}"}} {{index .Config.Labels "${revisionLabel}"}}`;
  const [id, version, commit] = docker(["image", "inspect", "--format", format, image]).split(" ");
  if (!exact(imageIdPattern, id) || !exact(/^[0-9]+\.[0-9]+\.[0-9]+$/u, version) ||
      !exact(oidPattern(), commit)) throw new Error("Image lacks verified release identity labels.");
  return { image: id, commit, version };
}

function requireLocalBuilder(docker, context, socket) {
  const inspection = docker(["buildx", "inspect", context], { timeout: 20_000 });
  const field = (label) => [...inspection.matchAll(new RegExp(`^${label}:[ \\t]+(\\S+)[ \\t]*$`, "gm"))]
    .map((match) => match[1]);
  const [driver, ...otherDrivers] = field("Driver");
  const [endpoint, ...otherEndpoints] = field("Endpoint");
  const [status, ...otherStatuses] = field("Status");
  if (driver !== "docker" || otherDrivers.length ||
      (endpoint !== context && endpoint !== socket) || otherEndpoints.length ||
      status !== "running" || otherStatuses.length || /^Error:/mu.test(inspection)) {
    throw new Error("The target requires its running single-node Docker context builder.");
  }
}

function buildCandidate(docker, source, target, release, socket, verifySource) {
  const lock = git(["rev-parse", `${release.commit}:bun.lock`]).trim();
  const manifest = git(["rev-parse", `${release.commit}:package.json`]).trim();
  const tag = `local/${target.target}:${release.version}-${release.commit.slice(0, 12)}`;
  requireLocalBuilder(docker, target.dockerContext, socket);
  verifySource();
  docker([
    "buildx", "build", "--builder", target.dockerContext, "--load", "--platform", target.platform, "--tag", tag,
    "--build-arg", `BUN_IMAGE=${target.bunImage}`,
    "--build-arg", `DEPS_KEY=${target.target}-${process.versions.bun}-${manifest}-${lock}`,
    "--build-arg", `NEXT_PUBLIC_SITE_ORIGIN=${target.siteOrigin}`,
    "--build-arg", `NEXT_PUBLIC_APP_VERSION=${release.version}`,
    "--label", `${versionLabel}=${release.version}`,
    "--label", `${revisionLabel}=${release.commit}`, ".",
  ], { cwd: source, buildLog: true });

  const built = imageInfo(docker, tag);
  if (built.commit !== release.commit || built.version !== release.version) {
    throw new Error("Built image labels disagree with resolved release.");
  }
  return built;
}

async function verifyServing(docker, port, expected, duration = 60_000) {
  const deadline = performance.now() + duration;
  const format = "{{.Image}} {{.State.Running}} {{if .State.Health}}{{.State.Health.Status}}{{end}}";
  do {
    try {
      const state = docker(["container", "inspect", "--format", format, expected.container], {
        timeout: Math.max(1, Math.floor(Math.min(3_000, deadline - performance.now()))),
      });
      if (state === `${expected.image} true healthy`) {
        const response = await fetch(`http://127.0.0.1:${port}/api/ready`, {
          redirect: "error",
          signal: AbortSignal.timeout(Math.max(1, Math.floor(Math.min(3_000, deadline - performance.now())))),
        });
        if (response.ok && (await response.json()).version === expected.version) return;
      }
    } catch {
      // Retry without emitting response bodies, config values, or Docker stderr.
    }
    await Bun.sleep(Math.max(0, Math.min(1_000, deadline - performance.now())));
  } while (performance.now() < deadline);
  throw new Error(`Readiness, running image or served version could not be verified for ${expected.container}.`);
}

async function findPrevious(docker, target) {
  const selection = ["--filter", `label=${targetLabel}=${target.target}`, "--no-trunc", "--format", "{{.ID}}"];
  const running = docker(["container", "ls", ...selection]).split("\n").filter(Boolean);
  if (running.length === 0 && target.allowInitial && !docker(["container", "ls", "-a", ...selection])) {
    return null;
  }
  if (running.length !== 1 || !exact(containerIdPattern, running[0])) {
    throw new Error("Expected exactly one running target or an authorized empty first deployment.");
  }
  const [container] = running;
  const image = docker(["container", "inspect", "--format", "{{.Image}}", container]);
  if (!exact(imageIdPattern, image)) throw new Error("Previous image identity is unavailable.");
  const previous = { ...imageInfo(docker, image), container };
  await verifyServing(docker, target.hostPort, previous, 5_000);
  return previous;
}

async function deploy(target, commit, temp) {
  const docker = (args, options) => command("docker", ["--context", target.dockerContext, ...args], options);
  checkBun(target, commit);
  const release = checkRelease(target, commit);
  const socket = docker(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}", target.dockerContext]);
  if (!socket.startsWith("unix://")) throw new Error("The approved target needs a local Docker socket.");

  const source = join(temp, "source");
  const verifySource = createReleaseSnapshot(commit, source);
  if (!existsSync(join(source, ".dockerignore"))) {
    throw new Error("The committed build snapshot must include .dockerignore.");
  }
  checkRuntime(docker, target, source);
  const previous = await findPrevious(docker, target);
  if (previous?.commit === release.commit && previous.version === release.version) {
    console.log(`Already serving verified ${previous.version} ${previous.image}.`);
    return;
  }
  const built = buildCandidate(docker, source, target, release, socket, verifySource);

  const rechecked = checkRelease(target, commit);
  if (rechecked.version !== release.version || rechecked.tag !== release.tag) {
    throw new Error("Release identity changed during build.");
  }
  verifySource();
  checkRuntime(docker, target, source);
  const active = await findPrevious(docker, target);
  if (active?.container !== previous?.container) throw new Error("Running target changed during build.");

  const name = `${target.target}-${basename(temp)}`;
  const record = join(target.stateDir, `${name}.json`);
  const planned = { ...built, name };
  const evidence = { previous, candidate: planned, tag: release.tag };
  const recordOptions = { flag: "wx", mode: 0o600 };
  writeFileSync(record, JSON.stringify(evidence, null, 2), recordOptions);

  let candidate;
  try {
    const container = docker([
      "container", "create", "--name", name,
      "--label", `${targetLabel}=${target.target}`,
      "--restart", "unless-stopped",
      "--env-file", target.runtimeEnvFile,
      "--publish", `127.0.0.1:${target.hostPort}:3000`, built.image,
    ]);
    if (!exact(containerIdPattern, container)) throw new Error("Candidate container identity unavailable.");
    candidate = { ...planned, container };
    const updatedRecord = `${record}.tmp`;
    writeFileSync(updatedRecord, JSON.stringify({ ...evidence, candidate }, null, 2), recordOptions);
    renameSync(updatedRecord, record);
  } catch {
    throw new Error(`Candidate staging failed before service replacement. Evidence: ${record}`);
  }

  try {
    if (previous) docker(["container", "stop", "--time", "20", previous.container]);
    docker(["container", "start", candidate.container]);
    await verifyServing(docker, target.hostPort, candidate);
  } catch {
    if (!previous || target.rollback !== "authorized-compatible") {
      throw new Error(`Replacement failed. Recovery requires an operator. Evidence: ${record}`);
    }
    try {
      docker(["container", "rm", "--force", candidate.container]);
      const running = docker(["container", "inspect", "--format", "{{.State.Running}}", previous.container]);
      if (running !== "true") docker(["container", "start", previous.container]);
      await verifyServing(docker, target.hostPort, previous);
    } catch {
      throw new Error(`Replacement failed and recovery is unverified. Evidence: ${record}`);
    }
    throw new Error(`Replacement failed. Prior ${previous.version} and ${previous.image} verified. Evidence: ${record}`);
  }
  console.log(`Serving ${candidate.version} ${candidate.commit} ${candidate.image}. Evidence: ${record}`);
}

async function main() {
  const [file, commit, ...extra] = process.argv.slice(2);
  if (extra.length || !exact(oidPattern(), commit)) {
    throw new Error("Usage: ./deploy.sh /absolute/target.json FULL_RELEASE_SHA");
  }
  const target = readTarget(file);
  const lock = join(target.stateDir, `${target.target}.lock`);
  mkdirSync(lock);
  let temp;
  try {
    temp = mkdtempSync(join(tmpdir(), "next-deploy-"));
    await deploy(target, commit, temp);
  } finally {
    try {
      if (temp) rmSync(temp, { recursive: true, force: true });
    } catch {
      console.error(`Cleanup warning: could not remove deployment scratch directory ${temp}.`);
    }
    try {
      rmdirSync(lock);
    } catch {
      console.error(`Cleanup warning: could not remove deployment lock ${lock}.`);
    }
  }
}

try {
  await main();
} catch (error) {
  console.error(`Deploy failed: ${error.message}`);
  process.exitCode = 1;
}
```

The recovery record saves the planned container name, immutable image IDs, release identities, and the tag before candidate creation. It is updated with the candidate container ID before stopping the previous service. If staging is interrupted or that update fails, locate the candidate by the recorded name. Inspect any leftover lock or staged container before authorized cleanup or retry. Cleanup warnings preserve the rollout result and its exit status. Recovery restarts the retained container with its original configuration and leaves data, volumes, migrations, and external effects to the project's data policy. A failed release returns nonzero even after verified recovery.

For projects with Compose, keep the same snapshot, resolver, identity and readiness checks. Adapt the container replacement to the chosen service, with an explicit server-owned Compose file, project name, runtime config and candidate image identity. Use the service-specific equivalent of `docker compose up -d --no-deps --no-build --pull never --force-recreate <service>`. Retain the old image and approved runtime configuration as a pair before recreation. Reapply that exact pair only when authorized and compatible, then verify the restored serving version and image. Avoid whole-stack shutdown, volume deletion, or implicit application image pulls. [Compose service options](https://docs.docker.com/reference/cli/docker/compose/up/)
