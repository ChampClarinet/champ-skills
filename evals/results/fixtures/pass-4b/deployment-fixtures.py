#!/usr/bin/env python3
"""Execute the published deploy scripts with disposable local Git and platform doubles.

Run from the skills repo: python3 evals/results/fixtures/pass-4b/deployment-fixtures.py
Use --semver for another local semver package. --socket-http runs the readiness mock
through a real localhost HTTP listener when the execution sandbox allows binding.
Use --native-time to retain the adapter's unaccelerated readiness deadlines.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import functools
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

CANDIDATE = "83a97ac1c607b04f0a3ecd8e1c313a1cc0ed5681"
REFERENCES = "skills/frameworks/next/app-router-discipline/references"
RELEASE = "skills/engineering/git-workflow/references/release.md"
SCRIPT = Path(__file__).resolve()
PRIVATE = ("SYNTHETIC_PASS4B_RUNTIME_" + "A" * 43)[:43]
OLD_CONTAINER = "1" * 64
NEW_CONTAINER = "2" * 64
OLD_IMAGE = "sha256:" + "a" * 64
NEW_IMAGE = "sha256:" + "b" * 64
WRONG_IMAGE = "sha256:" + "c" * 64
OLD_VERSION = "1.2.3"
NEW_VERSION = "1.3.0"
STAGED_ID = "dpl_pass4b_candidate"
OLD_ID = "dpl_pass4b_previous"


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def execute(args, cwd=None, env=None, expected=0, timeout=90):
    result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    assert result.returncode == expected, (args, result.returncode, result.stdout, result.stderr)
    return result.stdout.strip(), result.stderr.strip()


def git(cwd, *args):
    return execute(["git", *args], cwd=cwd)[0]


def blocks(text, language):
    return re.findall(r"^\s*```" + language + r"\n(.*?)^\s*```", text, re.M | re.S)


def snippet(text, language, path):
    return next(block for block in blocks(text, language) if block.startswith(f"// {path}\n"))


def trace(action, **data):
    with (Path(os.environ["PASS4B_FIXTURE"]) / "trace.jsonl").open("a") as target:
        target.write(json.dumps({"action": action, **data}) + "\n")


def fixture_state():
    return Path(os.environ["PASS4B_FIXTURE"]) / "state.json"


def get_state():
    return json.loads(fixture_state().read_text())


def save_state(state):
    target = fixture_state()
    scratch = target.with_suffix(".tmp")
    scratch.write_text(json.dumps(state))
    scratch.replace(target)


def insert_fault(state, at):
    if state["mode"] in ("cleanup_success", "cleanup_failure") and at == "build":
        write(Path(state["deployment"]) / "sample.lock" / "sticky", "")
    scratch_dirs = sorted(Path(os.environ["TMPDIR"]).glob("next-deploy-*"))
    if state["mode"] == "record_initial_error" and at == "find_previous_after_build":
        (Path(state["deployment"]) / f"sample-{scratch_dirs[0].name}.json").mkdir()
    if state["mode"] == "record_update_error" and at == "create":
        (Path(state["deployment"]) / f"sample-{scratch_dirs[0].name}.json.tmp").mkdir()


def docker(args):
    assert args[:2] == ["--context", "fixture-local"], args
    command = args[2:]
    state = get_state()
    mode = state["mode"]
    if command[:2] == ["context", "inspect"]:
        trace("context")
        print("ssh://fixture-remote.invalid" if mode == "remote_context" else "unix:///fixture.sock")
    elif command[0] == "run":
        trace("runtime_preflight")
        assert PRIVATE not in " ".join(args)
        host_env = Path(command[command.index("--env-file") + 1])
        bind = command[command.index("--mount") + 1]
        schema = Path(bind.split(",source=", 1)[1].split(",target=", 1)[0])
        env = {**os.environ, **dict(line.split("=", 1) for line in host_env.read_text().splitlines() if line)}
        # Execute the actual copied schema as a local counterpart to the isolated container check.
        result = subprocess.run([
            "bun", "--no-install", "--no-env-file", "-e",
            f'import {{parseServerEnv}} from {json.dumps(str(schema))}; parseServerEnv(process.env);',
        ], env=env, capture_output=True)
        if result.returncode:
            return 1
    elif command[:2] == ["container", "ls"]:
        trace("list")
        if state["built"]:
            insert_fault(state, "find_previous_after_build")
        if state["serving"] == "old":
            print(OLD_CONTAINER)
    elif command[:2] == ["buildx", "inspect"]:
        trace("builder_inspect", named=command[2], selected_default="remote-other")
        if mode == "builder_missing":
            return 1
        print("Driver: docker-container" if mode == "builder_driver" else "Driver: docker")
        print("Endpoint: ssh://fixture-remote.invalid" if mode == "builder_endpoint" else "Endpoint: fixture-local")
        print("Status: inactive" if mode == "builder_inactive" else "Status: running")
        if mode == "builder_multinode":
            print("Endpoint: second-node")
    elif command[:2] == ["buildx", "build"]:
        trace("build", named=command[command.index("--builder") + 1], args=command)
        assert command[command.index("--builder") + 1] == "fixture-local"
        assert state["serving"] == "old"
        assert PRIVATE not in " ".join(args)
        context = Path.cwd()
        assert (context / "original.txt").read_text() == "original candidate source"
        assert not any((context / name).exists() for name in [".git", ".env", "node_modules"])
        assert PRIVATE.encode() not in b"".join(path.read_bytes() for path in context.rglob("*") if path.is_file())
        insert_fault(state, "build")
        if mode in ("build_error", "cleanup_failure"):
            return 1
        state["built"] = True
        save_state(state)
        if mode == "tag_moves":
            git(Path(state["remote"]), "update-ref", "refs/tags/v" + NEW_VERSION, state["old_sha"])
    elif command[:2] == ["image", "inspect"]:
        if command[-1] == OLD_IMAGE:
            print(OLD_IMAGE, OLD_VERSION, state["old_sha"])
        elif mode == "built_wrong_label":
            print(NEW_IMAGE, OLD_VERSION, state["new_sha"])
        else:
            print(NEW_IMAGE, NEW_VERSION, state["new_sha"])
    elif command[:2] == ["container", "inspect"]:
        identifier = command[-1]
        fmt = command[command.index("--format") + 1]
        if fmt == "{{.Image}}":
            print(OLD_IMAGE)
        elif fmt == "{{.State.Running}}":
            print("true" if state["serving"] == "old" else "false")
        elif identifier == OLD_CONTAINER:
            print(OLD_IMAGE, "true healthy")
        else:
            image = WRONG_IMAGE if mode == "wrong_image" else NEW_IMAGE
            health = "unhealthy" if mode == "readiness_timeout" else "healthy"
            print(image, "true", health)
    elif command[:2] == ["container", "create"]:
        recovery = [path for path in Path(state["deployment"]).glob("*.json") if path.is_file()]
        assert len(recovery) == 1
        record = json.loads(recovery[0].read_text())
        assert record["candidate"]["name"] == command[command.index("--name") + 1]
        assert "container" not in record["candidate"]
        assert record["candidate"]["image"] == command[-1] == NEW_IMAGE
        trace("create", prior_record=True)
        insert_fault(state, "create")
        print(NEW_CONTAINER)
    elif command[:2] == ["container", "stop"]:
        record = json.loads(next(Path(state["deployment"]).glob("*.json")).read_text())
        assert record["candidate"]["container"] == NEW_CONTAINER
        assert command[-1] == OLD_CONTAINER
        trace("stop_old", record_has_id=True)
        state["serving"] = None
        save_state(state)
    elif command[:2] == ["container", "start"]:
        state["serving"] = "new" if command[-1] == NEW_CONTAINER else "old"
        if state["serving"] == "old":
            state["recovering"] = True
        trace("start_" + state["serving"])
        save_state(state)
    elif command[:2] == ["container", "rm"]:
        assert command[-1] == NEW_CONTAINER
        trace("remove_new")
        state["serving"] = None
        save_state(state)
    else:
        raise AssertionError(command)
    return 0


def response(state):
    mode = state["mode"]
    if state["serving"] is None:
        return 503, {"ready": False}
    if state["serving"] == "old":
        if state.get("recovering") and mode == "recovery_unverified":
            return 503, {"ready": False}
        return 200, {"version": OLD_VERSION}
    if mode in ("wrong_version", "recovery_unverified", "manual_recovery"):
        return 200, {"version": OLD_VERSION}
    return 200, {"version": NEW_VERSION}


@contextmanager
def listener(state_path, enabled):
    if not enabled:
        yield 3010
        return

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == "/api/ready"
            status, data = response(json.loads(state_path.read_text()))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join()


def vercel(args):
    state = get_state()
    if state["mode"].startswith("archive_") and args[0] == "deploy":
        trace("upload_invoked")
    if args[0] == "deploy":
        assert "--prod" in args and "--skip-domain" in args
        source = Path(args[args.index("--cwd") + 1])
        assert not (source / ".git").exists()
        assert (source / "original.txt").read_text() == "original candidate source"
        assert (source / "tracked-build-marker.txt").read_text() == "$Format:%H$"
        assert not any((source / name).exists() for name in [".env", "node_modules"])
        assert "HUSKY=0" in args and f"NEXT_PUBLIC_APP_VERSION={NEW_VERSION}" in args
        assert PRIVATE not in " ".join(args)
        install_env = {**os.environ, "HUSKY": "0", "BUN_INSTALL_CACHE_DIR": str(source.parent / "cache")}
        out, error = execute(["bun", "install", "--frozen-lockfile"], cwd=source, env=install_env)
        assert "bun .husky/install.mjs" in out + error
        assert (source / "node_modules" / "fixture-dependency" / "package.json").is_file()
        trace("stage", deployment=STAGED_ID, target="Production", archive_marker="original",
              install="HUSKY=0 frozen install in no-Git archive", domain=state["domain"],
              scratch=str(source.parent))
        state["stage"] = STAGED_ID
        state["staged_version"] = NEW_VERSION
        print(STAGED_ID)
    elif args[:2] == ["promote", STAGED_ID]:
        assert state["stage"] == STAGED_ID and state["domain"] == OLD_ID
        trace("promote", deployment=STAGED_ID)
        state["domain"] = STAGED_ID
        state["served"] = state["staged_version"]
    else:
        raise AssertionError(args)
    save_state(state)
    return 0


class Fixture:
    def __init__(self, worker, snippets, semver, bun_version, mode, lane="main"):
        self.worker = worker
        self.repo = worker / "source"
        self.remote = worker / "origin.git"
        self.state_dir = worker / "deployment"
        self.state_path = worker / "state.json"
        self.trace_path = worker / "trace.jsonl"
        self.runtime = write(worker / "runtime.env", f"APP_SIGNING_KEY={PRIVATE}\n")
        self.state_dir.mkdir()
        self.repo.mkdir()
        self.lane = lane
        git(self.remote.parent, "init", "--bare", str(self.remote))
        git(self.repo, "init", "-b", lane)
        git(self.repo, "config", "user.name", "Pass 4B fixture")
        git(self.repo, "config", "user.email", "pass4b@example.invalid")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        self.manifest(bun_version, OLD_VERSION)
        write(self.repo / ".gitignore", ".env\nnode_modules/\n")
        write(self.repo / "original.txt", "previous source")
        write(self.repo / "tracked-build-marker.txt", "$Format:%H$")
        for path, content in snippets.items():
            write(self.repo / path, content)
        write(self.repo / "src" / "fixture-dependency" / "package.json",
              json.dumps({"name": "fixture-dependency", "version": "1.0.0"}))
        execute(["bun", "install", "--lockfile-only", "--ignore-scripts"], cwd=self.repo, env={
            **os.environ, "TMPDIR": str(worker), "BUN_INSTALL_CACHE_DIR": str(worker / "cache"),
        })
        assert (self.repo / "bun.lock").is_file()
        self.old_sha = self.commit("previous")
        self.manifest(bun_version, NEW_VERSION)
        write(self.repo / "original.txt", "original candidate source")
        self.sha = self.commit("candidate")
        git(self.repo, "push", "origin", lane)
        deps = self.repo / "node_modules"
        deps.mkdir()
        (deps / "semver").symlink_to(semver, target_is_directory=True)
        write(self.repo / ".env", f"APP_SIGNING_KEY={PRIVATE}\n")
        self.bun_version = bun_version
        bin_dir = worker / "bin"
        for name in ("docker", "vercel"):
            wrapper = write(bin_dir / name, f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(SCRIPT))} {name} \"$@\"\n")
            wrapper.chmod(0o700)
        tmpdir = worker / "scratch"
        tmpdir.mkdir()
        self.env = {**os.environ, "PASS4B_FIXTURE": str(worker), "TMPDIR": str(tmpdir),
                    "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"]}
        write(self.state_path, json.dumps({
            "mode": mode, "serving": "old", "built": False, "deployment": str(self.state_dir),
            "old_sha": self.old_sha, "new_sha": self.sha, "remote": str(self.remote),
            "domain": OLD_ID, "served": OLD_VERSION,
        }))

    def manifest(self, bun_version, version):
        write(self.repo / "package.json", json.dumps({
            "name": "pass4b-deploy", "version": version, "packageManager": f"bun@{bun_version}",
            "dependencies": {"fixture-dependency": "file:./src/fixture-dependency"},
            "scripts": {"prepare": "bun .husky/install.mjs"},
        }))

    def commit(self, message):
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", message)
        return git(self.repo, "rev-parse", "HEAD")

    def tag(self, kind):
        tag = ("v" if self.lane == "main" else "sample/") + NEW_VERSION
        target = self.old_sha if kind == "wrong" else self.sha
        if kind == "missing":
            return
        if kind == "similar":
            tag += "-lookalike"
        if kind == "annotated":
            git(self.repo, "tag", "-a", tag, target, "-m", "fixture")
        else:
            git(self.repo, "tag", tag, target)
        git(self.repo, "push", "origin", f"refs/tags/{tag}")
        if kind in ("conflict", "remote_conflict"):
            git(self.repo, "tag", "sample/1.4.0", self.sha)
            git(self.repo, "push", "origin", "refs/tags/sample/1.4.0")
            if kind == "remote_conflict":
                git(self.repo, "tag", "-d", "sample/1.4.0")

    def install_replacement(self):
        write(self.repo / "original.txt", "replacement source that must stay out of archives")
        alien = self.commit("replacement")
        git(self.repo, "reset", "--hard", self.sha)
        git(self.repo, "replace", self.sha, alien)
        assert git(self.repo, "show", f"{self.sha}:original.txt").startswith("replacement")

    def arm_archive_fault(self, mode):
        line = "original.txt export-ignore" if mode == "archive_omit" else "tracked-build-marker.txt export-subst"
        write(self.repo / ".git" / "info" / "attributes", line + "\n")
        assert not git(self.repo, "status", "--porcelain=v1")
        archive = subprocess.check_output(
            ["git", "--no-replace-objects", "archive", "--format=tar", self.sha], cwd=self.repo,
        )
        header = subprocess.check_output(["git", "get-tar-commit-id"], cwd=self.repo, input=archive)
        assert header.decode().strip() == self.sha
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            if mode == "archive_omit":
                assert "original.txt" not in tar.getnames()
            else:
                assert tar.extractfile("tracked-build-marker.txt").read() == self.sha.encode()

    def events(self):
        return [json.loads(row) for row in self.trace_path.read_text().splitlines()] if self.trace_path.exists() else []


def check_docker(example, semver, bun, socket_http, native_time, spec):
    mode, tag, expected, diagnostic, end, effects = spec
    with tempfile.TemporaryDirectory(prefix="p4b-docker-") as tmp:
        worker = Path(tmp).resolve()
        fixture = Fixture(worker, example, semver, bun, mode,
                          lane="prod/sample" if tag in ("conflict", "remote_conflict") else "main")
        fixture.tag(tag)
        if mode == "replacement":
            fixture.install_replacement()
        if mode.startswith("archive_"):
            fixture.arm_archive_fault(mode)
        config = {
            "kind": "docker", "target": "sample", "branch": fixture.lane, "remote": "origin",
            "dockerContext": "fixture-local", "platform": "linux/amd64",
            "bunImage": f"oven/bun:{bun}-slim@sha256:" + "d" * 64,
            "siteOrigin": "https://public-marker.example.invalid",
            "runtimeEnvFile": str(fixture.runtime), "stateDir": str(fixture.state_dir),
            "allowInitial": False,
            "rollback": "manual" if mode == "manual_recovery" else "authorized-compatible",
        }
        if mode == "bad_input":
            config["siteOrigin"] = "secret-marker://invalid"
        if mode == "bad_runtime":
            write(fixture.runtime, "APP_SIGNING_KEY=invalid-runtime-marker\n")
        with listener(fixture.state_path, socket_http) as port:
            preload = ("" if native_time else CLOCK) + ("" if socket_http else FETCH_DOUBLE)
            preflight = write(worker / "preload.mjs", preload)
            config["hostPort"] = port
            target = write(worker / "target.json", json.dumps(config))
            sha = fixture.old_sha if mode == "wrong_revision" else fixture.sha
            begin = time.monotonic()
            stdout, stderr = execute(["sh", "deploy.sh", str(target), sha], cwd=fixture.repo,
                                     env={**fixture.env, "BUN_OPTIONS": f"--preload {preflight}"},
                                     expected=expected, timeout=150)
            elapsed = time.monotonic() - begin

        assert diagnostic in stdout + stderr, (mode, stdout, stderr, [event["action"] for event in fixture.events()])
        assert PRIVATE not in stdout + stderr and "invalid-runtime-marker" not in stdout + stderr
        assert json.loads(fixture.state_path.read_text())["serving"] == end, mode
        events = fixture.events()
        order = [event["action"] for event in events if event["action"] in {
            "build", "create", "stop_old", "start_new", "remove_new", "start_old",
        }]
        assert order == effects, (mode, order)
        if any(event["action"] == "build" for event in events):
            assert any(event["action"] == "builder_inspect" for event in events)
        if mode == "record_update_error":
            record = json.loads(next(fixture.state_dir.glob("*.json")).read_text())
            assert record["candidate"]["name"].startswith("sample-next-deploy-")
            assert "container" not in record["candidate"]
        if mode == "readiness_timeout":
            low, high = (60, 95) if native_time else (0.5, 60)
            assert low < elapsed < high, elapsed
        if mode.startswith("cleanup_"):
            assert "Cleanup warning" in stderr, (mode, stderr)
        else:
            assert not list(fixture.state_dir.glob("*.lock"))
        assert PRIVATE not in fixture.trace_path.read_text() if fixture.trace_path.exists() else True
        return f"Docker simulation {mode}/{tag}: exit={expected}, elapsed={elapsed:.2f}s, effects={','.join(order) or 'none'}, running={end or 'none'}"


CLOCK = """
import { readFileSync as readClockState } from "node:fs";
let skippedWait = 0;
const realNow = performance.now.bind(performance);
const realSleep = Bun.sleep.bind(Bun);
Object.defineProperty(performance, "now", {value: () => realNow() + skippedWait});
// Advance the test clock across retry sleeps after replacement. The existing service
// retains its original deadline so scheduling cannot consume its readiness budget.
Bun.sleep = (ms) => {
  const state = JSON.parse(readClockState(process.env.PASS4B_FIXTURE + "/state.json"));
  if (state.serving !== "new" && !state.recovering) return realSleep(ms);
  const actualWait = ms / 20;
  skippedWait += ms - actualWait;
  return realSleep(actualWait);
};
"""
FETCH_DOUBLE = """
import {readFileSync} from "node:fs";
globalThis.fetch = async (url) => {
  if (!/^http:\\/\\/127\\.0\\.0\\.1:\\d+\\/api\\/ready$/u.test(url)) throw new Error("Unexpected request");
  const state = JSON.parse(readFileSync(process.env.PASS4B_FIXTURE + "/state.json"));
  if (state.serving === "old" && !(state.recovering && state.mode === "recovery_unverified")) {
    return Response.json({version: "1.2.3"});
  }
  if (state.serving === "new") {
    const wrong = ["wrong_version", "recovery_unverified", "manual_recovery"].includes(state.mode);
    return Response.json({version: wrong ? "1.2.3" : "1.3.0"});
  }
  return Response.json({ready: false}, {status: 503});
};
"""


def check_vercel(example, shell, semver, bun, spec):
    mode, tag, preflight, promoted = spec
    with tempfile.TemporaryDirectory(prefix="p4b-vercel-") as tmp:
        worker = Path(tmp).resolve()
        fixture = Fixture(worker, example, semver, bun, mode,
                          lane="prod/sample" if tag in ("conflict", "remote_conflict") else "main")
        fixture.tag(tag)
        if mode == "replacement":
            fixture.install_replacement()
        if mode.startswith("archive_"):
            fixture.arm_archive_fault(mode)
        env = {**fixture.env, "RELEASE_BRANCH": fixture.lane, "RELEASE_SHA": fixture.sha,
               "RELEASE_REMOTE": "origin", "VERCEL_SCOPE": "fixture-team", "VERCEL_PROJECT": "fixture-project"}
        gate, stage = shell
        gate += '\nprintf "%s" "$VERSION"\n'

        routing = json.loads(fixture.state_path.read_text())
        # The following model is external platform policy, not an executable candidate adapter.
        authorized = mode != "promotion_unauthorized"
        hosted_evidence = mode != "controls_unknown"
        auto_assign = mode == "automatic_assignment"
        runtime_only = mode != "missing_private_source"
        build_visible = mode in ("missing_private_source", "approved_build_exception")
        approved_exception = mode == "approved_build_exception"
        if auto_assign:
            routing["domain"] = "dpl_untagged_auto"
            routing["served"] = "untagged"
        blocked = not hosted_evidence or auto_assign or (build_visible and not (runtime_only or approved_exception))
        if blocked:
            assert not preflight and not promoted
            assert not fixture.events()
            return f"Vercel policy model {mode}: promotion blocked, observed domain={routing['domain']}"

        result = subprocess.run(["sh", "-c", gate], cwd=fixture.repo, env=env, capture_output=True, text=True)
        assert (result.returncode == 0) == preflight, result.stderr
        if not preflight:
            assert not fixture.events()
            return f"Vercel simulation {mode}/{tag}: release gate blocked staging"
        version = result.stdout
        assert version == NEW_VERSION
        env["VERSION"] = version
        if mode.startswith("archive_"):
            stage_result = subprocess.run(["sh", "-c", stage], cwd=fixture.repo, env=env, capture_output=True, text=True)
            assert stage_result.returncode != 0 and "archive" in stage_result.stderr.lower() and not fixture.events(), (
                stage_result.returncode, [event["action"] for event in fixture.events()], stage_result.stderr,
            )
            return f"Vercel simulation {mode}/{tag}: mutated archive input rejected before external CLI"
        deployment, _ = execute(["sh", "-c", stage], cwd=fixture.repo, env=env)
        assert deployment == STAGED_ID
        assert not Path(fixture.events()[0]["scratch"]).exists(), "Vercel staged checkout leaked"
        routing = json.loads(fixture.state_path.read_text())
        assert routing["domain"] == OLD_ID and routing["stage"] == STAGED_ID and routing["staged_version"] == version
        if mode == "tag_moves":
            git(fixture.remote, "update-ref", "refs/tags/v" + NEW_VERSION, fixture.old_sha)
        recheck = subprocess.run(["sh", "-c", gate], cwd=fixture.repo, env=env, capture_output=True, text=True)
        if authorized and recheck.returncode == 0 and recheck.stdout == version:
            execute(["vercel", "promote", deployment, "--scope", env["VERCEL_SCOPE"]], cwd=fixture.repo, env=env)
        routing = json.loads(fixture.state_path.read_text())
        assert (routing["domain"] == STAGED_ID) == promoted
        assert routing["served"] == (NEW_VERSION if promoted else OLD_VERSION)
        assert [event["action"] for event in fixture.events()] == ["stage"] + (["promote"] if promoted else [])
        return f"Vercel simulation {mode}/{tag}: stage=Production, old domain retained during staging, recheck={recheck.returncode}, promoted={promoted}"


def load_examples(revision):
    def read(path):
        if revision == "working":
            return Path(path).read_text()
        return git(Path.cwd(), "show", f"{revision}:{path}") + "\n"
    refs = {name: read(f"{REFERENCES}/{name}.md")
            for name in ["docker-deployment", "configuration", "vercel-deployment"]}
    docker_text = refs["docker-deployment"]
    config_text = refs["configuration"]
    release = read(RELEASE)
    example = {
        "deploy.sh": blocks(docker_text, "sh")[0],
        "scripts/deploy.mjs": snippet(docker_text, "js", "scripts/deploy.mjs"),
        "scripts/release-version.mjs": snippet(release, "js", "scripts/release-version.mjs"),
        ".husky/install.mjs": snippet(release, "js", ".husky/install.mjs"),
        "src/config/env.public.ts": snippet(config_text, "ts", "src/config/env.public.ts"),
        "src/config/env.server.schema.ts": snippet(config_text, "ts", "src/config/env.server.schema.ts"),
        "Dockerfile": blocks(docker_text, "dockerfile")[0],
        ".dockerignore": blocks(docker_text, "dockerignore")[0],
        "bunfig.toml": '[install]\nauto = "disable"\n',
    }
    snapshot = "scripts/release-snapshot.mjs"
    if f"// {snapshot}\n" in release:
        example[snapshot] = snippet(release, "js", snapshot)
    return example, blocks(refs["vercel-deployment"], "sh")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default=CANDIDATE)
    parser.add_argument("--semver", type=Path)
    parser.add_argument("--socket-http", action="store_true")
    parser.add_argument("--native-time", action="store_true")
    parser.add_argument("--match", help="Run modes matching this regular expression.")
    args = parser.parse_args()
    if args.semver is None:
        npm = Path(shutil.which("npm")).resolve()
        args.semver = npm.parents[1] / "node_modules" / "semver"
    semver = args.semver.resolve()
    assert (semver / "package.json").is_file(), "Supply the directory of a real local semver package with --semver."
    bun, _ = execute(["bun", "--version"])
    examples, vercel_shell = load_examples(args.revision)
    print(f"revision={args.revision} bun={bun} semver={json.loads((semver / 'package.json').read_text())['version']}"
          f" readiness={'loopback HTTP' if args.socket_http else 'fetch double'}"
          f" retry clock={'real' if args.native_time else 'accelerated'}", flush=True)

    build = ["build"]
    staged = build + ["create"]
    forward = staged + ["stop_old", "start_new"]
    recover = forward + ["remove_new", "start_old"]
    docker_specs = [
        ("happy", "lightweight", 0, "Serving " + NEW_VERSION, "new", forward),
        ("replacement", "annotated", 0, "Serving " + NEW_VERSION, "new", forward),
        ("bad_input", "lightweight", 1, "NEXT_PUBLIC_SITE_ORIGIN", "old", []),
        ("bad_runtime", "lightweight", 1, "Runtime preflight failed", "old", []),
        ("wrong_revision", "lightweight", 1, "exact SHA", "old", []),
        ("remote_context", "lightweight", 1, "local Docker socket", "old", []),
        ("builder_missing", "lightweight", 1, "failed", "old", []),
        ("builder_driver", "lightweight", 1, "single-node", "old", []),
        ("builder_endpoint", "lightweight", 1, "single-node", "old", []),
        ("builder_inactive", "lightweight", 1, "single-node", "old", []),
        ("builder_multinode", "lightweight", 1, "single-node", "old", []),
        ("build_error", "lightweight", 1, "buildx build failed", "old", build),
        ("tag_missing", "missing", 1, "Remote tag", "old", []),
        ("tag_wrong", "wrong", 1, "Remote tag", "old", []),
        ("tag_conflict", "conflict", 1, "Conflicting", "old", []),
        ("tag_remote_conflict", "remote_conflict", 1, "Conflicting", "old", []),
        ("tag_moves", "lightweight", 1, "Remote tag", "old", build),
        ("archive_omit", "lightweight", 1, "archive", "old", []),
        ("archive_subst", "lightweight", 1, "archive", "old", []),
        ("built_wrong_label", "lightweight", 1, "labels disagree", "old", build),
        ("record_initial_error", "lightweight", 1, "Deploy failed", "old", build),
        ("record_update_error", "lightweight", 1, "before service replacement", "old", staged),
        ("readiness_timeout", "lightweight", 1, "Prior " + OLD_VERSION, "old", recover),
        ("wrong_image", "lightweight", 1, "Prior " + OLD_VERSION, "old", recover),
        ("wrong_version", "lightweight", 1, "Prior " + OLD_VERSION, "old", recover),
        ("manual_recovery", "lightweight", 1, "Recovery requires an operator", "new", forward),
        ("recovery_unverified", "lightweight", 1, "recovery is unverified", "old", recover),
        ("cleanup_success", "lightweight", 0, "Cleanup warning", "new", forward),
        ("cleanup_failure", "lightweight", 1, "buildx build failed", "old", build),
    ]
    vercel_specs = [
        ("happy", "lightweight", True, True),
        ("replacement", "annotated", True, True),
        ("tag_missing", "missing", False, False),
        ("tag_wrong", "wrong", False, False),
        ("tag_lookalike", "similar", False, False),
        ("tag_conflict", "conflict", False, False),
        ("tag_remote_conflict", "remote_conflict", False, False),
        ("tag_moves", "lightweight", True, False),
        ("archive_omit", "lightweight", True, False),
        ("archive_subst", "lightweight", True, False),
        ("automatic_assignment", "missing", False, False),
        ("controls_unknown", "lightweight", False, False),
        ("promotion_unauthorized", "lightweight", True, False),
        ("missing_private_source", "lightweight", False, False),
        ("approved_build_exception", "lightweight", True, True),
    ]
    checks = [(functools.partial(check_docker, examples, semver, bun, args.socket_http, args.native_time), spec)
              for spec in docker_specs]
    checks += [(functools.partial(check_vercel, examples, vercel_shell, semver, bun), spec)
               for spec in vercel_specs]
    if args.match:
        checks = [(check, spec) for check, spec in checks if re.search(args.match, spec[0])]
    failures = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(check, spec): spec[0] for check, spec in checks}
        for future in as_completed(futures):
            try:
                print("PASS", future.result(), flush=True)
            except Exception as exc:
                failures.append(futures[future])
                print(f"FAIL {futures[future]}: {exc!r}", flush=True)
    print(f"{len(checks) - len(failures)}/{len(checks)} simulation checks passed", flush=True)
    return bool(failures)


if __name__ == "__main__":
    if sys.argv[1:2] == ["docker"]:
        sys.exit(docker(sys.argv[2:]))
    if sys.argv[1:2] == ["vercel"]:
        sys.exit(vercel(sys.argv[2:]))
    sys.exit(main())
