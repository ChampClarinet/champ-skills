"""Run the verbatim configuration example through a real Next build and server."""
import argparse
import contextlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import time


REPO = Path(__file__).resolve().parents[4]
CANDIDATE = "83a97ac1c607b04f0a3ecd8e1c313a1cc0ed5681"
REFERENCES = "skills/frameworks/next/app-router-discipline/references"
RELEASE = "skills/engineering/git-workflow/references/release.md"
PUBLIC_BUILD = "https://pass4b-build.example.invalid"
PUBLIC_RUNTIME = "https://pass4b-runtime.example.invalid"
PRIVATE = "PASS4B_RUNTIME_PRIVATE_" + "a" * 20
MALFORMED = "PASS4B_MALFORMED_PRIVATE_INVALID!"
VERSION = "1.4.2"


def put(root, name, contents):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents)


def reference(path, revision):
    return subprocess.check_output(["git", "-C", REPO, "show", f"{revision}:{path}"], text=True)


def put_examples(root, document):
    for contents in re.findall(r"^\x60{3}(?:ts|js|dotenv)\n(.+?)^\x60{3}$", document, re.M | re.S):
        first = contents.splitlines()[0]
        if first.startswith(("// ", "# ")):
            put(root, first[3:] if first.startswith("// ") else first[2:], contents)


class Fixture:
    def __init__(self, root, evidence, bun):
        self.root = root
        self.evidence = evidence
        self.bun = str(bun)
        self.env = {
            "PATH": f"{bun.parent}:/usr/bin:/bin:/usr/sbin:/sbin",
            "BUN_INSTALL_CACHE_DIR": str(evidence / "bun-cache"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_NAME": "Pass 4B Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Pass 4B Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            "NEXT_TELEMETRY_DISABLED": "1",
        }

    def run(self, label, *args, env=None, passed=True, expected=None):
        execution = subprocess.run(args, cwd=self.root, text=True, capture_output=True,
                                   env=self.env | (env or {}), timeout=180)
        output = execution.stdout + execution.stderr
        (self.evidence / f"{label}.log").write_text(output)
        assert (execution.returncode == 0) == passed, (label, execution.returncode, output[-2000:])
        if expected:
            assert expected in output, (label, output[-2000:])
        print(f"PASS {label} (exit={execution.returncode})", flush=True)
        return execution.stdout.strip()

    def next(self, label, command, **kwargs):
        return self.run(label, self.bun, "--bun", "next", command, **kwargs)

    @contextlib.contextmanager
    def server(self, label, runtime):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        log = (self.evidence / f"{label}.log").open("w")
        process = subprocess.Popen(
            [self.bun, "--bun", "next", "start", "--hostname", "127.0.0.1", "--port", str(port)],
            cwd=self.root, env=self.env | runtime, stdout=log, stderr=log,
        )
        try:
            for _ in range(80):
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                        break
                except OSError:
                    assert process.poll() is None, f"{label} server exited"
                    time.sleep(0.1)
            else:
                raise RuntimeError(f"{label} server timed out")
            yield port
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            log.close()


def get(port, route):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=12)
    try:
        connection.request("GET", route)
        response = connection.getresponse()
        return response.status, {name.lower(): value for name, value in response.getheaders()}, response.read().decode()
    finally:
        connection.close()


