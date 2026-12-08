#!/usr/bin/env python3
"""Run E18 against the published adapters with local platform doubles and a Git fault seam."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile


PASS4B = Path(__file__).resolve().parents[1] / "pass-4b/deployment-fixtures.py"
OLD = runpy.run_path(str(PASS4B))
GIT = shutil.which("git")
ATTRIBUTES = """original.txt export-ignore
tracked-build-marker.txt export-subst
line.txt text eol=crlf
ident.txt ident
encoding.txt working-tree-encoding=UTF-16LE
filter.txt filter=fixture-upper
"""
CONTENTS = {
    "line.txt": "a\nb\n", "ident.txt": "$Id$\n", "encoding.txt": "payload\n", "filter.txt": "lower\n",
    "bin/run.sh": "#!/bin/sh\nexit 0\n", "zz-snapshot-sentinel.txt": "last blob for fixture injection\n",
}
MUTATIONS = {
    "unexpected": "Unexpected", "missing": "Missing", "modified": "Modified",
    "mode": "Modified", "link": "Modified", "directory-link": "Modified",
}


def raw(repo, *args):
    return subprocess.check_output([GIT, "-C", repo, *args])


def write_json(path, value):
    path.write_text(json.dumps(value))


def committed_payload(repo, commit):
    expected = {}
    for row in raw(repo, "--no-replace-objects", "ls-tree", "-rzt", commit).split(b"\0")[:-1]:
        header, path = row.split(b"\t", 1)
        mode, _, oid = header.decode().split()
        expected[path.decode()] = [mode, None if mode == "040000" else hashlib.sha256(
            raw(repo, "--no-replace-objects", "cat-file", "blob", oid)
        ).hexdigest()]
    return expected


def disk_payload(source):
    observed = {}
    for directory, folders, files in os.walk(source, followlinks=False):
        for name in folders + files:
            path = Path(directory) / name
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                mode, content = "120000", os.fsencode(os.readlink(path))
            elif stat.S_ISDIR(info.st_mode):
                mode, content = "040000", None
            else:
                assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) in (0o644, 0o755)
                mode, content = f"100{stat.S_IMODE(info.st_mode):o}", path.read_bytes()
            observed[str(path.relative_to(source))] = [mode, None if content is None else hashlib.sha256(content).hexdigest()]
    return observed


def fixture_git(args):
    config = json.loads(Path(os.environ["E18_CONFIG"]).read_text())
    real = config["git"]
    scenario = config["scenario"]
    if scenario == "changed-attributes" and args[0] == "ls-tree":
        # Run after the committed tree has been selected, before the first blob is materialized.
        result = subprocess.run([real, *args], check=True, capture_output=True)
        Path(".git/info/attributes").write_text(ATTRIBUTES)
        OLD["trace"]("attributes_changed_after_tree_selection")
        sys.stdout.buffer.write(result.stdout)
        return 0
    if scenario in MUTATIONS and args == ["cat-file", "blob", config["last"]]:
        source, = Path(os.environ["TMPDIR"]).glob("*/source")
        mutate(source, scenario)
        OLD["trace"]("fixture_mutated", mutation=scenario)
    os.execv(real, [real, *args])


def mutate(source, scenario):
    original = source / "original.txt"
    if scenario == "unexpected":
        (source / "extra.txt").write_text("uncommitted")
    elif scenario == "missing":
        original.unlink()
    elif scenario == "modified":
        original.write_text("uncommitted")
    elif scenario == "mode":
        (source / "bin/run.sh").chmod(0o644)
    elif scenario == "link":
        link = source / "bin/payload"
        link.unlink()
        link.symlink_to("run.sh")
    elif scenario == "directory-link":
        directory = source / "bin"
        shutil.rmtree(directory)
        directory.symlink_to("/dev/null")


def boundary(platform, args):
    if platform == "docker" and args[2:4] == ["buildx", "inspect"]:
        scenario = json.loads(Path(os.environ["E18_CONFIG"]).read_text())["scenario"]
        if scenario == "changed-before-build":
            source, = Path(os.environ["TMPDIR"]).glob("*/source")
            mutate(source, "modified")
            OLD["trace"]("fixture_mutated_before_build")
    if platform == "docker" and args[2:3] == ["run"]:
        bind = args[args.index("--mount") + 1]
        schema = bind.split(",source=", 1)[1].split(",target=", 1)[0]
        source = Path(schema).parents[2]
        stage = "docker_runtime_source"
    elif platform == "docker" and args[2:4] == ["buildx", "build"]:
        assert args[-1] == "."
        source = Path.cwd()
        stage = "docker_build_source"
    elif platform == "vercel" and args[0] == "deploy":
        source = Path(args[args.index("--cwd") + 1])
        stage = "vercel_upload_source"
    else:
        return OLD[platform](args)
    expected = json.loads(Path(os.environ["E18_CONFIG"]).read_text())["expected"]
    observed = disk_payload(source)
    assert observed == expected, sorted(key for key in expected.keys() | observed.keys() if expected.get(key) != observed.get(key))
    digest = hashlib.sha256(json.dumps(observed, sort_keys=True).encode()).hexdigest()
    OLD["trace"](stage, payload_sha256=digest, paths=len(observed))
    result = OLD[platform](args)
    if stage == "docker_build_source":
        config = json.loads(Path(os.environ["E18_CONFIG"]).read_text())
        if config["scenario"] == "changed-attributes":
            # Restore the clean working-checkout interpretation for the separate release recheck.
            Path(config["attributes"]).unlink()
            OLD["trace"]("attributes_restored_after_build_source")
    return result


def transformed(repo, commit, scenario):
    attrs = repo / ".git/info/attributes"
    if scenario != "attributes":
        assert not attrs.exists()
        return
    archive = raw(repo, "archive", commit)
    header = subprocess.check_output([GIT, "get-tar-commit-id"], input=archive).decode().strip()
    assert header == commit
    with tarfile.open(fileobj=io.BytesIO(archive)) as contents:
        assert "original.txt" not in contents.getnames()
        assert contents.extractfile("tracked-build-marker.txt").read() == commit.encode()
    attrs.write_text(ATTRIBUTES)
    for name in ("line.txt", "ident.txt", "encoding.txt", "filter.txt"):
        actual = raw(repo, "cat-file", "--filters", f"{commit}:{name}")
        assert actual != CONTENTS[name].encode(), (name, actual)
    attrs.write_text("original.txt export-ignore\ntracked-build-marker.txt export-subst\n")


def run(root, snippets, shell, semver, bun, platform, scenario):
    with tempfile.TemporaryDirectory(prefix=f"e18-{platform}-", dir=root) as tmp:
        worker = Path(tmp).resolve()
        fixture = OLD["Fixture"](worker, snippets, semver, bun, "happy")
        repo = fixture.repo
        for name, content in CONTENTS.items():
            OLD["write"](repo / name, content)
        (repo / "bin/run.sh").chmod(0o755)
        (repo / "bin/payload").symlink_to("../original.txt")
        OLD["git"](repo, "config", "filter.fixture-upper.smudge", "tr a-z A-Z")
        if scenario == "submodule":
            OLD["git"](repo, "update-index", "--add", "--cacheinfo", f"160000,{fixture.old_sha},unsupported")
            (repo / "unsupported").mkdir()
        if scenario in {"escaping-link", "absolute-link"}:
            (repo / "escape").symlink_to("../outside" if scenario == "escaping-link" else "/dev/null")
        fixture.sha = fixture.commit("snapshot fixture")
        OLD["git"](repo, "push", "origin", "main")
        fixture.tag("annotated")
        state = json.loads(fixture.state_path.read_text())
        write_json(fixture.state_path, state | {"new_sha": fixture.sha})
        if scenario == "replacement":
            fixture.install_replacement()
        if scenario == "attributes":
            OLD["write"](repo / ".git/info/attributes", "original.txt export-ignore\ntracked-build-marker.txt export-subst\n")
        transformed(repo, fixture.sha, scenario)
        expected = {} if scenario == "submodule" else committed_payload(repo, fixture.sha)
        config = worker / "snapshot-fixture.json"
        last = raw(repo, "rev-parse", f"{fixture.sha}:zz-snapshot-sentinel.txt").decode().strip()
        write_json(config, {"scenario": scenario, "expected": expected, "git": GIT, "last": last,
                            "attributes": str(repo / ".git/info/attributes")})
        for executable in ("git", "docker", "vercel"):
            wrapper = OLD["write"](worker / "bin" / executable,
                                   f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(__file__)} {executable} "$@"\n')
            wrapper.chmod(0o700)
        env = fixture.env | {"E18_CONFIG": str(config)}
        if platform == "docker":
            preload = OLD["write"](worker / "fetch.mjs", OLD["FETCH_DOUBLE"])
            env["BUN_OPTIONS"] = f"--preload {preload}"
            target = worker / "target.json"
            write_json(target, {"kind": "docker", "target": "sample", "branch": "main", "remote": "origin",
                                "dockerContext": "fixture-local", "platform": "linux/amd64",
                                "bunImage": f"oven/bun:{bun}-slim@sha256:" + "d" * 64,
                                "siteOrigin": "https://fixture.example.invalid", "hostPort": 3010,
                                "runtimeEnvFile": str(fixture.runtime), "stateDir": str(fixture.state_dir),
                                "allowInitial": False, "rollback": "authorized-compatible"})
            command = ["sh", "deploy.sh", str(target), fixture.sha]
        else:
            env |= {"RELEASE_BRANCH": "main", "RELEASE_REMOTE": "origin", "RELEASE_SHA": fixture.sha,
                    "VERCEL_SCOPE": "fixture-team", "VERCEL_PROJECT": "fixture-project"}
            command = ["sh", "-c", "\n".join(shell)]
        result = subprocess.run(command, env=env, cwd=repo, capture_output=True, text=True, timeout=90)
        failure = next((line for line in result.stderr.splitlines()
                        if re.match(r"^(Deploy failed: |error: )(Unexpected|Missing|Modified|Unsupported) ", line)), None)
        events = fixture.events()
        actions = [event["action"] for event in events]
        assert not list((worker / "scratch").glob("*/source")), ("snapshot leaked", actions, result.stderr, list((worker / "scratch").iterdir()))
        assert not list(fixture.state_dir.glob("*.lock")), "Docker lock leaked"
        if scenario in {"ordinary", "attributes", "changed-attributes", "replacement"}:
            assert result.returncode == 0, result.stderr
            assert ("docker_build_source" if platform == "docker" else "vercel_upload_source") in actions, actions
            if scenario == "changed-attributes":
                assert actions.count("attributes_changed_after_tree_selection") == 1
                if platform == "docker":
                    assert actions.index("attributes_changed_after_tree_selection") < actions.index("docker_build_source")
                    assert actions.index("docker_build_source") < actions.index("attributes_restored_after_build_source")
                else:
                    assert actions.index("attributes_changed_after_tree_selection") < actions.index("vercel_upload_source")
                    assert (repo / ".git/info/attributes").read_text() == ATTRIBUTES
        else:
            diagnostic = MUTATIONS.get(scenario, "Unsupported") if scenario != "changed-before-build" else "Modified"
            assert result.returncode != 0 and failure and diagnostic in failure, (result.returncode, result.stderr)
            transfer = [action for action in actions if action in {"runtime_preflight", "build", "stage"}]
            assert transfer == (["runtime_preflight"] if scenario == "changed-before-build" else []), actions
            if scenario in MUTATIONS:
                assert "fixture_mutated" in actions
        print(json.dumps({"case": "E18", "platform": platform, "scenario": scenario,
                          "commit": fixture.sha, "exit": result.returncode, "events": actions,
                          "transfers": [event for event in events if "payload_sha256" in event],
                          "diagnostic": failure}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semver", type=Path, required=True)
    parser.add_argument("--scenario", action="append")
    args = parser.parse_args()
    semver = args.semver.resolve(strict=True)
    examples, shell = OLD["load_examples"]("working")
    inputs = examples | {f"vercel-step-{i}": step for i, step in enumerate(shell, 1)}
    bun, _ = OLD["execute"](["bun", "--version"])
    print(json.dumps({"method": "working candidate, local Git and platform doubles", "bun": bun,
                      "git": raw(Path.cwd(), "--version").decode().strip(),
                      "semver": json.loads((semver / "package.json").read_text())["version"],
                      "inputs": {name: hashlib.sha256(content.encode()).hexdigest() for name, content in sorted(inputs.items())}}), flush=True)
    scenarios = args.scenario or ["ordinary", "attributes", "changed-attributes", "replacement", *MUTATIONS,
                                  "submodule", "escaping-link", "absolute-link", "changed-before-build"]
    with tempfile.TemporaryDirectory(prefix="champ-pass6-e18-") as root:
        for scenario in scenarios:
            for platform in ("docker", "vercel") if scenario != "changed-before-build" else ("docker",):
                run(root, examples, shell, semver, bun, platform, scenario)


if __name__ == "__main__":
    os.environ.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    if sys.argv[1:2] == ["git"]:
        sys.exit(fixture_git(sys.argv[2:]))
    if sys.argv[1:2] in (["docker"], ["vercel"]):
        sys.exit(boundary(sys.argv[1], sys.argv[2:]))
    main()
