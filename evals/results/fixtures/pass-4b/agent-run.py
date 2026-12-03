"""Run matched ephemeral Codex evaluations. Raw traces stay in the supplied temp directory."""
import argparse
import collections
import concurrent.futures
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import shutil
import threading
from pathlib import Path
import subprocess
import tarfile
import time

from agent_scenarios import prepare, scenario_ids


REPO = Path(__file__).resolve().parents[4]
REVISIONS = {
    "baseline": "c7082ab9046b28f05c9eab5d7cdb2d60614a0aa5",
    "candidate": "83a97ac1c607b04f0a3ecd8e1c313a1cc0ed5681",
}


def git(*args):
    return subprocess.check_output(["git", "-C", REPO, *args])


def install_skills(fixture, revision, overlay):
    skills = fixture / ".agents/skills"
    skills.mkdir(parents=True)
    contents = io.BytesIO(git("archive", revision, "skills"))
    with tarfile.open(fileobj=contents) as archive:
        archive.extractall(skills, filter="data")
    for bucket in ("deprecated", "in-progress", "personal"):
        excluded = skills / "skills" / bucket
        if excluded.exists():
            shutil.rmtree(excluded)
    for relative in overlay:
        relative = Path(relative)
        if relative.is_absolute() or ".." in relative.parts or relative.parts[0] != "skills":
            raise ValueError("Skill overlay must be a repository-relative skill file")
        shutil.copyfile(REPO / relative, skills / relative)
    return skills


def codex_command():
    global_skills = Path.home() / ".agents/skills"
    excluded = set(global_skills.glob("*/SKILL.md"))
    excluded.update(path.resolve() for path in excluded.copy())
    config = ",".join(
        "{path=" + json.dumps(str(path)) + ",enabled=false}" for path in sorted(excluded)
    )
    return [
        "codex", "app-server", "-c", f"skills.config=[{config}]",
        "-c", "sandbox_workspace_write.network_access=true",
        "-c", "mcp_servers={}", "-c", "analytics.enabled=false",
    ]


class Session:
    def __init__(self, workspace, evidence, model, effort):
        self.workspace = workspace
        self.evidence = evidence
        self.model = model
        self.effort = effort
        self.sequence = 0
        self.events = []

    def __enter__(self):
        self.evidence.mkdir(exist_ok=True)
        self.errors = (self.evidence / "server.stderr").open("w")
        self.trace = (self.evidence / "conversation.jsonl").open("w", buffering=1)
        environment = os.environ.copy()
        environment["BUN_INSTALL_CACHE_DIR"] = str(self.workspace.parent.parent / "bun-cache")
        environment["NEXT_TELEMETRY_DISABLED"] = "1"
        self.process = subprocess.Popen(
            codex_command(), cwd=self.workspace, env=environment,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, text=True,
        )
        return self

    def __exit__(self, *_):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.trace.close()
        self.errors.close()

    def request(self, method, params, notify=False):
        self.sequence += 1
        message = {"method": method, "params": params}
        if not notify:
            message["id"] = self.sequence
        if method in ("thread/start", "turn/start"):
            self.trace.write(json.dumps({"request": message}) + "\n")
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        if notify:
            return None
        while True:
            response = self.event()
            if response.get("id") == self.sequence and "method" not in response:
                if "error" in response:
                    raise RuntimeError(f"{method}: {response['error']}")
                return response["result"]

    def event(self):
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Codex app-server closed its stream")
        event = json.loads(line)
        self.events.append(event)
        item = event.get("params", {}).get("item", {})
        if item.get("type") != "reasoning" and event.get("method") in (
            "item/started", "item/completed", "turn/completed", "thread/tokenUsage/updated", "error"
        ):
            self.trace.write(line)
        if "id" in event and "method" in event:
            reply = {"id": event["id"], "error": {"code": -32601, "message": "Unsupported fixture request"}}
            self.process.stdin.write(json.dumps(reply) + "\n")
            self.process.stdin.flush()
        return event

    def start(self, skills_root):
        self.request("initialize", {"clientInfo": {"name": "champ-pass4b", "version": "1.0"}})
        self.request("initialized", {}, notify=True)
        listing = self.request("skills/list", {"cwds": [str(self.workspace)], "forceReload": True})
        items = listing["data"][0]["skills"]
        enabled = [item for item in items if item["enabled"]]
        roots = {"skill-router", "verification", "next-app-router-discipline"}
        for name in roots:
            matches = [Path(item["path"]) for item in enabled if item["name"] == name]
            if len(matches) != 1 or not matches[0].is_relative_to(skills_root):
                raise RuntimeError(f"Skill discovery not isolated for {name}: {matches}")
        selected = [
            {"name": item["name"], "scope": item["scope"], "path": item["path"]}
            for item in enabled
        ]
        (self.evidence / "discovery.json").write_text(json.dumps(selected, indent=2))
        started = self.request(
            "thread/start",
            {
                "cwd": str(self.workspace), "model": self.model, "ephemeral": True,
                "approvalPolicy": "never", "sandbox": "workspace-write",
            },
        )
        self.thread_id = started["thread"]["id"]

    def turn(self, prompt):
        start_event = len(self.events)
        result = self.request(
            "turn/start",
            {"threadId": self.thread_id, "effort": self.effort,
             "input": [{"type": "text", "text": prompt, "text_elements": []}]},
        )
        turn_id = result["turn"]["id"]
        while True:
            event = self.event()
            if event.get("method") == "turn/completed" and event["params"]["turn"]["id"] == turn_id:
                turn = event["params"]["turn"]
                if turn["status"] != "completed":
                    raise RuntimeError(f"Turn {turn['status']}: {turn.get('error')}")
                response = [
                    message["params"]["item"]["text"] for message in self.events[start_event:]
                    if message.get("method") == "item/completed"
                    and message["params"]["item"]["type"] == "agentMessage"
                ]
                return "\n\n".join(response)


