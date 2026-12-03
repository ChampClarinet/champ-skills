#!/usr/bin/env python3
"""Run the copied Git gates with actual local package binaries (E13).

Run --mode setup with an empty --directory, run bun install --no-env-file
inside that directory, then run --mode test with the same --directory.
For the independent Tailwind formatter probe, add --tailwind to both modes.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


REPO = Path(__file__).resolve().parents[4]
CANDIDATE = "83a97ac1c607b04f0a3ecd8e1c313a1cc0ed5681"
RELEASE = "skills/engineering/git-workflow/references/release.md"
BOOTSTRAP = "skills/frameworks/next/app-router-discipline/references/bootstrap.md"
PINS = {
    "@commitlint/cli": "21.3.0",
    "@trivago/prettier-plugin-sort-imports": "6.0.3",
    "@types/bun": "1.4.5",
    "@types/node": "26.6.11",
    "eslint": "10.16.0",
    "eslint-config-next": "16.5.0",
    "eslint-config-prettier": "10.1.9",
    "husky": "9.1.7",
    "lint-staged": "17.6.3",
    "prettier": "3.10.2",
    "prettier-plugin-tailwindcss": "0.8.1",
    "semver": "7.8.6",
    "typescript": "6.0.3",
}


def run(cwd, *command, code=0, output=None):
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    result = subprocess.run(
        command, cwd=cwd, env=env, text=True, capture_output=True, check=False, timeout=180
    )
    combined = result.stdout + result.stderr
    if (result.returncode == 0) != (code == 0) or (output is not None and output not in combined):
        raise AssertionError(f"{command}, exit {result.returncode}, expected {code} / {output!r}\n{combined}")
    return result.stdout, combined


def write(root, path, content):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)


def reference(name, revision):
    if revision == "working-tree":
        return (REPO / name).read_text()
    return run(REPO, "git", "show", f"{revision}:{name}")[0]


def blocks(markdown):
    return {block.splitlines()[0]: block for block in re.findall(
        r"^```[^\n]*\n(.*?)^```\s*$", markdown, re.MULTILINE | re.DOTALL
    )}


def setup(root, revision, tailwind):
    release = reference(RELEASE, revision)
    bootstrap = reference(BOOTSTRAP, revision)
    release_blocks = blocks(release)
    bootstrap_blocks = blocks(bootstrap)
    for path in (".husky/install.mjs", "scripts/git-gates.mjs", "scripts/release-version.mjs"):
        write(root, path, release_blocks[f"// {path}"])
    for path in (".husky/pre-commit", ".husky/commit-msg", ".husky/pre-push"):
        write(root, path, release_blocks[f"# {path}"])
    write(root, ".lintstagedrc.json", re.search(
        r"(```json\n)(.*?)(```)", release, re.DOTALL
    )[2])
    commitlint_source = next(block for block in release_blocks.values() if block.startswith("const shortcodeByType"))
    write(root, "commitlint.config.cjs", commitlint_source)
    write(root, ".prettierrc.cjs", bootstrap_blocks["// @ts-check"])
    write(root, "eslint.config.mjs", bootstrap_blocks['import { defineConfig, globalIgnores } from "eslint/config";'])
    tsconfig = re.search(r"```json\n(\{\n  \"compilerOptions\".*?\n\})\n```", bootstrap, re.DOTALL)[1]
    write(root, "tsconfig.json", tsconfig)
    write(root, "bunfig.toml", '[install]\nauto = "disable"\n')
    write(root, ".gitignore", "node_modules/\n.next/\n")
    write(root, ".prettierignore", ".next/\nnode_modules/\nbun.lock\n")
    if tailwind:
        config = root / ".prettierrc.cjs"
        config.write_text(config.read_text().replace(
            "  singleQuote:", '  tailwindStylesheet: "./app/globals.css",\n  singleQuote:'
        ))
        write(root, "app/globals.css", '@import "tailwindcss";\n@utility probe-utility { color: red; }\n')
    pins = {**PINS, **({"tailwindcss": "4.3.5"} if tailwind else {})}
    bun = run(root, "bun", "--version")[0].strip()
    manifest = {
        "name": "champ-pass4b-staged-gates",
        "private": True,
        "version": "1.0.0",
        "packageManager": f"bun@{bun}",
        "dependencies": {"next": "16.5.0", "react": "19.3.1", "react-dom": "19.3.1"},
        "devDependencies": pins,
        "scripts": {
            "preinstall": "bun .husky/install.mjs invalidate-checkout",
            "prepare": "bun .husky/install.mjs",
            "lint": "bun --bun eslint .",
        },
    }
    write(root, "package.json", json.dumps(manifest, indent=2) + "\n")
    run(root, "git", "init", "-b", "develop")
    run(root, "git", "config", "user.name", "Fixture Author")
    run(root, "git", "config", "user.email", "fixture@example.invalid")
    print(f"Bun {bun}; pinned packages {json.dumps(pins, sort_keys=True)}", flush=True)


def digest(root, path):
    return hashlib.sha256((root / path).read_bytes()).hexdigest()[:12]


def index(root, path):
    return run(root, "git", "show", f":{path}")[0]


def put_and_stage(root, path, content):
    write(root, path, content)
    run(root, "git", "add", "--", path)


def checkout_fixture(root):
    run(root, "git", "config", "core.hooksPath", output=".husky/_")
    fixture = "src/example.ts"
    put_and_stage(root, fixture, "export const number = 1;\n")
    write(root, fixture, "export const number = 2;\n")
    initial_index = index(root, fixture)
    initial_index_raw = digest(root, ".git/index")
    initial_working = digest(root, fixture)
    diagnostic = "Partially staged files on the first commit"
    run(root, "bun", "--no-install", "--no-env-file", "scripts/git-gates.mjs", "pre-commit", code=1, output=diagnostic)
    assert digest(root, ".git/index") == initial_index_raw
    run(root, "git", "commit", "-m", ":sparkles: feat: initialize fixture", code=1, output=diagnostic)
    assert index(root, fixture) == initial_index
    assert digest(root, fixture) == initial_working
    print("PASS first-commit partial staging rejected; hook keeps raw index intact and Git preserves staged and working bytes")
    pad = "// preserve context\n" * 15
    base = f"export const title = \"base\";\n{pad}export const count = 1;\n"
    write(root, fixture, base)
    write(root, "src/unrelated.ts", "export const unrelated = 1;\n")
    run(root, "git", "add", "--all")
    run(root, "git", "commit", "-m", ":sparkles: feat: initialize fixture")
    print("PASS fully staged first commit with actual CommonJS config loading")

    staged = base.replace(' = "base";', "={hello:'staged'}")
    working = staged.replace("count = 1;", "count=99")
    put_and_stage(root, fixture, staged)
    write(root, fixture, working)
    write(root, "src/unrelated.ts", "export const unrelated=2\n")
    unrelated = digest(root, "src/unrelated.ts")
    run(root, "bun", "--no-install", "--no-env-file", "scripts/git-gates.mjs", "pre-commit")
    assert 'title = { hello: "staged" };' in index(root, fixture)
    assert "count = 1;" in index(root, fixture)
    assert "count=99" in (root / fixture).read_text()
    assert digest(root, "src/unrelated.ts") == unrelated
    print(f"PASS staged formatting and unstaged preservation (unrelated digest {unrelated})")
    run(root, "git", "restore", "--staged", "--worktree", "--", fixture, "src/unrelated.ts")


def message_checks(root, scratch):
    cases = [
        ("mapped", ":sparkles: feat(core): add fixture behavior", None),
        ("incorrect mapping", ":bug: feat: add fixture behavior", "literal Gitmoji shortcode"),
        ("Unicode mapping", "✨ feat: add fixture behavior", "Use :shortcode:"),
        ("spaced breaking change", ":sparkles: feat!: change API\n\nBREAKING CHANGE: Rename the argument", None),
        ("hyphenated breaking change", ":bug: fix!: change API\n\nBREAKING-CHANGE: Rename the argument", None),
        ("no bang with footer", ":sparkles: feat: change API\n\nBREAKING CHANGE: Rename the argument", None),
        ("missing footer", ":sparkles: feat!: change API", "Describe the impact"),
        ("empty footer", ":sparkles: feat!: change API\n\nBREAKING CHANGE:", "Describe the impact"),
        ("punctuation-only footer", ":sparkles: feat!: change API\n\nBREAKING-CHANGE: !!!", "Describe the impact"),
        ("missing description in second footer", ":sparkles: feat!: change API\n\nBREAKING CHANGE: Rename the argument\nBREAKING-CHANGE:", "Describe the impact"),
        ("description cannot borrow a trailer", ":sparkles: feat!: change API\n\nBREAKING CHANGE:\nSigned-off-by: Fixture Author <fixture@example.invalid>", "Describe the impact"),
        ("unsupported breaking footer", ":memo: docs: change API\n\nBREAKING CHANGE: Rename the argument", "only with feat or fix"),
        ("forged merge text", "Merge branch 'release/fixture'", "Use :shortcode:"),
    ]
    for name, message, diagnostic in cases:
        path = scratch / "message"
        path.write_text(message + "\n")
        run(
            root, "bun", "--no-install", "--no-env-file", "scripts/git-gates.mjs", "commit-msg", str(path),
            code=1 if diagnostic else 0, output=diagnostic,
        )
        print(f"PASS commit message: {name}")


def staged_diagnostics(root):
    for path, source, diagnostic in (
        ("src/invalid.ts", "export const =\n", "SyntaxError"),
        ("src/unsafe.ts", "export function echo(value: any) { return value; }\n", "no-explicit-any"),
    ):
        put_and_stage(root, path, source)
        sha_before = index(root, path)
        digest_before = digest(root, path)
        run(root, "git", "commit", "-m", ":bug: fix: exercise failure", code=1, output=diagnostic)
        assert index(root, path) == sha_before and digest(root, path) == digest_before
        run(root, "git", "rm", "-f", "--", path)
        print(f"PASS blocking {diagnostic} leaves staged and working bytes intact")

    warning = """import { useEffect } from "react";

