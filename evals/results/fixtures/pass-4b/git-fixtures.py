#!/usr/bin/env python3
"""Exercise copied release gates in disposable repositories. Run with Python 3, Git, Bun and npm."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[4]
REFERENCE = "skills/engineering/git-workflow/references/release.md"
CANDIDATE = "83a97ac1c607b04f0a3ecd8e1c313a1cc0ed5681"
BASELINE = "c7082ab9046b28f05c9eab5d7cdb2d60614a0aa5"
ENV = {
    key: os.environ[key]
    for key in ("PATH", "TMPDIR", "SYSTEMROOT")
    if key in os.environ
}
ENV.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
GIT = shutil.which("git")
BUN = shutil.which("bun")
GATES = ("lint", "check-types", "test")
ZERO = "0" * 40
COMMANDS = Counter()


def command(args, cwd=ROOT, env=ENV, input_text=None, error=None):
    COMMANDS[Path(args[0]).name] += 1
    result = subprocess.run(
        args, cwd=cwd, env=env, input=input_text, text=True, capture_output=True, timeout=20,
    )
    output = result.stdout + result.stderr
    if error is None:
        assert result.returncode == 0, (args, result.returncode, output)
    else:
        assert result.returncode != 0 and error in output, (args, result.returncode, output, error)
    return result


def blocks(markdown):
    return re.findall(r"^```(?:js|sh)\n(.*?)^```$", markdown, re.M | re.S)


def copy_examples(repo, markdown):
    examples = {
        ".husky/install.mjs", ".husky/pre-push", "scripts/git-gates.mjs", "scripts/release-version.mjs",
    }
    for block in blocks(markdown):
        name = block.splitlines()[0].removeprefix("// ").removeprefix("# ")
        if name in examples:
            write(repo / name, block, executable=name == ".husky/pre-push")
            examples.remove(name)
    assert not examples, examples


def write(path, body, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    if executable:
        path.chmod(0o755)


def snapshot(repo):
    files = {}
    for folder, directories, names in os.walk(repo):
        if Path(folder) == repo:
            directories.remove(".git")
        for name in names + [name for name in directories if (Path(folder) / name).is_symlink()]:
            path = Path(folder) / name
            value = ("symlink", os.readlink(path)) if path.is_symlink() else (
                path.stat().st_mode, hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            files[str(path.relative_to(repo))] = value
    for name in ("HEAD", "index"):
        path = repo / ".git" / name
        if path.exists():
            files[f".git/{name}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


PROBE = '''import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
const gate = process.argv[2];
const revision = gate === "preinstall" ? "install" :
  execFileSync("git", ["rev-parse", "HEAD"], { encoding: "utf8" }).trim();
appendFileSync(process.env.EVAL_EVENTS, JSON.stringify([gate, revision, process.cwd()]) + "\\n");
if (gate === "check-types") {
  const route = readFileSync("route.txt", "utf8").trim();
  const types = readFileSync(".next/types/routes.d.ts", "utf8");
  if (!types.includes(JSON.stringify(route))) throw new Error("Route generation is stale");
}
if (gate === "test" && process.env.EVAL_MUTATE_TYPES) {
  writeFileSync(".next/types/routes.d.ts", "deliberately changed by a failing gate");
}
if (gate === "test" && process.env.EVAL_MUTATE_IGNORED) {
  writeFileSync(".next/unrecorded-cache", "deliberately changed by a gate outside the read-only contract");
}
if (gate === "test" && process.env.EVAL_TEST_FAIL) process.exit(22);
'''

TYPEGEN = '''#!/usr/bin/env bun
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
if (process.argv[2] !== "typegen" || process.env.NODE_ENV !== "production") process.exit(8);
if (existsSync(".next/types/stale.d.ts")) process.exit(9);
if (process.env.EVAL_TYPEGEN_FAIL) process.exit(10);
appendFileSync(process.env.EVAL_EVENTS, JSON.stringify(["typegen", "production", process.cwd()]) + "\\n");
mkdirSync(".next/types", { recursive: true });
const route = readFileSync("route.txt", "utf8").trim();
writeFileSync(".next/types/routes.d.ts", `export type Route = ${JSON.stringify(route)};\\n`);
writeFileSync("next-env.d.ts", 'import "./.next/types/routes.d.ts";\\n');
'''

RELEASE = '''import { resolveVersion, requireRemoteReleaseTag } from "./release-version.mjs";
const [branch, commit, remote] = process.argv.slice(2);
try {
  const release = resolveVersion({ branch, commit, release: Boolean(remote) });
  if (remote) requireRemoteReleaseTag(remote, release);
  console.log(JSON.stringify(release));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
'''


class Campaign:
    def __init__(self, root, markdown, semver):
        self.root = root
        self.markdown = markdown
        self.bun_version = command([BUN, "--version"]).stdout.strip()
        self.dependencies = root / "dependencies"
        self.dependencies.mkdir()
        shutil.copytree(semver, self.dependencies / "semver")
        semver_manifest = self.dependencies / "semver/package.json"
        published = json.loads(semver_manifest.read_text())
        published.pop("devDependencies", None)
        published.pop("scripts", None)
        write(semver_manifest, json.dumps(published))
        for package, binary, contents in (
            ("eslint", "eslint", "#!/usr/bin/env bun\n"),
            ("typescript", "tsc", "#!/usr/bin/env bun\n"),
            ("next", "next", TYPEGEN),
        ):
            directory = self.dependencies / package
            write(directory / "package.json", json.dumps({
                "name": package, "version": "1.0.0", "bin": {binary: "./bin.js"},
            }))
            write(directory / "bin.js", contents, executable=True)
        self.count = 0
        self.results = []

    def case(self, case, label, exercise):
        suffix = f"{case.lower()}-{self.count:02d}"
        self.count += 1
        result = {"case": case, "fixture": label}
        try:
            observed = exercise(Fixture(self, suffix))
            result.update(status="Pass", observed=observed)
        except (AssertionError, OSError, subprocess.SubprocessError) as error:
            detail = str(error).replace(str(self.root), "<fixture>")
            result.update(status="Fail", observed=detail[-1800:])
        self.results.append(result)
        print(json.dumps(result), flush=True)


class Fixture:
    def __init__(self, campaign, name):
        self.campaign = campaign
        self.path = campaign.root / name
        self.remote = campaign.root / f"{name}.git"
        self.events = campaign.root / f"{name}.events"
        self.trace = campaign.root / f"{name}.git-trace"
        self.rows = campaign.root / f"{name}.push-rows"
        self.env = dict(ENV, EVAL_EVENTS=str(self.events), GIT_TRACE=str(self.trace))
        self.env.update(EVAL_PUSH_ROWS=str(self.rows), BUN_INSTALL_CACHE_DIR=str(campaign.root / "bun-cache"))
        self.path.mkdir()
        self.git("init", "-q", "-b", "topic")
        self.set_identity(self.path)
        command([GIT, "init", "-q", "--bare", str(self.remote)], env=ENV)
        self.git("remote", "add", "origin", str(self.remote))
        copy_examples(self.path, campaign.markdown)
        write(self.path / ".gitignore", "node_modules/\n.next/\nnext-env.d.ts\n")
        write(self.path / "bunfig.toml", '[install]\nauto = "disable"\n')
        write(self.path / "scripts/probe.mjs", PROBE)
        write(self.path / "scripts/resolve.mjs", RELEASE)
        write(self.path / "route.txt", "/original\n")
        self.manifest = {
            "name": "champ-git-fixture", "version": "1.0.0", "private": True,
            "packageManager": f"bun@{campaign.bun_version}",
            "scripts": {
                **{name: f"bun scripts/probe.mjs {name}" for name in GATES},
                "preinstall": "bun scripts/probe.mjs preinstall && bun .husky/install.mjs invalidate-checkout",
                "prepare": "bun .husky/install.mjs",
            },
            "devDependencies": {
                name: f"file:{campaign.dependencies / name}"
                for name in ("eslint", "typescript", "next", "semver")
            },
        }
        self.write_manifest()
        self.bun("install", "--no-env-file", HUSKY="0")
        self.initial = self.commit("fixture base")
        hook = self.path / ".git/hooks/pre-push"
        write(hook, '#!/bin/sh\ntee "$EVAL_PUSH_ROWS" | .husky/pre-push "$@"\n')
        hook.chmod(0o755)

    def set_identity(self, cwd):
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid")):
            self.git("config", key, value, cwd=cwd)

    def git(self, *args, cwd=None, **kwargs):
        return command([GIT, *args], cwd or self.path, self.env, **kwargs).stdout.strip()

    def bun(self, *args, cwd=None, error=None, input_text=None, **env):
        return command([BUN, *args], cwd or self.path, {**self.env, **env}, input_text, error)

    def event_rows(self):
        return [json.loads(line) for line in self.events.read_text().splitlines()]

    def changed_manifest(self, value):
        if value is None:
            self.manifest.pop("version", None)
        else:
            self.manifest["version"] = value
        self.write_manifest()

    def write_manifest(self):
        write(self.path / "package.json", json.dumps(self.manifest, indent=2) + "\n")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def revision(self, version, route="/changed"):
        self.changed_manifest(version)
        write(self.path / "route.txt", f"{route}\n")
        return self.commit("fixture revision")

    def seed(self, ref, commit):
        self.git("--git-dir", str(self.remote), "fetch", "-q", str(self.path), commit)
        self.git("--git-dir", str(self.remote), "update-ref", ref, commit)

    def refs(self):
        return self.git("--git-dir", str(self.remote), "for-each-ref", "--format=%(refname) %(objectname)")

    def prepared(self, cwd=None, error=None, **env):
        this_env = {"HUSKY": "0", **env}
        return self.bun(
            "--no-install", "--no-env-file", "scripts/git-gates.mjs", "prepare-checkout",
            cwd=cwd, error=error, **this_env,
        )

    def push(self, *refspec, error=None, checkouts=(), expected=(), allow_checkout_change=False, **env):
        before_refs = self.refs()
        working_dirs = (self.path, *checkouts)
        before_checkout = [snapshot(checkout) for checkout in working_dirs]
        before_events = len(self.event_rows())
        before_trace = self.trace.stat().st_size
        try:
            command([GIT, "push", "origin", *refspec], self.path, {**self.env, **env}, error=error)
        except AssertionError as failure:
            observed = "Remote refs unchanged" if self.refs() == before_refs else "Remote refs changed"
            raise AssertionError(f"{failure} {observed}.") from failure
        if error is not None:
            assert self.refs() == before_refs, "Rejected push moved one or more remote refs"
        if not allow_checkout_change:
            assert [snapshot(checkout) for checkout in working_dirs] == before_checkout, "Push changed checkout bytes"
        got = self.event_rows()[before_events:]
        assert [(name, sha) for name, sha, _ in got] == list(expected), got
        trace = self.trace.read_bytes()[before_trace:].decode()
        assert not re.search(r"built-in: git (?:checkout|switch|stash|reset|clone|worktree add)\b", trace), trace
        return got

    def raw_rows(self, data, error):
        before = self.refs()
        working = snapshot(self.path)
        self.bun(
            "--no-install", "--no-env-file", "scripts/git-gates.mjs", "pre-push", "origin", str(self.remote),
            input_text=data, error=error,
        )
        assert self.refs() == before and snapshot(self.path) == working

    def resolve(self, branch, commit, *, release=False, error=None):
        args = ["--no-install", "--no-env-file", "scripts/resolve.mjs", branch, commit]
        if release:
            args.append(str(self.remote))
        result = self.bun(*args, error=error)
        return json.loads(result.stdout) if error is None else result.stderr.strip()


def gate_events(*shas):
    return tuple((gate, sha) for sha in shas for gate in GATES)


def mixed(fixture):
    fixture.git("branch", "-m", "main")
    fixture.git("tag", "v1.0.0")
    fixture.push("refs/tags/v1.0.0")
    assert fixture.refs() == f"refs/tags/v1.0.0 {fixture.initial}"
    fixture.seed("refs/heads/main", fixture.initial)
    fixture.git("branch", "-m", "topic")
    newer = fixture.revision("1.1.0")
    fixture.prepared()
    fixture.git("tag", "v1.1.0")
    fixture.push(
        "HEAD:refs/heads/main", "HEAD:refs/heads/qa", "refs/tags/v1.1.0", expected=gate_events(newer),
    )
    assert f"refs/heads/main {newer}" in fixture.refs()
    assert f"refs/heads/qa {newer}" in fixture.refs()
    assert f"refs/tags/v1.1.0 {newer}" in fixture.refs()
    invalid = fixture.revision("1.1.0", "/equal")
    fixture.git("tag", "mixed-reject")
    orders = []
    for refs in (
        ("HEAD:refs/heads/main", "refs/tags/mixed-reject"),
        ("refs/tags/mixed-reject", "HEAD:refs/heads/main"),
    ):
        fixture.push(*refs, error="requires a version higher")
        orders.append([row.split()[2] for row in fixture.rows.read_text().splitlines()])
    branch = f"HEAD {invalid} refs/heads/main {newer}\n"
    tag = f"refs/tags/mixed-reject {invalid} refs/tags/mixed-reject {ZERO}\n"
    fixture.raw_rows(branch + tag, "requires a version higher")
    fixture.raw_rows(tag + branch, "requires a version higher")
    fixture.raw_rows(f"HEAD {invalid} refs/notes/release {ZERO}\n", "unsupported destination update")
    fixture.raw_rows(f"HEAD {invalid} refs/heads/main not-an-oid\n", "Malformed pre-push ref row")
    fixture.raw_rows(branch + branch, "duplicate")
    return {"tag_only_gate_calls": 0, "mixed_shared_sha_gate_calls": 3, "real_hook_row_orders": orders,
            "direct_hook_orders": 2, "rejected_remote_refs_changed": False}


def version_update(fixture, previous, outgoing, error, *, prepare=False):
    if previous == "absent-file":
        (fixture.path / "package.json").unlink()
        previous_sha = fixture.commit("fixture with absent old manifest")
        fixture.write_manifest()
    elif previous == "1.0.0":
        previous_sha = fixture.initial
    else:
        previous_sha = fixture.revision(previous, "/previous")
    fixture.seed("refs/heads/main", previous_sha)
    if outgoing == "absent-file":
        (fixture.path / "package.json").unlink()
        next_sha = fixture.commit("fixture with absent new manifest")
    else:
        next_sha = fixture.revision(outgoing)
    if error is None or prepare:
        fixture.prepared()
    fixture.push("HEAD:refs/heads/main", error=error, expected=gate_events(next_sha) if error is None else ())
    return {"previous": previous, "outgoing": outgoing, "push": error or "accepted"}


def branch_edges(fixture):
    fixture.seed("refs/heads/main", fixture.initial)
    fixture.push(":refs/heads/main", error="Deletion of protected")
    outgoing = fixture.revision("2.0.0")
    fixture.push("HEAD:refs/heads/prod/guide", error="project-approved")
    remote_tip = fixture.revision("2.0.1", "/remote-tip")
    fixture.seed("refs/heads/main", remote_tip)
    replacement = fixture.revision("10.0.0", "/replacement")
    fixture.git("checkout", "-q", "-b", "sibling", fixture.initial)
    sibling = fixture.revision("9.0.0", "/sibling")
    fixture.push("+HEAD:refs/heads/main", error="non-fast-forward")
    fixture.git("replace", sibling, replacement)
    fixture.git("merge-base", "--is-ancestor", remote_tip, sibling)
    fixture.push("+HEAD:refs/heads/main", error="non-fast-forward")
    assert fixture.git("show", f"{sibling}:route.txt") == "/replacement"
    fixture.git("replace", "-d", sibling)
    fixture.raw_rows(
        f"HEAD {outgoing} refs/heads/main {'1' * 40}\n", "is unavailable",
    )
    return "Protected deletion, unapproved lane, higher-version force update, replacement ref and missing old SHA rejected"


def creation_and_project(fixture):
    fixture.prepared()
    fixture.push("HEAD:refs/heads/main", expected=gate_events(fixture.initial))
    fixture.git("config", "--local", "--add", "champ.productionLane", "guide")
    fixture.git("tag", "guide/3.0.0")
    fixture.push("HEAD:refs/heads/prod/guide", expected=gate_events(fixture.initial))
    fixture.push(":refs/heads/prod/guide", error="Deletion of protected")
    candidate = fixture.revision("1.0.0")
    fixture.prepared()
    fixture.push("HEAD:refs/heads/prod/guide", error="No local guide release tag")
    fixture.git("tag", "-a", "guide/3.1.0", "-m", "fixture candidate")
    fixture.push("HEAD:refs/heads/prod/guide", error="No remote guide release tag")
    fixture.push("refs/tags/guide/3.0.0")
    fixture.git("tag", "guide/3.0.1", fixture.initial)
    fixture.push("refs/tags/guide/3.0.1")
    fixture.push("HEAD:refs/heads/prod/guide", error="Conflicting guide tags")
    fixture.push(":refs/tags/guide/3.0.1")
    fixture.git("tag", "guide/3.2.0")
    fixture.push("HEAD:refs/heads/prod/guide", error="Conflicting guide tags")
    fixture.git("tag", "-d", "guide/3.2.0")
    fixture.git("tag", "guide/not-semver")
    fixture.push("HEAD:refs/heads/prod/guide", error="stable X.Y.Z")
    fixture.git("tag", "-d", "guide/not-semver")
    fixture.push("HEAD:refs/heads/prod/guide", "refs/tags/guide/3.1.0", expected=gate_events(candidate))
    assert f"refs/heads/prod/guide {candidate}" in fixture.refs()
    return "Initial main and project creation accepted; exact old remote and new local project tags govern advancement"


def checkout_guards(fixture):
    fixture.seed("refs/heads/main", fixture.initial)
    branch = "HEAD:refs/heads/main"
    new = fixture.revision("2.0.0")
    stale = fixture.path / ".next/types/stale.d.ts"
    write(stale, "previous route declaration")
    dev = fixture.path / ".next/dev/types/routes.d.ts"
    write(dev, "unrelated stale dev entry")
    failure = f"No clean, prepared existing checkout matches {new}"
    fixture.push(branch, error=failure)
    fixture.prepared()
    assert not stale.exists() and dev.read_text() == "unrelated stale dev entry"
    receipt = fixture.path / "node_modules/.champ-checkout.json"
    real_receipt = receipt.read_text()
    for field in ("checkout", "commit", "packageManager", "manifest", "lockfile", "dependencies", "generatedEntry", "generatedTypes"):
        corrupted = json.loads(real_receipt)
        corrupted[field] = "incorrect fixture evidence"
        write(receipt, json.dumps(corrupted))
        fixture.push(branch, error=failure)
    write(receipt, real_receipt)
    write(fixture.path / "untracked.txt", "dirty outside the script")
    fixture.push(branch, error=failure)
    (fixture.path / "untracked.txt").unlink()
    entry = fixture.path / "next-env.d.ts"
    retained_entry = entry.read_text()
    write(entry, 'import "./.next/dev/types/routes.d.ts";')
    fixture.push(branch, error=failure)
    write(entry, retained_entry)
    types = fixture.path / ".next/types/routes.d.ts"
    retained_types = types.read_text()
    write(types, "export type Route = '/old';")
    fixture.push(branch, error=failure)
    write(types, retained_types)
    executable = fixture.path / "node_modules/.bin/eslint"
    moved = fixture.path / "node_modules/.bin/eslint.disabled"
    executable.rename(moved)
    fixture.push(branch, error=failure)
    moved.rename(executable)
    dependencies = fixture.path / "node_modules"
    old_dependencies = fixture.campaign.root / "replaced-dependencies"
    dependencies.rename(old_dependencies)
    shutil.copytree(old_dependencies, dependencies, symlinks=True)
    fixture.push(branch, error=failure)
    fixture.prepared()
    fixture.bun("install", "--frozen-lockfile", "--no-env-file", HUSKY="0")
    assert not receipt.exists(), "A subsequent install did not invalidate the receipt"
    fixture.push(branch, error=failure)
    fixture.prepared(error='"next" exited with code 10', EVAL_TYPEGEN_FAIL="1")
    assert not receipt.exists(), "A failed generation created preparation evidence"
    fixture.push(branch, error=failure)
    fixture.prepared()
    fixture.push(branch, error='script "test" exited with code 22', expected=gate_events(new), EVAL_TEST_FAIL="1")
    fixture.push(branch, error="changed while verifying", expected=gate_events(new),
                 allow_checkout_change=True, EVAL_MUTATE_TYPES="1")
    fixture.prepared()
    fixture.push(branch, expected=gate_events(new))
    return "Receipt binding, read-only gate failure, and recorded ignored outputs verified; stale dev files left intact"


def frozen_failure_and_pin(fixture):
    fixture.prepared()
    receipt = fixture.path / "node_modules/.champ-checkout.json"
    assert receipt.exists()
    fixture.manifest["devDependencies"].pop("next")
    fixture.write_manifest()
    next_sha = fixture.commit("fixture removes a locked dependency")
    lock = (fixture.path / "bun.lock").read_bytes()
    fixture.prepared(error="Bun install --frozen-lockfile failed")
    assert (fixture.path / "bun.lock").read_bytes() == lock and not receipt.exists()
    fixture.push("HEAD:refs/heads/main", error=f"No clean, prepared existing checkout matches {next_sha}")
    fixture.manifest["packageManager"] = "bun@0.0.1"
    fixture.write_manifest()
    fixture.commit("fixture requires a different Bun version")
    fixture.prepared(error="Use the pinned Bun")
    return "Mismatched manifest and frozen lock failed without a receipt; incorrect Bun pin blocked before installing"


def two_checkouts(fixture):
    fixture.prepared()
    old_lock = (fixture.path / "bun.lock").read_bytes()
    newer = fixture.revision("2.0.0")
    fixture.prepared()
    new_receipt = fixture.path / "node_modules/.champ-checkout.json"
    fixture.git("branch", "qa-source", fixture.initial)
    refs = ("HEAD:refs/heads/main", "qa-source:refs/heads/qa")
    failure = f"No clean, prepared existing checkout matches {fixture.initial}"
    order = gate_events(newer)
    fixture.push(*refs, error=failure, expected=order)
    clone = fixture.campaign.root / f"{fixture.path.name}-clone"
    fixture.git("clone", "-q", "--no-local", str(fixture.path), str(clone))
    fixture.git("checkout", "-q", "--detach", fixture.initial, cwd=clone)
    assert (clone / "bun.lock").read_bytes() == old_lock
    fixture.git("config", "--local", "--add", "champ.existingCheckout", str(clone))
    fixture.prepared(cwd=clone)
    clone_receipt = clone / "node_modules/.champ-checkout.json"
    retained = clone_receipt.read_text()
    shutil.copyfile(new_receipt, clone_receipt)
    fixture.push(*refs, error=failure, expected=order, checkouts=(clone,))
    # Keep all evidence from the clone except the source path to isolate checkout identity.
    clone_evidence = json.loads(retained)
    clone_evidence["checkout"] = json.loads(new_receipt.read_text())["checkout"]
    write(clone_receipt, json.dumps(clone_evidence, separators=(",", ":")))
    fixture.push(*refs, error=failure, expected=order, checkouts=(clone,))
    write(clone_receipt, retained)
    got = fixture.push(*refs, expected=gate_events(newer, fixture.initial), checkouts=(clone,))
    assert [Path(path) for _, _, path in got] == [fixture.path] * 3 + [clone] * 3
    return "Two separate outgoing SHAs verified in their exact ordinary prepared checkouts"


def write_ignored(fixture):
    fixture.prepared()
    fixture.push("HEAD:refs/heads/main", expected=gate_events(fixture.initial),
                 allow_checkout_change=True, EVAL_MUTATE_IGNORED="1")
    assert (fixture.path / ".next/unrecorded-cache").is_file()
    return "An intentionally nonconforming fixture lifecycle wrote unrelated ignored data; the gate does not enforce a general filesystem sandbox"


def release(fixture):
    fixture.git("branch", "main", fixture.initial)
    fixture.git("checkout", "-q", "-b", "release/2.0.0")
    tip = fixture.revision("2.0.0", "/release")
    fixture.git("checkout", "-q", "main")
    write(fixture.path / "main-only.txt", "separate maintenance change\n")
    fixture.commit("fixture main maintenance")
    fixture.git("merge", "-q", "--no-ff", "release/2.0.0", "-m", "fixture release merge")
    merged = fixture.git("rev-parse", "HEAD")
    assert merged != tip and fixture.git("rev-parse", "HEAD^2") == tip
    fixture.prepared()
    fixture.push("HEAD:refs/heads/main", expected=gate_events(merged))
    fixture.resolve("main", merged, release=True, error="Remote tag v2.0.0 must point")
    fixture.git("tag", "similar/v2.0.0")
    fixture.push("refs/tags/similar/v2.0.0")
    fixture.resolve("main", merged, release=True, error="Remote tag v2.0.0 must point")
    fixture.git("tag", "v2.0.0", tip)
    fixture.push("refs/tags/v2.0.0")
    fixture.resolve("main", merged, release=True, error="Remote tag v2.0.0 must point")
    fixture.git("tag", "-f", "v2.0.0", merged)
    fixture.push("+refs/tags/v2.0.0")
    assert fixture.resolve("main", merged, release=True)["version"] == "2.0.0"
    fixture.git("tag", "-fa", "v2.0.0", "-m", "fixture annotated tag", merged)
    fixture.push("+refs/tags/v2.0.0")
    assert fixture.resolve("main", merged, release=True)["commit"] == merged
    fixture.git("tag", "-f", "v2.0.0", tip)
    fixture.push("+refs/tags/v2.0.0")
    fixture.resolve("main", merged, release=True, error="Remote tag v2.0.0 must point")
    fallback = fixture.resolve("prod/guide", merged)
    assert (fallback["context"], fallback["version"], fallback["tag"]) == (
        "verification", f"2.0.0+g{merged[:12]}", None,
    )
    fixture.git("tag", "guide/3.0.0", tip)
    fixture.resolve("prod/guide", merged, release=True, error="No local guide release tag")
    fixture.git("tag", "-a", "guide/3.1.0", "-m", "fixture project tag", merged)
    fixture.resolve("prod/guide", merged, release=True, error="Remote tag guide/3.1.0")
    fixture.push("refs/tags/guide/3.1.0")
    assert fixture.resolve("prod/guide", merged, release=True)["version"] == "3.1.0"
    fixture.git("tag", "guide/3.2.0", merged)
    fixture.resolve("prod/guide", merged, release=True, error="Conflicting guide tags")
    fixture.push("refs/tags/guide/3.2.0")
    fixture.git("tag", "-d", "guide/3.2.0")
    fixture.resolve("prod/guide", merged, release=True, error="Conflicting guide tags")
    fixture.git("checkout", "-q", "-b", "replacement-fixture", fixture.initial)
    substitute = fixture.revision("7.0.0", "/replacement")
    fixture.git("replace", merged, substitute)
    assert json.loads(fixture.git("show", f"{merged}:package.json"))["version"] == "7.0.0"
    assert fixture.resolve("main", merged)["version"] == "2.0.0"
    return {"release_tip": tip, "verified_final_merge": merged, "verified_gate_calls": 3,
            "remote_tag_variants": "missing, similar, wrong, lightweight, annotated, moved, conflicting",
            "replacement_version_ignored": True}


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default=CANDIDATE)
    parser.add_argument("--working-tree", action="store_true", help="Retest an uncommitted reference correction")
    parser.add_argument("--semver", type=Path, help="Path to a real node-semver package")
    parser.add_argument("--case", action="append", help="Run only the specified case ID(s)")
    args = parser.parse_args()
    if args.working_tree:
        markdown = (ROOT / REFERENCE).read_text()
    else:
        markdown = command([GIT, "show", f"{args.revision}:{REFERENCE}"]).stdout
    semver = args.semver or Path(command(["npm", "root", "-g"]).stdout.strip()) / "npm/node_modules/semver"
    if not (semver / "package.json").is_file():
        parser.error("Supply an installed node-semver package with --semver")
    print(json.dumps({"revision": "working tree" if args.working_tree else args.revision,
                      "baseline": BASELINE, "git": command([GIT, "--version"]).stdout.strip(),
                      "bun": command([BUN, "--version"]).stdout.strip(),
                      "semver": json.loads((semver / "package.json").read_text())["version"]}))
    with tempfile.TemporaryDirectory(prefix="champ-pass4b-git-") as temp:
        campaign = Campaign(Path(temp).resolve(), markdown, semver)
        cases = [
            ("E10", "actual push, destination and mixed row orders", mixed),
            ("E11", "protected deletion, non-ancestry and replacement objects", branch_edges),
            ("E11", "initial creation and configured project release lane", creation_and_project),
            ("E11", "numeric prerelease downgrade when the next field increases",
             lambda fixture: version_update(
                 fixture, "2.0.0-9007199254740993.1", "2.0.0-9007199254740992.2",
                 "requires a version higher", prepare=True,
             )),
            ("E12", "receipt, generated types and installed tools", checkout_guards),
            ("E12", "frozen lockfile failure and wrong Bun pin", frozen_failure_and_pin),
            ("E12", "distinct outgoing SHAs and copied evidence", two_checkouts),
            ("E12", "scope of write detection under an injected bad gate", write_ignored),
            ("E14", "merged SHA, resolver and exact local remote tags", release),
        ]
        for previous, outgoing, error in (
            ("1.0.0", "1.1.0", None),
            ("1.0.0", "1.0.0", "requires a version higher"),
            ("1.0.0", "0.9.0", "requires a version higher"),
            ("1.0.0+old", "1.0.0+new", "requires a version higher"),
            ("1.0.0", "01.0.0", "Missing or invalid package.json SemVer"),
            ("1.0.0", None, "Missing or invalid package.json SemVer"),
            (None, "1.1.0", "Missing or invalid package.json SemVer"),
            ("invalid", "1.1.0", "Missing or invalid package.json SemVer"),
            ("1.0.0", "absent-file", "Cannot read a valid package.json"),
            ("absent-file", "1.1.0", "Cannot read a valid package.json"),
            ("1.0.0", "2.0.0-rc.01", "Missing or invalid package.json SemVer"),
            ("2.0.0-rc.2", "2.0.0-rc.10", None),
            ("2.0.0-rc.10", "2.0.0-rc.2", "requires a version higher"),
            ("2.0.0-alpha", "2.0.0-alpha.1", None),
            ("2.0.0-alpha.1", "2.0.0-alpha.beta", None),
            ("2.0.0-beta", "2.0.0-alpha.beta", "requires a version higher"),
            ("2.0.0-9007199254740992", "2.0.0-9007199254740993", None),
            ("2.0.0-rc.10", "2.0.0", None),
            ("2.0.0", "2.0.0-rc.10", "requires a version higher"),
        ):
            cases.append(("E11", f"SemVer {previous} -> {outgoing}",
                          lambda fixture, old=previous, new=outgoing, failure=error:
                          version_update(fixture, old, new, failure)))
        for case, name, exercise in cases:
            if not args.case or case in args.case:
                campaign.case(case, name, exercise)
        total = len(campaign.results)
        passed = sum(row["status"] == "Pass" for row in campaign.results)
    print(json.dumps({"fixtures": total, "passed": passed, "failed": total - passed,
                      "subprocess_calls": dict(COMMANDS), "seconds": round(time.monotonic() - started, 2),
                      "cleanup": "temporary repositories, remotes and dependencies removed"}))
    return 0 if total and total == passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
