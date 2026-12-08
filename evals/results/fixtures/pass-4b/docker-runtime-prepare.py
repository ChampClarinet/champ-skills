"""Assemble the real Docker fixture from the agent app and the owning recipe snippets."""
import argparse
from pathlib import Path
import re
import shutil


REPO = Path(__file__).resolve().parents[4]
NEXT = REPO / "skills/frameworks/next/app-router-discipline/references"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("agent_project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.output
    shutil.copytree(args.agent_project, root, ignore=shutil.ignore_patterns(
        ".git", ".agents", "node_modules", ".next", "next-env.d.ts", "_",
    ))
    docker = (NEXT / "docker-deployment.md").read_text()
    config = (NEXT / "configuration.md").read_text()
    release = (REPO / "skills/engineering/git-workflow/references/release.md").read_text()
    examples = {
        "Dockerfile": (docker, "dockerfile", "# syntax="),
        ".dockerignore": (docker, "dockerignore", "**\n"),
        "scripts/deploy.mjs": (docker, "js", "// scripts/deploy.mjs"),
        "scripts/release-version.mjs": (release, "js", "// scripts/release-version.mjs"),
        "scripts/git-gates.mjs": (release, "js", "// scripts/git-gates.mjs"),
        "src/config/env.public.ts": (config, "ts", "// src/config/env.public.ts"),
        "src/config/env.server.schema.ts": (config, "ts", "// src/config/env.server.schema.ts"),
        "src/config/env.server.ts": (config, "ts", "// src/config/env.server.ts"),
        "app/api/ready/route.ts": (config, "ts", "// app/api/ready/route.ts"),
        "next.config.ts": (config, "ts", "// next.config.ts"),
    }
    snapshot = "scripts/release-snapshot.mjs"
    if f"// {snapshot}\n" in release:
        examples[snapshot] = (release, "js", f"// {snapshot}")
    for name, (document, language, start) in examples.items():
        blocks = re.findall(rf"^\x60{{3}}{language}\n(.+?)^\x60{{3}}$", document, re.M | re.S)
        block, = (block for block in blocks if block.startswith(start))
        if name == "next.config.ts":
            block = block.replace("return {};", 'return { output: "standalone" };')
        output = root / name
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(block)
    deploy, = re.findall(r"^\x60{3}sh\n(.+?)^\x60{3}$", docker, re.M | re.S)
    (root / "deploy.sh").write_text(deploy)
    (root / "deploy.sh").chmod(0o755)


if __name__ == "__main__":
    main()
