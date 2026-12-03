# Release and hook reference

Read when setting up the approved local gates or preparing a release. The examples are project files to copy and adapt together. The hook protocol applies to the Git Flow policy in the parent skill. Use the project's exact Bun pin, a Git version with NUL-delimited porcelain checkout discovery, and explicitly declared, compatible dev dependencies `husky`, `lint-staged`, `@commitlint/cli`, `semver`, `prettier`, and `eslint`. Keep `semver` in runtime dependencies only if the deployed runtime imports the resolver.

## Local setup

Confirm remote protection for production branches and immutable release tags with an authorized operator. The local default is `main`. Each approved `prod/<project>` lane uses a lowercase kebab-case project name. Register it in the local repo with `git config --local --add champ.productionLane <project>` and record the lane in project instructions. Use `git config --local --add champ.existingCheckout /absolute/prepared/checkout` only to opt in a trusted existing checkout that Git does not list for this repository. The current checkout and already attached checkouts are considered automatically.

Use `"preinstall": "bun .husky/install.mjs invalidate-checkout"` and `"prepare": "bun .husky/install.mjs"`. For an authorized production-only dependency install, set `HUSKY=0`. This follows [Husky's installation guidance](https://typicode.github.io/husky/how-to.html).

```js
// .husky/install.mjs
import { rmSync } from "node:fs";

if (process.argv[2] === "invalidate-checkout") {
  rmSync("node_modules/.champ-checkout.json", { force: true });
} else if (process.env.HUSKY !== "0" && process.env.NODE_ENV !== "production") {
  const { default: install } = await import("husky");
  const error = install();
  if (error) throw new Error(error);
}
```

Set Bun's project `bunfig.toml` `[install]` option `auto = "disable"` so missing dependencies fail instead of resolving on the fly. Ignore `node_modules/` in Git. The install lifecycle clears old checkout evidence, including when Husky setup is disabled. Keep gate commands and their lifecycle scripts read-only, with lint caches, compiler output and coverage writes disabled. When a gate needs to write scratch data, use isolated OS temp storage outside the checkout. The hook uses only already available local packages. [Bun auto-install configuration](https://bun.com/docs/runtime/bunfig#install-auto)

Install these three Husky hook files. Git supplies the commit message path to `commit-msg` and the destination name and location to `pre-push`. Use Husky's current generated wrappers.

```sh
# .husky/pre-commit
exec bun --no-install --no-env-file scripts/git-gates.mjs pre-commit "$@"
```

```sh
# .husky/commit-msg
exec bun --no-install --no-env-file scripts/git-gates.mjs commit-msg "$@"
```

```sh
# .husky/pre-push
exec bun --no-install --no-env-file scripts/git-gates.mjs pre-push "$@"
```

## Staged-file gate

Use `.lintstagedrc.json`. Patterns are disjoint. ESLint checks source without `--fix` and warnings pass. The `--` terminates options before lint-staged appends filenames. Keep lint-staged's default backup, partial-staging and restore behavior. It restages the formatted staged content itself. The hook does no repository-wide lint or formatting. An unborn branch has no backup base. The hook rejects partial staging there before invoking any write task. Review the full staged file before your first commit. [lint-staged default behavior](https://github.com/lint-staged/lint-staged#command-line-flags)

```json
{
  "*.{js,jsx,mjs,cjs,ts,tsx,mts,cts}": ["bun --bun prettier --write --", "bun --bun eslint --"],
  "*.{json,jsonc,css,scss,md,mdx,yml,yaml,html}": "bun --bun prettier --write --"
}
```

## Commit message gate

Set `commitlint.config.cjs` as below. Keep the map as the code's source of truth. Write a short imperative subject and review intent in code review. The hook can check syntax, mapping, and permitted breaking-change markers. The separate merge exception requires a real `MERGE_HEAD` and the current Git-generated `MERGE_MSG` header. Release-preparation commits follow the same rule as other authored commits. Annotated tag annotations are outside Commitlint. [Commitlint configuration](https://commitlint.js.org/reference/configuration.html) · [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)

```js
const shortcodeByType = new Map([
  ["feat", ":sparkles:"],
  ["fix", ":bug:"],
  ["docs", ":memo:"],
  ["style", ":art:"],
  ["refactor", ":recycle:"],
  ["perf", ":zap:"],
  ["test", ":white_check_mark:"],
  ["chore", ":wrench:"],
  ["build", ":package:"],
  ["ci", ":construction_worker:"],
  ["security", ":lock:"],
  ["release", ":bookmark:"],
  ["revert", ":rewind:"],
]);

const subjectPattern = /^(:[a-z0-9_]+:) ([a-z]+)(?:\([a-z0-9][a-z0-9./_-]*\))?(!)?: (\S(?:.*\S)?)$/u;

module.exports = {
  defaultIgnores: false,
  parserPreset: { parserOpts: { noteKeywords: ["BREAKING CHANGE", "BREAKING-CHANGE"] } },
  plugins: [{
    rules: {
      "mapped-header": ({ header, notes = [] }) => {
        const match = subjectPattern.exec(header ?? "");
        if (!match) return [false, "Use :shortcode: type(scope): imperative subject."];
        const [, shortcode, type, breaking] = match;
        if (shortcodeByType.get(type) !== shortcode) {
          return [false, "Use the literal Gitmoji shortcode mapped to this type."];
        }
        if ((breaking || notes.length) && type !== "feat" && type !== "fix") {
          return [false, "Use a breaking-change marker only with feat or fix."];
        }
        if ((breaking && !notes.length) ||
            notes.some(({ text }) => !/[\p{L}\p{N}]/u.test(text ?? ""))) {
          return [false, "Describe the impact in each breaking-change footer."];
        }
        return [true];
      },
    },
  }],
  rules: { "mapped-header": [2, "always"] },
};
```

State the impact of a breaking change in a `BREAKING CHANGE:` or `BREAKING-CHANGE:` footer. A header with `!` also requires one of these footers. The gate checks that each recognized footer contains a description. Review the actual impact during review. For an authorized local protected-branch merge that goes through these hooks, start the merge with `--no-ff --no-commit`, review the resulting index, then complete it with the Git-generated merge header or an ordinary mapped header. A custom header starting with `Merge ` does not qualify outside verified merge state. A host-created merge is subject to verification of its actual SHA.

## Version identity

Use one resolver for the build, app metadata, and later deployment adapters. Read the native manifest of the specific committed revision. For Next.js this is `package.json`. Use full commit identity internally and a short identity only for development display.

| Context | Build and release identity |
| --- | --- |
| `main` | Use the manifest version. Production requires the exact `vX.Y.Z` tag for the final merged commit. Project tags do not override the manifest. |
| Opted-in `prod/<project>` | Resolve exactly one `<project>/X.Y.Z` tag on the candidate commit. Compare the outgoing local tag version with the version from the exact remote tip's remote tag. A missing tag can fall back to manifest-plus-commit for a verification build only. Conflicting or malformed matching tags block resolution. |
| Development and other branches | Use manifest SemVer plus a short commit identifier in build metadata. Keep any existing build metadata. No production tag is implied. |

Validate the syntax before comparing. Require strict SemVer increase on existing protected destinations. Build metadata has no precedence. Standard production tags carry stable `X.Y.Z`; project-approved prerelease tags such as `v2.5.0-rc.1` can identify non-production builds. [SemVer 2.0.0](https://semver.org/)

Copy `scripts/release-version.mjs`. Call `resolveVersion({ branch, commit })` for verification builds, with the source branch and full SHA supplied by the caller. For release, pass `release: true`, then call `requireRemoteReleaseTag` against the actual deploy remote. These calls consume Git evidence and do not create or push refs.

```js
// scripts/release-version.mjs
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const stablePattern = /^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/u;
const versionPattern = /^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$/u;
const projectPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/u;

export function gitResult(args, { cwd, env = process.env, input, encoding = "utf8", stdio } = {}) {
  const result = spawnSync("git", args, {
    cwd,
    env: {
      ...env,
      GIT_NO_REPLACE_OBJECTS: "1",
      GIT_NO_LAZY_FETCH: "1",
      GIT_OPTIONAL_LOCKS: "0",
    },
    input,
    encoding,
    stdio,
    maxBuffer: 16 * 1024 * 1024,
  });
  if (result.error || result.status === null) {
    throw new Error(`Cannot run git ${args[0]}. Check Git availability and output limits.`);
  }
  return result;
}

export function git(args, options) {
  const result = gitResult(args, options);
  if (result.status !== 0) {
    throw new Error(`Git ${args[0]} failed. Check the local objects or remote access.`);
  }
  return result.stdout;
}

export function oidPattern() {
  const format = git(["rev-parse", "--show-object-format"]).trim();
  if (format === "sha1") return /^[0-9a-f]{40}$/u;
  if (format === "sha256") return /^[0-9a-f]{64}$/u;
  throw new Error("Unsupported Git object format.");
}

export function requireCommit(oid, pattern = oidPattern()) {
  if (pattern.exec(oid)?.[0] !== oid) throw new Error("Expected a full Git object ID.");
  const object = gitResult(["cat-file", "-t", oid]);
  if (object.status !== 0 || object.stdout.trim() !== "commit") {
    throw new Error(`Local commit ${oid} is unavailable. Obtain its history outside the hook.`);
  }
}

export function compareVersions(left, right) {
  const { SemVer } = require("semver");
  const outgoing = new SemVer(left);
  const incoming = new SemVer(right);
  const coreOrder = outgoing.compareMain(incoming);
  if (coreOrder) return coreOrder;

  // Numeric prerelease identifiers can exceed Number's precision.
  const numeric = /^\d+$/u;
  for (const [index, outgoingId] of outgoing.prerelease.entries()) {
    const incomingId = incoming.prerelease[index];
    if (incomingId === undefined) break;
    const outgoingText = String(outgoingId);
    const incomingText = String(incomingId);
    if (outgoingText === incomingText) continue;
    if (numeric.test(outgoingText) && numeric.test(incomingText)) {
      return BigInt(outgoingText) < BigInt(incomingText) ? -1 : 1;
    }
    break;
  }
  return outgoing.comparePre(incoming);
}

export function manifestVersion(commit) {
  let value;
  try {
    value = JSON.parse(git(["show", `${commit}:package.json`])).version;
  } catch {
    throw new Error(`Cannot read a valid package.json at ${commit}.`);
  }
  if (typeof value !== "string" ||
      versionPattern.exec(value)?.[0] !== value ||
      !require("semver").valid(value)) {
    throw new Error(`Missing or invalid package.json SemVer at ${commit}.`);
  }
  return value;
}

export function requireProject(project) {
  if (projectPattern.exec(project)?.[0] !== project) {
    throw new Error("Use a lowercase kebab-case production lane name.");
  }
  return project;
}

function stableVersion(value) {
  if (stablePattern.exec(value)?.[0] !== value || !require("semver").valid(value)) {
    throw new Error("Production tags require an exact stable X.Y.Z version.");
  }
  return value;
}

function projectTagVersion(tags, project, commit) {
  const prefix = `refs/tags/${requireProject(project)}/`;
  const versions = [...tags]
    .filter(([ref, target]) => ref.startsWith(prefix) && target === commit)
    .map(([ref]) => stableVersion(ref.slice(prefix.length)));
  if (versions.length > 1) throw new Error(`Conflicting ${project} tags at ${commit}.`);
  return versions[0] ?? null;
}

function localProjectTags(project) {
  const prefix = `refs/tags/${requireProject(project)}/`;
  const refs = git(["for-each-ref", "--format=%(refname)", prefix]).trim().split("\n").filter(Boolean);
  return new Map(refs.map((ref) => [
    ref,
    git(["rev-parse", "--verify", `${ref}^{}`]).trim(),
  ]));
}

function remoteTags(remote, ...selectors) {
  if (!remote) throw new Error("Supply the destination remote for release tag verification.");
  const oid = oidPattern();
  const direct = new Map();
  const peeled = new Map();
  const rows = git(["ls-remote", "--tags", "--", remote, ...selectors]).split("\n").filter(Boolean);
  for (const row of rows) {
    const [target, advertised, extra] = row.split("\t");
    if (extra !== undefined || !oid.test(target) || /^0+$/u.test(target) ||
        !advertised?.startsWith("refs/tags/")) {
      throw new Error("Malformed remote tag advertisement.");
    }
    const annotated = advertised.endsWith("^{}");
    const ref = annotated ? advertised.slice(0, -3) : advertised;
    const table = annotated ? peeled : direct;
    if (table.has(ref)) throw new Error("Duplicate remote tag advertisement.");
    table.set(ref, target);
  }
  for (const [ref, target] of peeled) {
    if (!direct.has(ref)) throw new Error("Remote peeled tag has no direct ref.");
    direct.set(ref, target);
  }
  return direct;
}

export function remoteProjectVersion(remote, project, tip) {
  const tags = remoteTags(remote, `refs/tags/${requireProject(project)}/*`);
  const version = projectTagVersion(tags, project, tip);
  if (!version) throw new Error(`No remote ${project} release tag points to ${tip}.`);
  return version;
}

export function resolveVersion({ branch, commit, release = false }) {
  requireCommit(commit);
  const manifest = manifestVersion(commit);
  if (branch === "main") {
    return {
      context: "main",
      commit,
      version: manifest,
      tag: release ? `v${stableVersion(manifest)}` : null,
    };
  }
  if (branch.startsWith("prod/")) {
    const project = requireProject(branch.slice("prod/".length));
    const version = projectTagVersion(localProjectTags(project), project, commit);
    if (version) return { context: "project", commit, version, tag: `${project}/${version}` };
    if (release) throw new Error(`No local ${project} release tag points to ${commit}.`);
  } else if (release) {
    throw new Error("Production release requires an approved production branch.");
  }

  const separator = manifest.includes("+") ? "." : "+";
  const short = git(["rev-parse", "--short=12", commit]).trim();
  return { context: "verification", commit, version: `${manifest}${separator}g${short}`, tag: null };
}

export function requireRemoteReleaseTag(remote, release) {
  const { tag, commit } = release;
  requireCommit(commit);
  if (!tag) throw new Error("Resolve a production release identity before verifying its tag.");
  const ref = `refs/tags/${tag}`;
  if (release.context === "project") {
    const project = requireProject(tag.slice(0, tag.indexOf("/")));
    const tags = remoteTags(remote, `refs/tags/${project}/*`);
    if (tags.get(ref) !== commit || projectTagVersion(tags, project, commit) !== release.version) {
      throw new Error(`Remote tag ${tag} must be the only ${project} release tag at ${commit}.`);
    }
  } else {
    // Include both the direct ref and the peeled form for annotated tags.
    const tags = remoteTags(remote, ref, `${ref}^{}`);
    if (tags.get(ref) !== commit) throw new Error(`Remote tag ${tag} must point to ${commit}.`);
  }
}
```

## Exact deployment source

Copy `scripts/release-snapshot.mjs` alongside the version resolver. Both deployment adapters use it with the authorized full release SHA and an absent destination in private, invocation-owned scratch space. Keep the scratch root inaccessible to other users and under the adapter's control through transfer and cleanup. Run on a POSIX filesystem that preserves the committed path names and executable bits. Use the verified directory as the adapter's source root.

The helper reads raw Git objects with replacement objects and lazy fetching disabled. It creates paths exclusively from the selected tree and then checks the entire directory against that tree, including blob identity and executable bits. Git attributes, checkout filters and archive transformations do not participate. Relative symlinks may start with parent steps that stay within the root. The remaining steps must stay downward, which also prevents linked path components from introducing an escape through later parent steps. Verification reads link targets without following links. Resolve unsupported paths, link targets, submodules, or other tree modes before retrying.

```js
// scripts/release-snapshot.mjs
import {
  closeSync, constants, fchmodSync, lstatSync, mkdirSync, openSync, readdirSync, readlinkSync,
  symlinkSync,
} from "node:fs";
import { join } from "node:path";

import { git, requireCommit } from "./release-version.mjs";

const utf8 = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
const fileModes = new Map([["100644", 0o644], ["100755", 0o755]]);

function safeName(name) {
  return name && name !== "." && name !== ".." &&
    !name.includes("\\") && !/^\.git[. ]*$/iu.test(name);
}

function expectedTree(commit) {
  requireCommit(commit);
  const rows = utf8.decode(git(["ls-tree", "-rzt", "--full-tree", commit], { encoding: null }));
  const entries = new Map();
  for (const row of rows.split("\0").slice(0, -1)) {
    const tab = row.indexOf("\t");
    const [mode, type, oid] = row.slice(0, tab).split(" ");
    const path = row.slice(tab + 1);
    if (tab < 0 || !path.split("/").every(safeName) || entries.has(path)) {
      throw new Error(`Unsupported release snapshot path ${JSON.stringify(path)}. Rename it and commit again.`);
    }
    if (!((mode === "040000" && type === "tree") ||
          (type === "blob" && (fileModes.has(mode) || mode === "120000")))) {
      throw new Error(`Unsupported Git tree entry ${JSON.stringify(path)} (${mode} ${type}). Remove it or use an approved source procedure.`);
    }
    entries.set(path, { mode, oid });
  }
  return entries;
}

function safeLink(path, target) {
  const parts = utf8.decode(target).split("/");
  let upward = 0;
  while (parts[upward] === "..") upward++;
  return upward < path.split("/").length && parts.length > upward &&
    parts.slice(upward).every((part) => part === "." || safeName(part)) && !target.includes(0);
}

function createFile(destination, oid, mode) {
  const fd = openSync(destination, "wx", mode);
  try {
    git(["cat-file", "blob", oid], { stdio: ["ignore", fd, "pipe"] });
    fchmodSync(fd, mode);
  } finally {
    closeSync(fd);
  }
}

function fileMatches(path, entry, stat) {
  if (!stat.isFile() || (stat.mode & 0o7777) !== fileModes.get(entry.mode)) return false;
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW);
  try {
    return git(["hash-object", "--no-filters", "--stdin"], { stdio: [fd, "pipe", "pipe"] }).trim() === entry.oid;
  } finally {
    closeSync(fd);
  }
}

function verifyTree(source, entries) {
  if (!lstatSync(source).isDirectory()) throw new Error("Release snapshot root must be a directory.");
  const checked = new Set();
  function walk(directory, prefix) {
    for (const name of readdirSync(directory, { encoding: "buffer" })) {
      const path = prefix + utf8.decode(name);
      const entry = entries.get(path);
      if (!entry) throw new Error(`Unexpected release snapshot entry ${JSON.stringify(path)}.`);
      const absolute = join(source, path);
      const stat = lstatSync(absolute);
      const matches = entry.mode === "040000" ? stat.isDirectory() : entry.mode === "120000"
        ? stat.isSymbolicLink() && readlinkSync(absolute, { encoding: "buffer" }).equals(entry.target)
        : fileMatches(absolute, entry, stat);
      if (!matches) throw new Error(`Modified release snapshot entry ${JSON.stringify(path)}.`);
      checked.add(path);
      if (entry.mode === "040000") walk(absolute, `${path}/`);
    }
  }
  walk(source, "");
  for (const path of entries.keys()) {
    if (!checked.has(path)) throw new Error(`Missing release snapshot entry ${JSON.stringify(path)}.`);
  }
}

export function createReleaseSnapshot(commit, source) {
  let entries;
  try {
    entries = expectedTree(commit);
  } catch (error) {
    if (error.code === "ERR_ENCODING_INVALID_ENCODED_DATA") {
      throw new Error("Release snapshot paths must be valid UTF-8. Rename the affected path and commit again.");
    }
    throw error;
  }
  mkdirSync(source, { mode: 0o700 });
  for (const [path, entry] of entries) {
    const destination = join(source, path);
    if (entry.mode === "040000") {
      mkdirSync(destination, { mode: 0o755 });
    } else if (entry.mode === "120000") {
      entry.target = git(["cat-file", "blob", entry.oid], { encoding: null });
      let supported = false;
      try {
        supported = safeLink(path, entry.target);
      } catch (error) {
        if (error.code !== "ERR_ENCODING_INVALID_ENCODED_DATA") throw error;
      }
      if (!supported) throw new Error(`Unsupported release symlink target at ${JSON.stringify(path)}. Use a contained relative target.`);
      if (git(["hash-object", "--no-filters", "--stdin"], { input: entry.target }).trim() !== entry.oid) {
        throw new Error(`Git blob mismatch for release symlink ${JSON.stringify(path)}.`);
      }
      symlinkSync(entry.target, destination);
    } else {
      createFile(destination, entry.oid, fileModes.get(entry.mode));
    }
  }
  const verify = () => verifyTree(source, entries);
  verify();
  return verify;
}
```

## Strict pre-push gate

Parse the entire stdin ref batch before checking branches. Use the destination ref and remote tip supplied by Git. Follow SELEN commit `41d9586ab485427426b60b880b953631e1bd4f17` for destination-ref selection and manifest reads by commit. Its successor `314cf2007b287fe986a7a0efdb9b5091176d99a3` narrowed SELEN protection to `main` and recorded a tag-only regression fixture. Strict ancestry, SemVer ordering and exact-checkout quality checks are additions from the approved checkpoint. [Git pre-push protocol](https://git-scm.com/docs/githooks#_pre_push) · [Git checkout listing](https://git-scm.com/docs/git-worktree#_porcelain_format)

Tag rows pass structural validation and skip branch gates. Remote policy owns release-tag immutability. An invalid branch update in a mixed push rejects the push regardless of row order. Deleting an unprotected branch has no outgoing commit to check. A new protected branch requires an approved lane, valid outgoing identity, and quality checks. A configured existing checkout is eligible only if it is at the exact full SHA, has no staged, unstaged, or untracked changes visible to Git, and has current preparation evidence. Missing evidence blocks the push.

In each trusted existing Next.js checkout, stop concurrent dev, install, and generation processes, supply any required public type-generation inputs, and run `bun --no-install --no-env-file scripts/git-gates.mjs prepare-checkout` from the project root before pushing. This explicit command installs from the frozen lockfile, regenerates ignored production types, and records evidence only after both steps succeed against the clean SHA. The receipt records the real checkout path, commit, Bun pin, manifest and lockfile digests, installed dependency directory identity, and exact digests of the production types and generated entrypoint. Do not reuse receipts from other checkouts. Reprepare after changing installed dependencies or generated production types. Use only trusted checkouts with the standard install lifecycle enabled. The receipt records local preparation and does not attest to manual edits in `node_modules`. Adapt the type-generation step when using a different framework or output directory.

Copy `scripts/git-gates.mjs`. The pre-push path is read-only. It launches the quality scripts from the matched checkout, clears inherited repository-local Git overrides when crossing checkouts, and checks the SHA, cleanliness, and receipt before and after checks. The pre-commit and commit-msg cases keep the invoking repository's Git environment so they see the actual commit index and merge state.

```js
// scripts/git-gates.mjs
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  existsSync, lstatSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync,
} from "node:fs";
import { isAbsolute, join } from "node:path";
import {
  compareVersions,
  git,
  gitResult,
  manifestVersion,
  oidPattern,
  remoteProjectVersion,
  requireCommit,
  requireProject,
  resolveVersion,
} from "./release-version.mjs";

const gateNames = ["lint", "check-types", "test"];
const receiptPath = "node_modules/.champ-checkout.json";
const productionTypes = ".next/types";
const readOnlyGitEnv = {
  GIT_NO_REPLACE_OBJECTS: "1",
  GIT_NO_LAZY_FETCH: "1",
  GIT_OPTIONAL_LOCKS: "0",
};

function localValues(key) {
  const result = gitResult(["config", "--local", "--null", "--get-all", key]);
  if (result.status === 1) return [];
  if (result.status !== 0) throw new Error(`Cannot read Git configuration ${key}.`);
  return result.stdout.split("\0").slice(0, -1);
}

function projectLane(ref) {
  const prefix = "refs/heads/prod/";
  if (!ref.startsWith(prefix)) return null;
  const project = requireProject(ref.slice(prefix.length));
  if (!localValues("champ.productionLane").includes(project)) {
    throw new Error(`${ref} requires a project-approved champ.productionLane setting.`);
  }
  return project;
}

function mergeInProgress() {
  const state = gitResult(["rev-parse", "--verify", "-q", "MERGE_HEAD^{commit}"]);
  if (state.status > 1) throw new Error("Cannot verify the current merge state.");
  return state.status === 0;
}

function firstLine(path) {
  return readFileSync(path, "utf8").split(/\r?\n/u, 1)[0];
}

function runBun(args, { cwd = process.cwd(), env = process.env } = {}) {
  const result = spawnSync(process.execPath, args, {
    cwd,
    env,
    stdio: ["ignore", "inherit", "inherit"],
  });
  if (result.error || result.status !== 0) {
    throw new Error(`Bun ${args.slice(0, 2).join(" ")} failed in ${cwd}.`);
  }
}

function runInstalled(binary, args) {
  const path = join(process.cwd(), "node_modules", ".bin", binary);
  if (!existsSync(path)) {
    throw new Error(`Missing local ${binary}. Prepare the pinned frozen install outside the hook.`);
  }
  runBun(["--no-install", "--no-env-file", path, ...args]);
}

function protectInitialCommit() {
  const head = gitResult(["rev-parse", "--verify", "-q", "HEAD^{commit}"]);
  if (head.status === 0) return;
  if (head.status !== 1) throw new Error("Cannot verify the initial-commit state.");

  const diffArgs = ["--name-only", "--no-ext-diff", "--no-renames", "-z", "--"];
  const staged = new Set(git(["diff", "--cached", ...diffArgs]).split("\0").filter(Boolean));
  const unstaged = git(["diff", ...diffArgs]).split("\0");
  if (unstaged.some((path) => staged.has(path))) {
    throw new Error("Partially staged files on the first commit have no backup base. Review and fully stage the intended file before retrying.");
  }
}

function preCommit() {
  const current = gitResult(["symbolic-ref", "-q", "HEAD"]);
  if (current.status > 1) throw new Error("Cannot identify the current branch.");
  const ref = current.stdout.trim();
  const protectedRef = ref === "refs/heads/main" || projectLane(ref) !== null;
  if (protectedRef && !mergeInProgress()) {
    throw new Error(`Direct commits to ${ref} are blocked. Use the approved release merge path.`);
  }
  protectInitialCommit();
  runInstalled("lint-staged", ["--config", ".lintstagedrc.json", "--verbose"]);
}

function commitMessage(path) {
  if (!path) throw new Error("Git did not supply the commit message path.");
  const header = firstLine(path);
  if (!header.trim()) throw new Error("Provide a commit message header.");
  const generatedMerge = /^Merge (?:branch(?:es)?|commit(?:s)?|tag(?:s)?|remote-tracking branch(?:es)?) \S/u;
  if (generatedMerge.test(header) && mergeInProgress()) {
    const mergeMessage = git(["rev-parse", "--git-path", "MERGE_MSG"]).replace(/\n$/u, "");
    if (existsSync(mergeMessage) && firstLine(mergeMessage) === header) return;
  }
  runInstalled("commitlint", ["--edit", path]);
}

function parsePush(input) {
  const pattern = oidPattern();
  const seen = new Set();
  const rows = input === "" ? [] : input.replace(/\n$/u, "").split("\n");
  return rows.map((line) => {
    const match = /^([^\s]+) ([0-9a-f]+) ([^\s]+) ([0-9a-f]+)$/u.exec(line);
    if (!match || match[0] !== line) throw new Error("Malformed pre-push ref row.");
    const [, source, next, ref, previous] = match;
    const deletion = /^0+$/u.test(next);
    const creation = /^0+$/u.test(previous);
    if (!pattern.test(next) || !pattern.test(previous) ||
        deletion !== (source === "(delete)") || (deletion && creation) ||
        (!ref.startsWith("refs/heads/") && !ref.startsWith("refs/tags/")) ||
        seen.has(ref) || gitResult(["check-ref-format", ref]).status !== 0) {
      throw new Error(`Invalid, duplicate, or unsupported destination update: ${ref}.`);
    }
    seen.add(ref);
    return { next, ref, previous, deletion, creation };
  });
}

function branchGate(row, remote) {
  const { next, ref, previous, deletion, creation } = row;
  const project = projectLane(ref);
  const protectedRef = ref === "refs/heads/main" || project !== null;
  if (deletion) {
    if (protectedRef) throw new Error(`Deletion of protected ${ref} is prohibited.`);
    return;
  }
  requireCommit(next);
  if (!creation) {
    requireCommit(previous);
    if (gitResult(["merge-base", "--is-ancestor", previous, next]).status !== 0) {
      throw new Error(`${ref} is non-fast-forward or ancestry cannot be proven. Verify local history.`);
    }
  }
  if (!protectedRef) return;

  const outgoing = project
    ? resolveVersion({ branch: `prod/${project}`, commit: next, release: true }).version
    : manifestVersion(next);
  if (creation) return;

  const previousManifest = manifestVersion(previous);
  const incoming = project ? remoteProjectVersion(remote, project, previous) : previousManifest;
  if (compareVersions(outgoing, incoming) <= 0) {
    throw new Error(`${ref} requires a version higher than ${incoming}; outgoing version is ${outgoing}.`);
  }
}

function checkoutEnvironment() {
  const env = { ...process.env };
  for (const key of git(["rev-parse", "--local-env-vars"]).trim().split("\n")) delete env[key];
  return { ...env, ...readOnlyGitEnv };
}

function existingCheckouts() {
  const listed = git(["worktree", "list", "--porcelain", "-z"]).split("\0")
    .filter((field) => field.startsWith("worktree "))
    .map((field) => field.slice("worktree ".length));
  const paths = [...listed, ...localValues("champ.existingCheckout")];
  if (paths.some((path) => !isAbsolute(path))) {
    throw new Error("Existing checkout paths must be absolute.");
  }
  return [...new Set(paths)];
}

function exactCleanCheckout(cwd, sha, env) {
  try {
    const options = { cwd, env };
    const root = git(["rev-parse", "--show-toplevel"], options).replace(/\n$/u, "");
    if (realpathSync(root) !== realpathSync(cwd) ||
        git(["rev-parse", "--verify", "HEAD"], options).trim() !== sha) return false;

    const flags = git(["ls-files", "-v", "-z"], options).split("\0");
    if (flags.some((entry) => /^[a-zS] /u.test(entry))) return false;

    return git([
      "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none",
    ], options) === "";
  } catch {
    return false;
  }
}

function digest(content) {
  return createHash("sha256").update(content).digest("hex");
}

function checkoutInputs(cwd, sha) {
  const manifestBytes = readFileSync(join(cwd, "package.json"));
  const manifest = JSON.parse(manifestBytes);
  const packageManager = `bun@${process.versions.bun}`;
  if (!process.versions.bun || manifest.packageManager !== packageManager ||
      !gateNames.every((name) => manifest.scripts?.[name]?.trim())) {
    throw new Error("Use the pinned Bun and all required quality scripts.");
  }
  return {
    checkout: realpathSync(cwd),
    commit: sha,
    packageManager,
    manifest: digest(manifestBytes),
    lockfile: digest(readFileSync(join(cwd, "bun.lock"))),
  };
}

function checkoutEvidence(cwd, inputs) {
  const dependencies = lstatSync(join(cwd, "node_modules"), { bigint: true });
  if (!dependencies.isDirectory() ||
      !["eslint", "tsc"].every((binary) => existsSync(join(cwd, "node_modules", ".bin", binary)))) {
    throw new Error("The checkout lacks its local installed tools.");
  }
  const typesDir = join(cwd, productionTypes);
  const entryPath = join(cwd, "next-env.d.ts");
  if (realpathSync(typesDir) !== typesDir || !lstatSync(entryPath).isFile()) {
    throw new Error("Expected local generated production types.");
  }
  if (!lstatSync(join(typesDir, "routes.d.ts")).isFile()) {
    throw new Error("Missing generated production route types.");
  }
  const entry = readFileSync(entryPath, "utf8");
  if (!entry.includes("./.next/types/routes.d.ts") || entry.includes(".next/dev/")) {
    throw new Error("Next's generated entrypoint must reference production route types.");
  }
  const types = readdirSync(typesDir, { recursive: true }).sort().flatMap((path) => {
    const file = join(typesDir, path);
    const stat = lstatSync(file);
    if (stat.isDirectory()) return [];
    if (!stat.isFile()) throw new Error("Expected regular files in the generated type tree.");
    return [[path, digest(readFileSync(file))]];
  });
  return JSON.stringify({
    ...inputs,
    dependencies: [String(dependencies.dev), String(dependencies.ino)],
    generatedEntry: digest(entry),
    generatedTypes: types,
  });
}

function prepareCheckout() {
  const cwd = realpathSync(process.cwd());
  const env = checkoutEnvironment();
  const sha = git(["rev-parse", "--verify", "HEAD^{commit}"], { cwd, env }).trim();
  if (!exactCleanCheckout(cwd, sha, env)) throw new Error("Prepare from a clean project-root checkout.");
  const inputs = checkoutInputs(cwd, sha);
  const generatedPaths = [receiptPath, productionTypes, "next-env.d.ts"];
  if (git(["ls-files", "-z", "--", ...generatedPaths], { cwd, env }) !== "") {
    throw new Error("Checkout preparation requires untracked generated outputs.");
  }
  for (const path of generatedPaths) {
    if (gitResult(["check-ignore", "-q", "--", path], { cwd, env }).status !== 0) {
      throw new Error(`Expected ignored checkout output: ${path}.`);
    }
  }
  for (const path of [".next", "node_modules"]) {
    const directory = join(cwd, path);
    if (existsSync(directory) && !lstatSync(directory).isDirectory()) {
      throw new Error(`Keep ${path} in this checkout as a real directory.`);
    }
  }

  const receipt = join(cwd, receiptPath);
  rmSync(receipt, { force: true });
  const installEnv = { ...env };
  delete installEnv.NODE_ENV;
  runBun(["install", "--frozen-lockfile", "--no-env-file"], { cwd, env: installEnv });
  rmSync(join(cwd, productionTypes), { recursive: true, force: true });
  rmSync(join(cwd, "next-env.d.ts"), { force: true });
  runBun(["--no-install", "--no-env-file", "--bun", "next", "typegen"], {
    cwd,
    env: { ...env, NODE_ENV: "production" },
  });

  if (!exactCleanCheckout(cwd, sha, env) ||
      JSON.stringify(checkoutInputs(cwd, sha)) !== JSON.stringify(inputs)) {
    throw new Error("Checkout changed during preparation. Review the changes before retrying.");
  }
  writeFileSync(receipt, checkoutEvidence(cwd, inputs), { flag: "wx", mode: 0o600 });
}

function preparedCheckout(cwd, sha, env) {
  try {
    if (!exactCleanCheckout(cwd, sha, env)) return false;
    const receipt = readFileSync(join(cwd, receiptPath), "utf8");
    return receipt === checkoutEvidence(realpathSync(cwd), checkoutInputs(cwd, sha));
  } catch {
    return false;
  }
}

function verifySha(sha, paths, env) {
  const cwd = paths.find((path) => preparedCheckout(path, sha, env));
  if (!cwd) {
    throw new Error(`No clean, prepared existing checkout matches ${sha}. Run prepare-checkout there with the pinned Bun before retrying.`);
  }
  for (const name of gateNames) {
    if (!preparedCheckout(cwd, sha, env)) {
      throw new Error(`Checkout ${cwd} changed while verifying ${sha}. Push blocked.`);
    }
    runBun(["--no-install", "--no-env-file", "run", name], { cwd, env });
  }
  if (!preparedCheckout(cwd, sha, env)) {
    throw new Error(`Checkout ${cwd} changed while verifying ${sha}. Push blocked.`);
  }
}

function prePush(remote) {
  const rows = parsePush(readFileSync(0, "utf8"));
  const branches = rows.filter(({ ref }) => ref.startsWith("refs/heads/"));
  for (const row of branches) branchGate(row, remote);
  const shas = new Set(branches.filter((row) => !row.deletion).map((row) => row.next));
  if (shas.size === 0) return;

  const paths = existingCheckouts();
  const env = checkoutEnvironment();
  for (const sha of shas) verifySha(sha, paths, env);
}

try {
  const [operation, first, second] = process.argv.slice(2);
  if (operation === "pre-commit") preCommit();
  else if (operation === "commit-msg") commitMessage(first);
  else if (operation === "pre-push") prePush(second);
  else if (operation === "prepare-checkout") prepareCheckout();
  else throw new Error("Expected pre-commit, commit-msg, pre-push, or prepare-checkout.");
} catch (error) {
  console.error(`Git gate: ${error.message}`);
  process.exitCode = 1;
}
```

## Prepare and verify a release

1. Explain the recommended SemVer bump from the aggregate diff. Update the native manifest and curate the changelog only during authorized release preparation. Keep `## [Unreleased]` at the top. Put concise, dated release entries newest first. Use the nonempty categories in this order: Added, Changed, Fixed, Performance, Deprecated, Removed, Security.
2. Merge through the approved Git Flow. Identify the full final merged SHA, including merges made by a host. Prepare its clean checkout with the command above, then run the read-only quality checks before the explicit production build. Verify any applicable production-only install separately from the full-dependency checkout. Keep exact evidence tied to the final SHA before tagging. Refresh the preparation before a protected push if the build changed any recorded inputs.
3. Create the expected tag on that SHA only when authorized. A project lane needs its local tag on the candidate before its protected push. Verify the exact remote tag and its peeled target using `requireRemoteReleaseTag` after an authorized push and before production deployment. A similarly named tag, an earlier commit, or a local tag alone is insufficient. Annotated and lightweight tags both resolve to the verified commit.
4. Use the same resolved identity for the artifact, app metadata, and rollout verification. Publish only the version by default in production public metadata. Keep commit and artifact identity available internally. Non-production can expose diagnostic branch and commit fields. Never expose credentials.
5. Prefer restoring a prior verified artifact or reverting forward with a higher version. A Git history rollback requires separate authorization covering the exact ref and SHA and an auditable server-side exception. It stays outside the normal push gate. Follow the approved target's deployment and recovery policy. Report implementation, verification, and release separately.
