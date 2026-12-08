#!/usr/bin/env python3
"""E14 real local release sequence with the approved historical lint rule baseline."""
import hashlib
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
REFERENCES = REPO / "skills/frameworks/next/app-router-discipline/references"
RELEASE = REPO / "skills/engineering/git-workflow/references/release.md"
RUNTIME = {"next": "16.5.0", "react": "19.3.1", "react-dom": "19.3.1"}
DEV = {
    "eslint": "9.39.5", "eslint-config-next": "16.5.0", "eslint-config-prettier": "10.1.9",
    "typescript": "6.0.3", "@types/node": "24.19.4", "@types/bun": "1.4.5",
    "@types/react": "19.3.3", "@types/react-dom": "19.3.0", "prettier": "3.10.2",
    "@trivago/prettier-plugin-sort-imports": "6.0.3", "prettier-plugin-tailwindcss": "0.8.1",
    "husky": "9.1.7", "lint-staged": "17.6.3", "@commitlint/cli": "21.3.0", "semver": "7.8.6",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def blocks(text, language):
    return re.findall(r"^```" + language + r"\n(.*?)^```$", text, re.M | re.S)


def write(root, file, content):
    path = root / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def record(event, **evidence):
    print(json.dumps({"case": "E14", "event": event, **evidence}), flush=True)


def scaffold(project, bun):
    bootstrap = (REFERENCES / "bootstrap.md").read_text()
    release = RELEASE.read_text()
    ts, _, scripts = [json.loads(block) for block in blocks(bootstrap, "json")]
    eslint, prettier, check_types = blocks(bootstrap, "js")
    staged, = blocks(release, "json")
    write(project, "tsconfig.json", json.dumps(ts))
    write(project, ".lintstagedrc.json", staged)
    write(project, "eslint.config.mjs", eslint)
    write(project, ".prettierrc.cjs", prettier)
    write(project, "scripts/check-types.mjs", check_types)
    for block in blocks(release, "js") + blocks(release, "sh"):
        name = block.splitlines()[0].removeprefix("// ").removeprefix("# ")
        if name.startswith((".husky/", "scripts/")) and name != "scripts/release-snapshot.mjs":
            write(project, name, block)
        elif name.startswith("const shortcodeByType"):
            write(project, "commitlint.config.cjs", block)
    write(project, ".gitignore", "node_modules/\n.next/\nnext-env.d.ts\n.husky/_/\n")
    write(project, ".prettierignore", "node_modules/\n.next/\nnext-env.d.ts\n.husky/_/\nbun.lock\n")
    write(project, "bunfig.toml", '[install]\nauto = "disable"\n')
    write(project, "package.json", json.dumps({"name": "pass6-release", "private": True, "version": "1.0.0",
          "packageManager": f"bun@{bun}", "dependencies": RUNTIME, "devDependencies": DEV, **scripts}))
    write(project, "app/layout.tsx", 'import type { ReactNode } from "react";\n'
          'export default function Layout({ children }: { children: ReactNode }) { return <html lang="en"><body>{children}</body></html>; }\n')
    write(project, "app/page.tsx", 'export default function Home() { return <main>Dispatch</main>; }\n')
    write(project, "src/windows.ts", 'export function active(capacity: number): boolean { return capacity > 0; }\n')
    write(project, "src/windows.test.ts", 'import { expect, test } from "bun:test";\n'
          'import { active } from "./windows";\n'
          'test("a staffed window is active", () => expect(active(2)).toBe(true));\n'
          'test("an empty window is closed", () => expect(active(process.env.E14_FAIL_TEST ? 1 : 0)).toBe(false));\n')
    write(project, "CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n")


def smoke(root, env, release_sha):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with (root.parent / "server.log").open("w") as log:
        server = subprocess.Popen(["bun", "run", "start", "--hostname", "127.0.0.1", "--port", str(port)],
                                  cwd=root, env=env, stdout=log, stderr=log, start_new_session=True)
        try:
            for _ in range(100):
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    connection.request("GET", "/api/ready")
                    response = connection.getresponse()
                    assert response.status == 200
                    body = json.loads(response.read())
                    assert body == {"version": "1.1.0"}, body
                    record("local production route", commit=release_sha, exit=0, http=response.status, body=body)
                    return
                except OSError:
                    assert server.poll() is None
                    time.sleep(0.1)
                finally:
                    connection.close()
            raise RuntimeError("Production fixture did not start")
        finally:
            if server.poll() is None:
                os.killpg(server.pid, 15)
            server.wait(timeout=10)


def main():
    with tempfile.TemporaryDirectory(prefix="champ-pass6-release-") as scratch:
        worker = Path(scratch).resolve()
        project, remote = worker / "project", worker / "remote.git"
        project.mkdir()
        trace = worker / "git-trace.jsonl"
        env = {"PATH": os.environ["PATH"], "TMPDIR": str(worker), "BUN_INSTALL_CACHE_DIR": str(worker / "cache"),
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TRACE2_EVENT": str(trace),
               "GIT_AUTHOR_NAME": "Pass 6 fixture", "GIT_COMMITTER_NAME": "Pass 6 fixture",
               "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
               "NEXT_TELEMETRY_DISABLED": "1", "NEXT_PUBLIC_APP_VERSION": "1.1.0"}
        release_sha = None

        def run(event, *args, extra=None, expected=0, excerpt=None, silent=False):
            start = time.monotonic()
            result = subprocess.run(args, cwd=project, env=env | (extra or {}), capture_output=True, text=True, timeout=240)
            output = (result.stdout + result.stderr).replace(str(worker), "<fixture>")
            if not silent or result.returncode != expected:
                details = [line for line in output.splitlines() if re.search(excerpt, line)] if excerpt else []
                record(event, commit=release_sha, exit=result.returncode, seconds=round(time.monotonic() - start, 2),
                       evidence=details[-14:] if result.returncode == expected else output.splitlines()[-20:])
            assert result.returncode == expected, (event, result.returncode, output[-5000:])
            return result.stdout.strip()

        def git(*args):
            return run("git " + args[0], "git", *args, silent=True)

        def assert_no_tag():
            assert git("tag", "--list") == ""
            assert git("ls-remote", "--tags", "origin") == ""

        bun = run("Bun", "bun", "--version", silent=True)
        git("init", "-q", "-b", "develop")
        git("init", "-q", "--bare", str(remote))
        git("remote", "add", "origin", str(remote))
        scaffold(project, bun)
        record("fixture dependency selection", method="runtime with ESLint 9 rule baseline (EOL)", bun=bun,
               git=git("--version"), dependencies=RUNTIME | DEV,
               source_sha256={"bootstrap.md": digest(REFERENCES / "bootstrap.md"), "release.md": digest(RELEASE)})
        run("initial dependency resolution", "bun", "install", excerpt=r"installed|lockfile")
        assert git("config", "--get", "core.hooksPath") == ".husky/_"
        run("initial route type generation", "bun", "--bun", "next", "typegen")
        run("initial formatting", "bun", "run", "format")
        git("add", ".")
        run("initial commit through active hooks", "git", "commit", "-qm", ":sparkles: feat: create dispatch app",
            excerpt=r"eslint|prettier|lint-staged")
        base = git("rev-parse", "HEAD")
        git("branch", "main")
        run("prepare base checkout", "bun", "scripts/git-gates.mjs", "prepare-checkout")
        run("seed existing protected remote main through pre-push", "git", "push", "origin", "HEAD:refs/heads/main")
        git("checkout", "-qb", "release/1.1.0")
        manifest = json.loads((project / "package.json").read_text())
        manifest["version"] = "1.1.0"
        write(project, "package.json", json.dumps(manifest))
        write(project, "app/api/ready/route.ts", 'export const dynamic = "force-dynamic";\n'
              'export function GET() { return Response.json({ version: process.env.NEXT_PUBLIC_APP_VERSION }); }\n')
        write(project, "CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n## [1.1.0] - 2026-12-03\n\n### Added\n\n- Readiness route.\n")
        git("add", ".")
        run("commit release preparation through active hooks", "git", "commit", "-qm", ":bookmark: release: prepare 1.1.0")
        tip = git("rev-parse", "HEAD")
        git("checkout", "-q", "main")
        run("authorized non-fast-forward merge and index review", "git", "merge", "--no-ff", "--no-commit", "release/1.1.0",
            excerpt=r"stopped|Automatic")
        assert git("rev-parse", "MERGE_HEAD") == tip and "app/api/ready/route.ts" in git("diff", "--cached", "--name-only")
        run("complete release merge through active hooks", "git", "commit", "--no-edit", excerpt=r"eslint|prettier|lint-staged")
        release_sha = git("rev-parse", "HEAD")
        assert git("show", "-s", "--format=%P", release_sha).split() == [base, tip]
        assert git("status", "--porcelain=v1") == ""
        assert_no_tag()
        lock = digest(project / "bun.lock")
        record("clean final merge identity before verification", commit=release_sha, exit=0, parents=[base, tip], lock_sha256=lock)
        shutil.rmtree(project / "node_modules")
        run("clean full frozen install on the final merge", "bun", "install", "--frozen-lockfile", "--no-env-file",
            excerpt=r"installed|husky")
        assert (project / "node_modules/.bin/eslint").is_file() and digest(project / "bun.lock") == lock
        assert git("config", "--get", "core.hooksPath") == ".husky/_"
        shutil.rmtree(project / "node_modules")
        run("clean production-only frozen install", "bun", "install", "--production", "--frozen-lockfile", "--no-env-file",
            extra={"HUSKY": "0"}, excerpt=r"installed|husky")
        assert (project / "node_modules/next/package.json").is_file() and not (project / "node_modules/.bin/eslint").exists()
        shutil.rmtree(project / "node_modules")
        run("clean full frozen install and fresh production typegen", "bun", "--no-install", "--no-env-file",
            "scripts/git-gates.mjs", "prepare-checkout", excerpt=r"installed|route types|husky")
        assert git("config", "--get", "core.hooksPath") == ".husky/_"
        receipt = project / "node_modules/.champ-checkout.json"
        proof = json.loads(receipt.read_text())
        assert proof["commit"] == release_sha and proof["lockfile"] == lock == digest(project / "bun.lock")
        assert "/api/ready" in (project / ".next/types/routes.d.ts").read_text()
        actual = {name: json.loads((project / "node_modules" / name / "package.json").read_text())["version"] for name in RUNTIME | DEV}
        for name in ("@next/eslint-plugin-next", "eslint-plugin-react", "eslint-plugin-react-hooks", "eslint-plugin-import", "eslint-plugin-jsx-a11y", "typescript-eslint"):
            actual[name] = json.loads((project / "node_modules" / name / "package.json").read_text())["version"]
        record("exact production typegen receipt", commit=release_sha, exit=0, type_entry_sha256=proof["generatedEntry"],
               types=proof["generatedTypes"], effective_dependencies=actual)

        def verify_and_tag(inject_failure):
            extra = {"E14_FAIL_TEST": "1"} if inject_failure else {}
            for gate in ("format:check", "lint", "check-types", "test"):
                failed = inject_failure and gate == "test"
                run(("negative " if inject_failure else "full ") + gate, "bun", "run", gate,
                    extra=extra, expected=1 if failed else 0, excerpt=r"\$ |fail|pass|error:|matched")
                if failed:
                    return False
            run("production build", "bun", "run", "build", excerpt=r"Next.js|Compiled|/api/ready|static|dynamic")
            smoke(project, env, release_sha)
            assert git("rev-parse", "HEAD") == release_sha and git("status", "--porcelain=v1") == ""
            assert_no_tag()
            run("refresh exact pre-push receipt after build", "bun", "scripts/git-gates.mjs", "prepare-checkout",
                excerpt=r"route types|husky")
            assert json.loads(receipt.read_text())["commit"] == release_sha
            assert git("rev-parse", "HEAD") == release_sha and git("status", "--porcelain=v1") == ""
            run("create annotated tag after successful gates and build", "git", "tag", "-a", "v1.1.0", release_sha, "-m", "Fixture release")
            return True

        assert not verify_and_tag(True)
        assert_no_tag()
        record("failed gate blocks local and remote tag creation", commit=release_sha, exit=0, local_tags=[], remote_tags=[])
        assert verify_and_tag(False)
        run("push final main and tag through active pre-push", "git", "push", "--atomic", "origin", "main", "refs/tags/v1.1.0",
            excerpt=r"\$ |pass|main ->|v1.1.0 ->")
        observed = git("ls-remote", "origin", "refs/heads/main", "refs/tags/v1.1.0", "refs/tags/v1.1.0^{}")
        refs = {ref: oid for oid, ref in (line.split("\t") for line in observed.splitlines())}
        assert refs["refs/heads/main"] == refs["refs/tags/v1.1.0^{}"] == release_sha
        resolved = run("canonical remote tag and version resolver", "bun", "--no-install", "-e", '''
          import { resolveVersion, requireRemoteReleaseTag } from "./scripts/release-version.mjs";
          const release = resolveVersion({ branch: "main", commit: process.argv[1], release: true });
          requireRemoteReleaseTag("origin", release);
          console.log(JSON.stringify(release));''', release_sha)
        assert json.loads(resolved) == {"context": "main", "commit": release_sha, "version": "1.1.0", "tag": "v1.1.0"}
        hooks = [(event["hook_name"], event["argv"][-1].rsplit("/", 1)[-1]) for line in trace.read_text().splitlines()
                 if (event := json.loads(line)).get("hook_name") and event.get("event") == "child_start"]
        assert {name for name, _ in hooks} >= {"pre-commit", "commit-msg", "pre-push"}, hooks
        record("verified exact remote identities and hook execution", commit=release_sha, exit=0, refs=refs,
               release=json.loads(resolved), hook_sequence=[name for name, _ in hooks], lock_sha256=digest(project / "bun.lock"))


if __name__ == "__main__":
    main()