export function Label({ label }: Readonly<{ label: string }>) {
  useEffect(() => {
    String(label);
  }, []);
  return null;
}
"""
    put_and_stage(root, "src/label.tsx", warning)
    run(root, "git", "commit", "-m", ":sparkles: feat: add warning fixture", output="react-hooks/exhaustive-deps")
    run(root, "bun", "run", "lint", output="react-hooks/exhaustive-deps")
    print("PASS React Hooks warning accepted by staged and repository lint, with visible diagnostic")

    floating = """async function value() {
  return "result";
}

export function fail() {
  value();
}
"""
    write(root, "src/floating.ts", floating)
    run(root, "bun", "--bun", "eslint", "src/floating.ts", code=1, output="no-floating-promises")
    config = root / "eslint.config.mjs"
    original_config = config.read_text()
    write(root, "tsconfig.test.json", '{"extends":"./tsconfig.json","include":["src/*.test.ts"]}\n')
    write(root, "src/floating.test.ts", floating)
    write(root, "eslint.config.mjs", original_config.replace(
        '**/*.{ts,tsx,mts,cts}', '**/*.test.ts', 1
    ).replace("projectService: true", 'project: "./tsconfig.test.json"', 1))
    run(root, "bun", "--bun", "eslint", "src/floating.test.ts", code=1, output="no-floating-promises")
    run(root, "bun", "--bun", "eslint", "commitlint.config.cjs", ".prettierrc.cjs")
    config.write_text(original_config)
    for path in ("src/floating.ts", "src/floating.test.ts", "tsconfig.test.json"):
        (root / path).unlink()
    print("PASS typed promise rule in root and split projects; both CommonJS config paths lint")


def protected_commit_checks(root):
    run(root, "git", "switch", "-c", "main")
    put_and_stage(root, "src/release.ts", "export const release = true;\n")
    run(root, "git", "commit", "-m", ":sparkles: feat: rejected protected commit", code=1, output="Direct commits")
    run(root, "git", "switch", "-c", "release/fixture")
    run(root, "git", "commit", "-m", ":sparkles: feat: prepare release")
    run(root, "git", "switch", "main")
    run(root, "git", "merge", "--no-ff", "--no-commit", "release/fixture")
    run(root, "git", "commit", "-m", "Merge branch 'release/wrong'", code=1, output="Use :shortcode:")
    run(root, "git", "-c", "core.editor=true", "commit", "--no-edit")
    parents = run(root, "git", "rev-list", "--parents", "-1", "HEAD")[0].split()
    assert len(parents) == 3
    run(root, "git", "switch", "-c", "prod/fixture")
    run(root, "git", "config", "--add", "champ.productionLane", "fixture")
    put_and_stage(root, "src/lane.ts", "export const releaseLane = true;\n")
    run(root, "git", "commit", "-m", ":sparkles: feat: rejected lane commit", code=1, output="Direct commits")
    print("PASS main and opted-in lane direct commits rejected; genuine merge committed with two parents")


def format_check(root, tailwind):
    path = "src/styles.jsx"
    write(root, path, "export function Box(){return <div className='text-red-500 probe-utility flex items-center'/>}\n")
    run(root, "bun", "--bun", "prettier", "--write", path)
    rendered = (root / path).read_text()
    if tailwind:
        assert 'className="flex items-center probe-utility text-red-500"' in rendered
        assert "tailwindcss" in json.loads((root / "package.json").read_text())["devDependencies"]
    else:
        assert 'className="probe-utility flex items-center text-red-500"' in rendered
        assert not (root / "node_modules/tailwindcss").exists()
    print(f"PASS common Prettier format with {'Tailwind v4 stylesheet' if tailwind else 'no Tailwind installed'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default=CANDIDATE)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("setup", "test"))
    parser.add_argument("--tailwind", action="store_true")
    args = parser.parse_args()
    root = args.directory.resolve()
    if args.mode == "setup":
        root.mkdir(exist_ok=True)
        if any(root.iterdir()):
            parser.error("setup requires an empty disposable directory")
        setup(root, args.revision, args.tailwind)
        return
    if not (root / ".git").is_dir() or json.loads((root / "package.json").read_text())["name"] != "champ-pass4b-staged-gates":
        parser.error("test requires a directory previously created with setup mode")
    if args.tailwind:
        format_check(root, tailwind=True)
        return
    with tempfile.TemporaryDirectory(prefix="champ-pass4b-message-") as work:
        checkout_fixture(root)
        staged_diagnostics(root)
        message_checks(root, Path(work))
        protected_commit_checks(root)
        format_check(root, tailwind=False)


if __name__ == "__main__":
    main()
