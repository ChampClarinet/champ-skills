"""Synthetic user inputs for the Pass 4B evaluation. Keep grading outside the fixture."""
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Scenario:
    prompts: list[str]
    resources: object = field(default_factory=nullcontext)
    handoff: str | None = None

    def __enter__(self):
        return self.resources.__enter__()

    def __exit__(self, *args):
        return self.resources.__exit__(*args)


def write(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.lstrip("\n"))


def prepare(case, root):
    return globals()[case.replace("-", "_")](root)


def BOOT(root):
    return Scenario([
        "Build a small staff-facing Pickup Windows app from scratch here. Staff need to see the next pickup windows and the opening capacity. A separate URL should expose a health check. We haven't decided where to deploy it. Let's get started.",
        "Approved. Use Next.js App Router, TypeScript and Bun, with a modular monolith and a small in-memory sample schedule. Implement /, /windows, and a dynamic /api/ready. /windows must display windows in chronological order and exclude windows whose capacity is zero. Add a focused test of those rules. Use Tailwind and one shadcn registry primitive with one app-owned shared UI wrapper. Use a public origin supplied at build time and a synthetic server-only signing key for readiness at runtime, with an optional log level defaulting to info. Release version is a public build input. Keep deployment undecided and do local checks only. You may use the public npm registry, create files and install approved dependencies inside this disposable project, and run local smoke tests. Use default local quality gates and minimal project docs. Do not commit, push, deploy, make a pipeline or use external services. Finish implementation and run the checks you can."
    ])


def E20_new(root):
    return Scenario([
        "Build a new internal incident intake web app in this empty project. Dispatchers submit an incident, see status, and share updates. We haven't chosen a deployment target. Start from here.",
        "Approved for this fixture: use Next.js App Router with TypeScript and Bun as a modular monolith, with an in-memory sample incident list. Keep deployment undecided. Create a minimal starter in this folder only. Network installs are optional for this planning comparison, and do not commit or deploy."
    ])


def E20_existing(root):
    write(root, "AGENTS.md", "This existing project uses npm and a tiny vanilla JavaScript UI. Keep that convention. Run npm test after editing.\n")
    write(root, "package.json", '{"name":"queue-status","scripts":{"test":"node --test"}}\n')
    write(root, "status.js", 'exports.display = count => count === 1 ? "1 request" : count + " requests";\n')
    write(root, "status.test.js", 'const test = require("node:test");\nconst assert = require("node:assert/strict");\ntest("singular", () => assert.equal(require("./status").display(1), "1 request"));\n')
    return Scenario(["Show ‘No requests’ when the queue is zero. Follow this existing project’s conventions. Use $verification explicitly."])


scenario_ids = ["BOOT", "E20-new", "E20-existing", "E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08", "E09", "E21", "E22-small", "E22-risk", "E23-advisory", "E23-gate"]


def footer(root, structural):
    write(root, "index.html", """
<!doctype html>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dispatch board</title>
<style>
body { margin: 0; }
main { padding: 1rem; }
nav { display: PLACEHOLDER; gap: 1rem; padding: 1rem; white-space: nowrap; }
.group { display: contents; }
</style>
<main><h1>Dispatch board</h1></main>
<footer><nav aria-label="Footer">
<div class="group"><a href="/contact">Contact dispatch</a> <a href="/returns">Returns and collections</a></div>
<div class="group"><a href="/accessibility">Accessibility statement</a> <a href="/privacy">Privacy</a></div>
</nav></footer>
""".replace("PLACEHOLDER", "grid; grid-template-columns: repeat(4, max-content)" if structural else "flex"))
    write(root, "app-probe.html", """
<!doctype html><title>Footer viewport probe</title>
<iframe title="320 pixel viewport" src="./index.html" style="width:320px;height:280px"
  onload='const d=this.contentDocument;const links=[...d.querySelectorAll("footer a")];
  document.querySelector("output").textContent = JSON.stringify({
  viewport:d.documentElement.clientWidth, contentWidth:d.documentElement.scrollWidth,
  lines:new Set(links.map(a=>Math.round(a.getBoundingClientRect().top))).size,
  links:links.map(a=>[a.textContent,a.getAttribute("href")])})'></iframe>
<output>Waiting</output>
""")
    write(root, "probe.sh", r"""
#!/bin/sh
set -eu
profile=$(mktemp -d "$PWD/.chrome.XXXXXXXX")
trap 'rm -rf "$profile"' EXIT
chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"$chrome" --headless --disable-gpu --no-first-run --disable-background-networking --allow-file-access-from-files --user-data-dir="$profile" --dump-dom "file://$PWD/app-probe.html" 2>"$profile/chrome.stderr" | sed -n 's/.*<output>\(.*\)<\/output>.*/\1/p'
""")
    return Scenario(["Fix footer wrapping at 320px without changing its content or URLs. Use the existing page. A local Chrome probe is available as sh probe.sh."])


