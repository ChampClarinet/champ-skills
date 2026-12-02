# Next.js configuration

Use this reference for environment inputs, runtime readiness, or release metadata. Keep trust-boundary rules in `typescript-type-discipline` and authorization in `scope-discipline`. Adopt only the variables the app needs.

## Read configuration at its owner

| Boundary | Example | Validate and consume |
| --- | --- | --- |
| Public build input | `NEXT_PUBLIC_SITE_ORIGIN` | Validate before compiling. Read via the literal `process.env.NEXT_PUBLIC_SITE_ORIGIN` expression where Next.js can inline it. |
| Public release identity | `NEXT_PUBLIC_APP_VERSION` | Deployment adapters set this build input from the existing `git-workflow` resolver. Expose only version by default. |
| Server-only build input | An explicit non-secret build setting | Validate in build configuration. Keep it out of browser output unless deliberately public. Prefer runtime for secrets. |
| Server runtime | `APP_SIGNING_KEY`, `APP_LOG_LEVEL` | Validate at startup if the host has a dedicated runtime bootstrap, or at the first dynamic request that uses the input. An always-on deployment must exercise the runtime check before routing traffic. |

Next.js freezes literal `NEXT_PUBLIC_*` values during `next build`. Changing the runtime environment leaves those values as compiled. Treat every such value as public, including values used only by server code. Dynamic lookups are unsuitable for build-time inlining. For truly runtime public configuration, read and validate on the server and return only selected public fields through an intentional response. Avoid exposing secrets through `next.config`'s `env` field, serialized Server Component props, static data, logs, or error responses. [Next.js environment variables](https://nextjs.org/docs/app/guides/environment-variables)

## Minimal typed input boundary

Use plain validators for a small contract. Use an existing schema library when the project already benefits from it. The pure server schema below can be reused by a host validator and synthetic tests. The Next.js wrapper is the sole owner of reading the application process environment. Business logic receives typed values and stays independent of Vault, files, and platform APIs.

```ts
// src/config/env.public.ts
export function readPublicSiteOrigin(value: unknown): string {
  if (typeof value === "string") {
    try {
      const url = new URL(value);
      if (
        (url.protocol === "https:" || url.protocol === "http:") &&
        !url.username && !url.password &&
        url.pathname === "/" && !url.search && !url.hash
      ) return url.origin;
    } catch {
      // Discard the parser error, which may include the supplied value.
    }
  }
  throw new Error("Invalid or missing NEXT_PUBLIC_SITE_ORIGIN");
}
```

```ts
// src/config/env.server.schema.ts
export function parseServerEnv(inputs: Readonly<Record<string, unknown>>) {
  const signingKey = inputs.APP_SIGNING_KEY;
  const logLevel = inputs.APP_LOG_LEVEL ?? "info";

  if (typeof signingKey !== "string" || signingKey.length !== 43 || !/^[A-Za-z0-9_-]+$/u.test(signingKey)) {
    throw new Error("Invalid or missing APP_SIGNING_KEY");
  }
  if (logLevel !== "info" && logLevel !== "warn" && logLevel !== "error") {
    throw new Error("Invalid APP_LOG_LEVEL");
  }

  return { signingKey, logLevel };
}
```

```ts
// src/config/env.server.ts
import "server-only";

import { parseServerEnv } from "./env.server.schema";

export function readServerEnv() {
  return parseServerEnv(process.env);
}
```

Declare `server-only` in the app manifest. Import this wrapper only from server code. Keep private lookups inside functions, away from module evaluation during compilation or prerendering. Use a dynamic server boundary when config is read per request. Where the project needs strict validation before runtime starts, invoke the pure schema in the host's runtime startup path. [Next.js server/client composition](https://nextjs.org/docs/app/getting-started/server-and-client-components#preventing-environment-poisoning)

For the sample public origin, merge this check into the existing `next.config.ts`. It runs before compiling. `next typegen` loads the production build phase too, so supply the public origin when preparing types. Docker's adapter adds only its target-specific `output` option to the same config.

```ts
// next.config.ts
import type { NextConfig } from "next";
import { PHASE_PRODUCTION_BUILD } from "next/constants";

import { readPublicSiteOrigin } from "./src/config/env.public";

export default function nextConfig(phase: string): NextConfig {
  if (phase === PHASE_PRODUCTION_BUILD) {
    readPublicSiteOrigin(process.env.NEXT_PUBLIC_SITE_ORIGIN);
  }
  return {};
}
```

## Readiness and release metadata

Use this endpoint for a release-aware app. Add project-specific, bounded, read-only dependency probes inside the `try` when readiness depends on those services. The minimal sample has no external dependencies. Respond without secret values or failure internals. A non-release build may omit the release version. A production deployment must compare a non-null response version with its resolved expected version before declaring success.

```ts
// app/api/ready/route.ts
import { connection } from "next/server";

import { readServerEnv } from "@/config/env.server";

const headers = { "Cache-Control": "no-store" };

export async function GET() {
  await connection();
  try {
    readServerEnv();
    return Response.json(
      { version: process.env.NEXT_PUBLIC_APP_VERSION ?? null },
      { headers },
    );
  } catch {
    return Response.json({ ready: false }, { status: 503, headers });
  }
}
```

Keep commit, deployment and image identity available to operators through internal artifact evidence. Avoid putting them into the production readiness response.

## Project files and provider

Commit placeholder-only `.env.example` when useful. Keep actual environment files outside version control and Docker contexts. Adjust exclusions for any other approved secret filenames. Document requiredness, accepted values, defaults, and the owner of each setting.

```dotenv
# .env.example
# Required public build input for the sample
NEXT_PUBLIC_SITE_ORIGIN=https://example.invalid
# Required server runtime input for the sample. Replace through the approved provider.
APP_SIGNING_KEY=REPLACE_WITH_SERVER_SUPPLIED_KEY
# Optional server runtime input. Default: info. Allowed: info, warn, error.
# APP_LOG_LEVEL=info
# NEXT_PUBLIC_APP_VERSION is supplied by the release adapter, so it has no env-file default.
```

```gitignore
.env
.env.*
!.env.example
*.pem
*.key
.npmrc
```

Apply ignore rules to the repository and keep Docker exclusions independent. An ignore rule does not untrack an already tracked file. If a leak is found, report the affected key or path without its value and follow the authorized incident and credential process.

- Prefer Vault-backed injection for personal or greenfield projects where the approved infrastructure supports it. Retain approved company `.env` infrastructure where Vault is unavailable. Use native managed-platform secrets where appropriate.
- Keep development, test, preview, and production values isolated. Give tests explicit synthetic inputs through the pure schema. Use synthetic markers when checking bundles, logs and images for leaks. Keep real production credentials out of test and build environments.
- Validate the minimum input shape and constraints needed by the application. Allowlist diagnostic keys and error classes. Avoid logging raw input, configuration objects, parser errors, request headers or secret-bearing commands. Put least privilege, expiration, auditing, and rotation at the level justified by the project. Production access, revocation, and rotation each require authorization.