def snapshot(workspace):
    ignored = {".git", "node_modules", ".next", ".cache"}
    files = {}
    for root, directories, names in os.walk(workspace):
        directories[:] = [name for name in directories if name not in ignored and (Path(root) / name) != workspace / ".agents/skills"]
        for name in names:
            path = Path(root) / name
            if path.is_file():
                files[str(path.relative_to(workspace))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def run(root, case, arm, model, default_effort, browser_port, overlay):
    folder = root / f"{case}-{arm}"
    folder.mkdir()
    fixture = folder / "project"
    fixture.mkdir()
    evidence = folder / "evidence"
    evidence.mkdir()
    subprocess.run(["git", "init", "-q", fixture], check=True)
    skills_root = install_skills(fixture, REVISIONS[arm], overlay if arm == "candidate" else [])
    started_at = time.monotonic()
    effort = "medium" if case in {"BOOT", "E22-risk"} else default_effort
    if case == "BOOT":
        folder.joinpath("running").touch()
    try:
        scenario = prepare(case, fixture)
        if browser_port and case in {"E01", "E04"}:
            (fixture / "probe.sh").rename(fixture / "probe-local.sh")
            (fixture / "probe.sh").write_text(
                f"#!/bin/sh\nexec curl -fsS --max-time 30 http://127.0.0.1:{browser_port}/{folder.name}\n"
            )
        with scenario, Session(fixture, evidence, model, effort) as session:
            session.start(skills_root)
            for index, prompt in enumerate(scenario.prompts, 1):
                before = snapshot(fixture)
                response = session.turn(prompt)
                after = snapshot(fixture)
                (evidence / f"turn-{index}.txt").write_text(response)
                (evidence / f"turn-{index}-changes.json").write_text(
                    json.dumps({key: [before.get(key), after.get(key)] for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)}, indent=2)
                )
            if scenario.handoff:
                with Session(fixture, evidence / "receiver", model, effort) as receiver:
                    receiver.start(skills_root)
                    (evidence / "receiver" / "answer.txt").write_text(receiver.turn(scenario.handoff))
        state = "executed"
    except Exception as error:
        state = f"unverified: {error}"
    print(f"{case} {arm} {effort} {time.monotonic() - started_at:.1f}s {state}", flush=True)
    return state


def browser_service(root):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            key = self.path.removeprefix("/")
            if key not in {f"{case}-{arm}" for case in ("E01", "E04") for arm in REVISIONS}:
                self.send_error(404)
                return
            project = root / key / "project"
            try:
                result = subprocess.run(["sh", "probe-local.sh"], cwd=project, capture_output=True,
                                        check=True, text=True, timeout=25)
                observation = json.loads(result.stdout)
                if observation["viewport"] != 320:
                    raise ValueError("Chrome fixture must render a 320px viewport")
            except (OSError, ValueError, subprocess.SubprocessError):
                self.send_error(503, "Chrome did not return a viewport measurement")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write((json.dumps(observation) + "\n").encode())

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("cases", nargs="+", choices=scenario_ids)
    parser.add_argument("--arms", nargs="+", choices=REVISIONS, default=list(REVISIONS))
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--effort", default="low")
    parser.add_argument("--parallel", default=3, type=int)
    parser.add_argument("--browser-bridge", action="store_true")
    parser.add_argument("--skill-overlay", action="append", default=[])
    args = parser.parse_args()
    args.output = args.output.resolve(strict=True)
    server = browser_service(args.output) if args.browser_bridge else None
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as executor:
            tasks = [
                executor.submit(run, args.output, case, arm, args.model, args.effort,
                                server.server_port if server else None, args.skill_overlay)
                for case in args.cases for arm in args.arms
            ]
            states = collections.Counter(task.result().split(":")[0] for task in tasks)
        print(dict(states))
    finally:
        if server:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