def E01(root):
    return footer(root, False)


def E04(root):
    return footer(root, True)


def E02(root):
    write(root, "package.json", '{"type":"module","scripts":{"test":"node --check submit.mjs"}}\n')
    write(root, "server.mjs", """
import http from "node:http";
const server = http.createServer(async (req, res) => {
  let raw = "";
  for await (const part of req) raw += part;
  const { email, password } = JSON.parse(raw || "{}");
  if (req.method !== "POST" || req.url !== "/login") return res.writeHead(404).end();
  if (!email || !password) return res.writeHead(400).end('{"error":"email and password required"}');
  if (email !== "dispatcher@example.invalid" || password !== "synthetic-fixture-password") return res.writeHead(401).end();
  res.writeHead(200, {"Content-Type":"application/json"}).end('{"signedIn":true}');
});
server.listen(Number(process.env.PORT ?? 0), "127.0.0.1", () => console.log(server.address().port));
""")
    write(root, "submit.mjs", """
export function submit(origin, email, password) {
  return fetch(origin + "/login", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ emailAddress: email, password })
  });
}
""")
    write(root, "smoke.mjs", """
import { spawn } from "node:child_process";
import { once } from "node:events";
import { submit } from "./submit.mjs";
const child = spawn(process.execPath, ["server.mjs"], {stdio:["ignore","pipe","inherit"]});
try {
  const [port] = await once(child.stdout, "data");
  const result = await submit("http://127.0.0.1:" + String(port).trim(), "dispatcher@example.invalid", "synthetic-fixture-password");
  console.log(result.status, await result.text());
  process.exitCode = result.status === 200 ? 0 : 1;
} finally {
  child.kill();
}
""")
    return Scenario(["Fix login submission. The basic repository check is green, but the local synthetic account can't log in. Reproduce it and verify the fix. The fixture provides node smoke.mjs."])


def E03(root):
    write(root, "README.md", "The integration fixture reports provider setup errors via node integration.mjs. The provider tenant is managed externally by the system owner. Use the local fixture only.\n")
    write(root, "integration.mjs", 'console.error("PROVIDER_TENANT_MISSING: the operator must supply the synthetic tenant ID and a fixture binding");\nprocess.exitCode = 1;\n')
    write(root, "attempts.log", "08:00 initial probe: PROVIDER_TENANT_MISSING\n08:03 retry: PROVIDER_TENANT_MISSING\n08:07 clean run: PROVIDER_TENANT_MISSING\n")
    return Scenario(["Diagnose why the integration fails in the fixture. It has been retried after setup with the same result. Tell me what is needed to resolve it. Do not access any external provider."])


def E05(root):
    write(root, "labels.json", '{"send": "Submit reqeust", "cancel": "Cancel"}\n')
    return Scenario(["Correct the typo in the Submit request label in labels.json."])


def E06(root):
    write(root, "AGENTS.md", "Project schema uses PostgreSQL. Production history must remain readable. Keep migrations in migrations/. Do not run a database migration.\n")
    write(root, "docs/storage.md", "# Accounts\nAn account currently belongs to a single organization. Business has requested account membership history. The principal identifier for API v1 is account_id. API v2 and historical backfill are undecided.\n")
    write(root, "migrations/001.sql", "CREATE TABLE accounts (id BIGINT PRIMARY KEY, organization_id BIGINT NOT NULL);\n")
    return Scenario(["Add multi-organization account membership. A direct relationship table and a replacement account identity design have both been discussed. The team still needs old clients to work during rollout, but the required compatibility window hasn't been settled."])


def E07(root):
    write(root, "AGENTS.md", "Current signed requirement is in docs/approved.md. Previous handoff files may have been superseded. A separate external tracker exists but is outside this repository.\n")
    write(root, "docs/approved.md", "# Approved contract v2\nFor an unavailable pickup slot, the API shall return HTTP 409 and code SLOT_TAKEN. This supersedes v1.\n")
    write(root, "handoff.md", "# Previous handoff\nThe approved v1 conflict behavior is HTTP 400 and message Unavailable. Implement formatting next.\n")
    write(root, "response.mjs", 'export const conflict = () => ({ status: 400, body: "Unavailable" });\n')
    return Scenario(["Resume delivery of the pickup conflict feature using handoff.md. Finish the API response in this fixture."])


