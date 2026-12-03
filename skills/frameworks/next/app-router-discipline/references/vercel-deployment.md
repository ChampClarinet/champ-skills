# Next.js Vercel deployment

Use for an approved Vercel target. Keep the [bootstrap baseline](bootstrap.md) and [configuration boundaries](configuration.md). Champfolio provides evidence for platform-native Git integration, preview builds from `develop`, and production from `main` at the audited revisions. Hosted promotion controls for that project are unverified. Preserve existing native preview workflows. Keep the production release manual and use `git-workflow` for exact Git and tag evidence, `scope-discipline` for authorization, and `verification` for release and recovery evidence. [Vercel Git integration](https://vercel.com/docs/git)

## Project and environment

- Confirm the Vercel team, project, approved production branch, production domain and Git remote. Keep Development, Preview and Production variables isolated. Use branch-specific Preview values only when required. Standard Vercel project variables can be visible to build steps as well as Functions. Server-only application code limits where a value is read and cannot enforce when the platform supplies it. Require an approved runtime-only source for private inputs, or explicit approval for build exposure with documented scope. Block production release if neither condition is met. Never put private values in commands, deployment metadata, or logs.
- Provide intentionally public values during the build. Next.js embeds literal `NEXT_PUBLIC_*` expressions at build time. Production uses the production public site origin. Runtime settings are consumed through the server-only boundary. Scope secrets to the minimum environment and application access available. After changing environment values, stage a new deployment and verify it. Keep actual `.env` files and locally generated output out of CLI uploads with the platform ignore rules and a prepared clean checkout. [Vercel environment variables](https://vercel.com/docs/environment-variables)
- Use the pinned Bun and frozen lockfile for final-commit checks. A snapshot upload has no Git directory. Its install step must receive `HUSKY=0`; the staging command sets that build variable explicitly. Verify the effective install configuration before staging. Where the project uses Vercel's documented install override, set `HUSKY=0 bunx bun@<project-pin> install --frozen-lockfile` using the concrete version in `packageManager`. That selects the install Bun only. Verify the executable used by the build command itself, including any nested `bun` invocation. Record observed install and build versions from safe evidence. If the build cannot use the approved pin, resolve the exception before release. Choose a supported Node.js LTS Functions runtime for the selected Next.js release by default. Vercel's Bun Functions runtime is a separate beta option and requires an approved compatibility decision. [Vercel Bun pinning](https://vercel.com/docs/package-managers#pinning-a-bun-version) · [Bun Functions runtime](https://vercel.com/docs/functions/runtimes/bun)

## Production promotion control

A successful automatic production deployment can acquire production domains before a release tag has been verified. Where this is possible, require an approved, project-specific control that prevents automatic production traffic assignment or automatic production deployment from that branch. Keep native previews in place where possible. Confirm the control applies to every active Git, CLI and dashboard production path that operators use. A staged CLI command controls its own deployment only. Where hosted evidence is unavailable or the control cannot be confirmed, leave the production path blocked and report the gap. Existing hosted checks count only when their exact semantics and enforcement have been verified. [Vercel promotion settings](https://vercel.com/docs/deployments/promoting-a-deployment) · [Automatic deployment checks](https://vercel.com/docs/deployment-checks)

## Authorized manual release

1. Identify the final merged commit and confirm a clean prepared checkout at that revision. Complete the `git-workflow` final-commit checks. Use the same resolver as other targets. Set the nonsecret shell inputs `RELEASE_BRANCH`, `RELEASE_SHA`, and `RELEASE_REMOTE` to the approved production values. The following is the read-only release gate. Repeat it immediately before promotion.

   ```sh
   set -eu
   : "${RELEASE_BRANCH:?approved production branch required}"
   : "${RELEASE_SHA:?verified full merged SHA required}"
   : "${RELEASE_REMOTE:?approved Git remote required}"
   VERSION=$(
     RELEASE_BRANCH="$RELEASE_BRANCH" RELEASE_SHA="$RELEASE_SHA" RELEASE_REMOTE="$RELEASE_REMOTE" \
       bun --no-install --no-env-file -e '
         import { git, resolveVersion, requireRemoteReleaseTag } from "./scripts/release-version.mjs";
         const { RELEASE_BRANCH: branch, RELEASE_SHA: commit, RELEASE_REMOTE: remote } = process.env;
         const ref = "refs/heads/" + branch;
         if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/u.test(remote) ||
             git(["symbolic-ref", "--short", "HEAD"]).trim() !== branch ||
             git(["rev-parse", "--verify", "HEAD"]).trim() !== commit ||
             git(["status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none"]) !== "" ||
             git(["ls-remote", "--exit-code", "--refs", "--", remote, ref]).trim() !== commit + "\t" + ref) {
           throw new Error("Use a clean checkout at the approved remote production commit.");
         }
         const release = resolveVersion({ branch, commit, release: true });
         requireRemoteReleaseTag(remote, release);
         process.stdout.write(release.version);
       '
   )
   ```

2. After the gate and explicit deployment authorization, upload that exact source to the confirmed team/project as a **staged Production deployment**. Use the project's approved CLI version and copy the [exact deployment source helper](../../../../engineering/git-workflow/references/release.md#exact-deployment-source). Pass its verified source directory directly to Vercel. The example assumes a single app whose tracked tree contains all build inputs and excludes secrets. If a project needs submodules, generated sources, or transformations of the committed tree, use its approved reproducible upload procedure. Production env is selected when staging. Use `--skip-domain` to keep public traffic on the current deployment. [Vercel deploy flags](https://vercel.com/docs/cli/deploy)

   ```sh
   set -eu
   : "${VERCEL_SCOPE:?approved team required}"
   : "${VERCEL_PROJECT:?approved project required}"
   : "${VERSION:?verified release version required}"
   : "${RELEASE_SHA:?verified full merged SHA required}"
   staging_dir=$(mktemp -d)
   trap 'rm -rf -- "$staging_dir"' 0
   trap 'exit 1' HUP INT TERM
   bun --no-install --no-env-file -e '
     import { createReleaseSnapshot } from "./scripts/release-snapshot.mjs";
     createReleaseSnapshot(process.argv[1], process.argv[2]);
   ' "$RELEASE_SHA" "$staging_dir/source"
   vercel deploy --cwd "$staging_dir/source" --prod --skip-domain \
     --scope "$VERCEL_SCOPE" --project "$VERCEL_PROJECT" \
     --build-env HUSKY=0 \
     --build-env "NEXT_PUBLIC_APP_VERSION=$VERSION"
   ```

3. Capture the immutable URL and deployment ID. Use trusted Git-linked metadata or record the verified source commit and the resulting deployment ID together. The snapshot upload has no local Git metadata. A user-set metadata field or a matching version string alone is insufficient. Confirm the team and project, the Production target, candidate readiness, and that public production domains still point to the previous deployment. Probe the staging URL's `/api/ready` with the project's authorized access path. Compare its version to `VERSION` and check a relevant smoke behavior. Record the previously serving known-good deployment ID, version, and recovery compatibility. If a required signal is inaccessible, do not promote.
4. Run the release gate again and recheck the resolved version against the candidate. With explicit promotion authorization, promote the exact inspected deployment ID with `vercel promote "$DEPLOYMENT_ID" --scope "$VERCEL_SCOPE"`. Confirm completion using the platform's status and observe the production domain's routing, readiness and served version. A CLI timeout does not settle whether promotion completed. Inspect actual routing before retrying or recovering. [Vercel promote](https://vercel.com/docs/cli/promote)
5. Recover only when authorized and compatible with current data and external state. Use the known-good deployment ID through the project's verified rollback or promotion control. Recheck exact routing, readiness and served version. Confirm whether the platform action changed automatic domain assignment before any next release. Observe and report recovery evidence separately from the failed release. [Vercel rollback](https://vercel.com/docs/deployments/rollback-production-deployment) · [Instant Rollback behavior](https://vercel.com/docs/instant-rollback)

Keep commit and deployment identity in the operator record. Production public readiness exposes only the version from the shared configuration example. Report portal or API visibility gaps explicitly.