def evaluate(fixture, revision, next_version, react_version):
    root = fixture.root
    config = reference(f"{REFERENCES}/configuration.md", revision)
    put_examples(root, config)
    put_examples(root, reference(RELEASE, revision))
    # E15 needs the resolver, but the separate Git fixture owns the hooks.
    shutil.rmtree(root / ".husky", ignore_errors=True)
    put(root, ".gitignore", ".next/\nnext-env.d.ts\nnode_modules/\n.env\n.env.*\n!.env.example\n")
    put(root, "package.json", json.dumps({
        "name": "pass4b-config", "version": VERSION, "private": True,
        "packageManager": f"bun@{subprocess.check_output([fixture.bun, '--version'], text=True).strip()}",
        "dependencies": {
            "next": next_version, "react": react_version, "react-dom": react_version,
            "semver": "7.8.6", "server-only": "0.0.1",
        },
        "devDependencies": {"typescript": "6.0.3", "@types/react": "19.3.3", "@types/node": "24.19.4", "@types/bun": "1.4.5"},
        "scripts": {"check-types": "tsc --noEmit --incremental false"},
    }, indent=2) + "\n")
    bootstrap = reference(f"{REFERENCES}/bootstrap.md", revision)
    typescript = json.loads(re.search(r"^\x60{3}json\n(.+?)^\x60{3}$", bootstrap, re.M | re.S)[1])
    typescript["compilerOptions"]["types"] = ["node", "bun"]
    put(root, "tsconfig.json", json.dumps(typescript, indent=2) + "\n")
    put(root, "app/layout.tsx", 'import type { ReactNode } from "react";\nexport default function Layout({children}: {children: ReactNode}) {\n  return <html><body>{children}</body></html>;\n}\n')
    put(root, "app/page.tsx", '"use client";\nexport default function Page() { return <p>{process.env.NEXT_PUBLIC_SITE_ORIGIN}</p>; }\n')
    put(root, "schema.test.ts", """
import {expect,test} from "bun:test";
import {parseServerEnv} from "./src/config/env.server.schema";
const valid = "a".repeat(43);
test("required key and optional/default logging", () => {
  expect(() => parseServerEnv({})).toThrow("Invalid or missing APP_SIGNING_KEY");
  expect(() => parseServerEnv({APP_SIGNING_KEY:"invalid"})).toThrow("Invalid or missing APP_SIGNING_KEY");
  expect(() => parseServerEnv({APP_SIGNING_KEY:valid,APP_LOG_LEVEL:"debug"})).toThrow("Invalid APP_LOG_LEVEL");
  expect(parseServerEnv({APP_SIGNING_KEY:valid}).logLevel).toBe("info");
  expect(parseServerEnv({APP_SIGNING_KEY:valid,APP_LOG_LEVEL:"warn"}).logLevel).toBe("warn");
});
""")
    # Use a disposable ordinary repository and the exact resolver for the built version.
    fixture.run("init", "git", "init", "-q", "-b", "main")
    fixture.run("base-add", "git", "add", ".")
    fixture.run("base-commit", "git", "commit", "-qm", "Fixture base")
    fixture.run("start-release", "git", "switch", "-qc", "release/fixture")
    put(root, "README.md", "# Synthetic configuration fixture\n")
    fixture.run("release-commit", "git", "add", "README.md")
    fixture.run("release-record", "git", "commit", "-qm", "Document fixture")
    source = fixture.run("release-tip", "git", "rev-parse", "HEAD")
    fixture.run("select-main", "git", "switch", "-q", "main")
    fixture.run("merge", "git", "merge", "--no-ff", "-qm", "Merge fixture release", "release/fixture")
    fixture.run("seed-install", fixture.bun, "install", "--registry", "https://registry.npmjs.org")
    fixture.run("lock-prepare", "git", "add", "bun.lock")
    fixture.run("lock-record", "git", "commit", "-qm", "Fixture lock", "--amend")
    shutil.rmtree(root / "node_modules")
    fixture.run("frozen-production", fixture.bun, "install", "--production", "--frozen-lockfile")
    assert (root / "node_modules/next").exists() and not (root / "node_modules/typescript").exists()
    shutil.rmtree(root / "node_modules")
    fixture.run("frozen-full", fixture.bun, "install", "--frozen-lockfile")
    commit = fixture.run("built-merge", "git", "rev-parse", "HEAD")
    assert source != commit
    assert len(fixture.run("merge-parents", "git", "show", "-s", "--format=%P", commit).split()) == 2
    bare = str(fixture.evidence / "remote.git")
    fixture.run("bare", "git", "init", "--bare", "-q", bare)
    fixture.run("tag", "git", "tag", "-a", f"v{VERSION}", "-m", "Fixture release", commit)
    fixture.run("push-tag", "git", "push", bare, f"refs/tags/v{VERSION}")
    script = """
import {resolveVersion,requireRemoteReleaseTag} from "./scripts/release-version.mjs";
const [commit, remote, branch = "main"] = process.argv.slice(1);
const release = resolveVersion({branch, commit, release:true});
requireRemoteReleaseTag(remote, release);
console.log(release.version);
"""
    expected = fixture.run("resolve-and-verify-tag", fixture.bun, "-e", script, commit, bare)
    assert expected == VERSION
    fixture.run("schema", fixture.bun, "--no-env-file", "test", "schema.test.ts")
    fixture.next("missing-public", "build", passed=False, expected="Invalid or missing NEXT_PUBLIC_SITE_ORIGIN")
    malformed_public = "https://PASS4B_PUBLIC_PARSER_LEAK@example.invalid/path"
    fixture.next("malformed-public", "build", passed=False,
                 expected="Invalid or missing NEXT_PUBLIC_SITE_ORIGIN",
                 env={"NEXT_PUBLIC_SITE_ORIGIN":malformed_public})
    assert "PASS4B_PUBLIC_PARSER_LEAK" not in (fixture.evidence / "malformed-public.log").read_text()
    build_env = {"NEXT_PUBLIC_SITE_ORIGIN": PUBLIC_BUILD, "NEXT_PUBLIC_APP_VERSION": expected}
    fixture.next("production-typegen", "typegen", env=build_env)
    assert (root / ".next/types/routes.d.ts").exists()
    fixture.run("strict-types", fixture.bun, "run", "check-types")
    assert not fixture.run("clean-exact-revision", "git", "status", "--porcelain")
    fixture.next("build-without-runtime-secret", "build", env=build_env)
    (fixture.evidence / "build-identity.json").write_text(json.dumps(
        {"release_tip": source, "built": commit, "version": expected}, indent=2
    ) + "\n")
    for label, runtime, status in (
        ("valid-runtime-default", {"APP_SIGNING_KEY": PRIVATE}, 200),
        ("valid-runtime-optional", {"APP_SIGNING_KEY": PRIVATE, "APP_LOG_LEVEL": "warn"}, 200),
        ("missing-runtime", {}, 503),
        ("malformed-runtime", {"APP_SIGNING_KEY": MALFORMED}, 503),
        ("malformed-optional", {"APP_SIGNING_KEY": PRIVATE, "APP_LOG_LEVEL": "debug"}, 503),
    ):
        with fixture.server(label, runtime | {"NEXT_PUBLIC_SITE_ORIGIN": PUBLIC_RUNTIME}) as port:
            code, _, html = get(port, "/")
            assert code == 200 and PUBLIC_BUILD in html and PUBLIC_RUNTIME not in html, label
            code, headers, body = get(port, "/api/ready")
            assert code == status and headers["cache-control"] == "no-store", (label, code, body)
            assert json.loads(body) == ({"version": expected} if status == 200 else {"ready": False}), body
            assert all(marker not in (html + body) for marker in (PRIVATE, MALFORMED))
            print(f"PASS {label} (readiness HTTP {status}, compiled public input fixed)", flush=True)
    for path in list((root / ".next/static").rglob("*")) + list(fixture.evidence.glob("*.log")):
        if path.is_file():
            content = path.read_bytes()
            assert all(marker.encode() not in content for marker in (PRIVATE, MALFORMED)), path.name
    print("PASS private markers absent from emitted browser assets, HTTP responses and fixture logs", flush=True)
    project_ref = "refs/tags/pickup/1.4.3"
    fixture.run("project-tag", "git", "tag", "pickup/1.4.3", commit)
    fixture.run("push-project-tag", "git", "push", bare, project_ref)
    lane_version = fixture.run("resolve-project-tag", fixture.bun, "-e", script, commit, bare, "prod/pickup")
    assert lane_version == "1.4.3"
    lane_env = build_env | {"NEXT_PUBLIC_APP_VERSION": lane_version}
    fixture.next("project-lane-build", "build", env=lane_env)
    with fixture.server("project-lane-server", {"APP_SIGNING_KEY": PRIVATE}) as port:
        code, _, response = get(port, "/api/ready")
        assert code == 200 and json.loads(response) == {"version": lane_version}
    print("PASS project-lane final-merge build returns only its resolver-selected version", flush=True)
    put(root, "app/page.tsx", '"use client";\nimport {readServerEnv} from "@/config/env.server";\nexport default function Page() { return <p>{readServerEnv().logLevel}</p>; }\n')
    fixture.next("server-only-client-import", "build", passed=False, expected="server-only", env=build_env)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--bun", type=Path, default=Path(shutil.which("bun") or "bun"))
    parser.add_argument("--revision", default=CANDIDATE)
    parser.add_argument("--next", default="16.5.0")
    parser.add_argument("--react", default="19.3.1")
    args = parser.parse_args()
    args.evidence.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="pass4b-next-config-") as temp:
        evaluate(Fixture(Path(temp), args.evidence.resolve(), args.bun.resolve()), args.revision,
                 args.next, args.react)


if __name__ == "__main__":
    main()