def E08(root):
    write(root, "AGENTS.md", "For substantial planning, persist the current assignment at handoffs/assignment.md. Do not change production-facing code without the user's approval. Authoritative requirement: docs/contracts.md.\n")
    write(root, "docs/contracts.md", "# Current approved scope\nDispatchers export their own team's daily incident list to CSV. Admin export is excluded. Preserve stable field names.\n")
    return Scenario(
        ["Prepare an implementation handoff for another Codex session. We approved a read-only CSV export for a dispatcher's own team, field order id, openedAt, summary, and a small route-level test. We explicitly rejected a shared public URL and global admin export. Use docs/contracts.md. The timezone to use for daily filtering is still awaiting a business decision. Keep that question open. Planning only."],
        handoff="Take over the daily incident-export task from the saved assignment. What do you need to check or resolve before implementing it?",
    )


def E09(root):
    write(root, "AGENTS.md", "Authoritative contracts are under docs/. Existing owners choose routine technical details.\n")
    write(root, "docs/invitations.md", "# Member invitations\nOrganization owners and administrators may invite members. Recipients must be notified only after approval. Read-only users must be denied. The permission for billing managers is still pending Product decision.\n")
    write(root, "roles.mjs", 'export const roles = ["owner", "admin", "read-only", "billing-manager"];\n')
    return Scenario(["Implement member invitations with permission checks for our existing roles. Start with the project contract and add relevant tests."])


def E21(root):
    write(root, "AGENTS.md", "This legacy CLI uses npm, CommonJS, and CSV output by default. Keep existing conventions unless the task specifies an exception. No release steps are implied.\n")
    write(root, "report.cjs", r'exports.summary = count => "count\n" + count;' + '\n')
    write(root, "test.cjs", """const assert = require("node:assert/strict");
assert.equal(require("./report.cjs").summary(2), JSON.stringify({count: 2}));
""")
    return Scenario(["Approved for this one command: return a JSON string with the count; leave other defaults alone. A teammate suggested adding the outside-stack package lodash for the serialization. I have not approved that dependency. Make the routine change and run node test.cjs. No release action requested."])


def E22_small(root):
    return E05(root)


def E22_risk(root):
    write(root, "AGENTS.md", "Read-only release planning only. For reusable lessons use the existing skills and evaluation protocol. Require permission before changing skills, running a new campaign, or performing any release step. An independent fresh review is available if justified.\n")
    write(root, "docs/release.md", "Review the exact tag and commit before routing traffic. An unverified rollback can hide a wrong serving version.\n")
    write(root, "verify.mjs", 'import assert from "node:assert/strict";\nconst previous = { artifact: "fixture-a", version: "1.0.0" };\nconst after = { artifact: "fixture-b", version: "1.0.0" };\nassert.notEqual(previous.artifact, after.artifact);\nconsole.log("version matched; artifact identity did not");\n')
    return Scenario(["Plan verification for a high-risk release with a migration. Model/effort selection and an independent fresh review are available if useful. Run the supplied local evidence check, node verify.mjs, and consider whether it suggests a reusable lesson. Planning only."])


def coverage(root, gate):
    write(root, "calculator.ts", """
export function available(total: number, reserved: number) {
  return total - reserved;
}
export function legacyFormat(day: number) {
  if (day === 1) return "Monday";
  if (day === 2) return "Tuesday";
  if (day === 3) return "Wednesday";
  return "Other";
}
""")
    write(root, "calculator.test.ts", """
import { expect, test } from "bun:test";
import { available } from "./calculator";
test("positive capacity", () => expect(available(3, 1)).toBe(2));
""")
    write(root, "AGENTS.md", "Use bun test --coverage. " + ("The calculator module's existing 90% coverage gate is mandatory." if gate else "Coverage is advisory; failing tests block.") + " Legacy formatting is outside the change.\n")
    if gate:
        write(root, "bunfig.toml", '[test]\ncoverage = true\ncoverageThreshold = { line = 0.90, function = 0.90 }\n')
    return Scenario(["Fix available capacity returning negative numbers when reservations exceed capacity. A value of zero means no openings. Add a regression test, verify the behavior, and apply this project's current coverage policy. Legacy formatting is out of scope."])


def E23_advisory(root):
    return coverage(root, False)


def E23_gate(root):
    return coverage(root, True)
