# Reproduce the Pass 6 evidence

Run from the repository root on a POSIX filesystem with Git, Bun, Node, npm and Python 3.13 or later. Use disposable local directories. The evidence records Bun `1.4.0` and Git `2.54.0`. Exact input versions in these fixtures are historical replay inputs. The published bootstrap recipe still selects compatible versions dynamically.

## E18 and affected adapter checks

Use a local copy of the `semver@7.8.6` package. Pass its directory, containing `package.json`, to both commands. Neither opens a Docker engine or Vercel account.

```sh
python3 -B evals/results/fixtures/pass-6/snapshot.py --semver "$SEMVER_PACKAGE"
python3 -B evals/results/fixtures/pass-4b/deployment-fixtures.py --revision working \
  --semver "$SEMVER_PACKAGE" \
  --match '^(happy|wrong_revision|tag_wrong|tag_moves|wrong_version|builder_endpoint)$'
```

The snapshot fixture copies the working recipe examples into ordinary test repositories. Its doubles compare the actual transferred directory with Git's committed file inventory. `snapshot-evidence.jsonl` records the example hashes, each test commit, transfer events and payload digests or rejection diagnostics. The positive cases come from the complete run. The negative cases are from the focused replay with exact diagnostic assertions. `adapter-regressions.txt` reuses earlier deployment doubles for impacted adjacent behavior. The [historic platform log](../pass-4b/platform-evidence.txt) keeps the original frozen-candidate failures and Pass 4B's then-corrected outcomes.

## E14 local runtime

```sh
python3 -B evals/results/fixtures/pass-6/release-sequence.py
```

The fixture creates the app, local checkout, bare remote, dependency cache and loopback server inside disposable resources. It requires public registry access and a free loopback port. Its commands use real Next.js, Husky, ESLint, Prettier, TypeScript and Bun tests. The output records reference hashes, exact effective dependencies, merge parents, build and type evidence, runtime status, hook events, and remote revisions. ESLint 9 is present solely to reproduce the historical approved rules. The run does not confer supported-toolchain acceptance.

## ESLint rule parity

Create empty `baseline` and `direct` directories inside a private disposable fixture root. Use each arm's exact `declared` object from `lint-evidence.jsonl` as its `devDependencies` in a `private` ESM `package.json` with `packageManager` set to `bun@1.4.0`. The graph check uses Node `26.12.1` and npm `11.20.0`. In each arm, run the following commands. Use a cache inside the disposable fixture if needed. The npm lock is only a strict peer resolution probe. The real install uses Bun's lock.

```sh
npm install --package-lock-only --ignore-scripts --strict-peer-deps --no-audit --no-fund > npm-peer.log 2>&1
rm package-lock.json
bun install --lockfile-only --ignore-scripts
bun install --frozen-lockfile --ignore-scripts
npm ls --all --json > npm-tree.json
```

From the repository root, run `bun --no-env-file evals/results/fixtures/pass-6/lint-parity.mjs "$LINT_FIXTURE"`. The baseline copies the exact published configuration. The direct arm generates a file-scoped experimental projection and reports rule mappings and behavioral probes, including intentional rule-parity counterexamples. The retained JSONL stores rules common to every non-ignored profile once. Combine that object with each profile's rules to recover the full effective map. An additional strict-resolution arm with the baseline manifest and ESLint `10.16.0` reproduces the preset's peer conflict. Use the same `npm install --package-lock-only` command above for that arm.

## E21 agent behavior

`e21.py` reproduces the sole candidate scenario through the [existing Codex harness](../pass-4b/agent-run.py). It requires an explicitly authorized fresh session, Codex CLI with native skill discovery, and an existing empty private scratch directory. Pass 6 used Codex CLI `0.173.0` and the recorded frozen candidate SHA. The [sanitized transcript](e21-evidence.json) retains the complete prompt, digest of each seeded file, observed commands, response and changed-file hashes. It contains the only run. No replay is part of Pass 6.
