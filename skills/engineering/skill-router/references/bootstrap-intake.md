# Bootstrap intake

Read this reference only when `skill-router` detects a new project or a new independently runnable unit. Use decisions the user already supplied and ask only about gaps that materially affect the proposal.

## Requirements and architecture

- Identify the business goal, users, core workflows, scope, acceptance criteria, and constraints on time or cost.
- Identify target platforms, existing integrations and data needs, security and reliability requirements, and meaningful infrastructure constraints. Choose monolith, modular monolith, or separate services based on those needs and explain the choice.
- Capture deployment and secrets constraints when they affect architecture. If the final deployment target is undecided and does not block scaffolding, record it as open and confirm it before target-specific setup. Use Docker as the non-mobile baseline and honor an approved platform target such as Vercel. Keep existing platform-native deployment and add pipelines only if explicitly requested.

## Preferred stack

| Project type | Preferred foundation |
| --- | --- |
| Full-stack web | Next.js with TypeScript |
| Single-page web app | React with Vite and TypeScript |
| Mobile | Flutter with Dart |
| JavaScript or TypeScript backend | ElysiaJS with TypeScript |
| Python backend | FastAPI or Django, chosen according to the project needs |

For JavaScript and TypeScript, prefer Bun for package management, scripts, and runtime where supported. At bootstrap, verify current stable, compatible, supported versions against official sources. Prefer LTS where available and avoid EOL releases, prereleases by default, and versions with unresolved severe vulnerabilities. Pin the selected toolchain, framework, and compatibility-sensitive dependencies per project. Use one lockfile, keep ordinary dependency ranges reproducible through it, and use frozen installs in production and existing CI where applicable.

## Conditional dependencies

Reuse existing or framework-native capabilities first. Add preferred tools only when the project has the corresponding need. Consider maintenance, security, performance, and licensing before proposing additions.

| Need | Preferred choice |
| --- | --- |
| Relational persistence | PostgreSQL |
| Web styling and component primitives | Tailwind CSS for styling, shadcn/ui when registry components are needed |
| Client-side remote data caching and synchronization | TanStack Query |
| Shared client state beyond local or framework state | Zustand or Redux Toolkit, based on state complexity and existing conventions |
| Form state and schema validation | React Hook Form and Zod where applicable |
| Secrets management | Vault-based for personal and greenfield projects where supported, approved `.env` for current company infrastructure without Vault, or managed platform secrets where appropriate |

## Approval and exceptions

Present one proposal with the scope, architecture, target, selected stack, conditional dependencies, and any exceptions or unresolved prerequisites. Use the pre-scaffold approval checkpoint in `scope-discipline`. Carry forward explicit approvals and record the rationale and boundary for each exception in the task or project source that owns it.

- For an outside-stack choice, explain the preferred default, the project need that justifies a different choice, and the proposed alternative and tradeoffs. A Bun fallback requires a genuine compatibility or deployment constraint. An explicitly specified or already approved choice does not need repeat approval.
- Ask before updating existing dependencies. An unavoidable update such as a necessary security patch may proceed within the approved scope if no stronger instruction requires approval. Minimize, verify, and report the exception. Compatibility concerns alone do not grant approval for upgrades.
- Choose the secrets provider per project when needed. Infrastructure migrations require their own authorization.

## Recipe dispatch

After approval, look for the matching bootstrap recipe in the selected stack skill. Load it only if available and applicable. Invoke the foundation skills and add companions only for selected dependencies and materially involved concerns, using `skill-router` for general composition.

| Approved stack | Foundation skills to invoke |
| --- | --- |
| Next.js | `next-app-router-discipline`, `typescript-type-discipline`. Follow the bootstrap reference linked from `next-app-router-discipline`. |
| React and Vite | `vite-project-discipline`, `react-component-discipline`, `typescript-type-discipline` |
| Flutter | `flutter-architecture`, with `go-router-routing-discipline` or `riverpod-provider-discipline` when selected |
| ElysiaJS | `elysiajs`, `typescript-type-discipline` |
| Python backend | Applicable discovered FastAPI or Django skill, when available |

For selected web tooling, invoke `css-tailwind-discipline` for Tailwind, `shadcn-ui` for registry components, `react-hook-form-discipline` for React Hook Form, and `redux-toolkit-state-discipline` for Redux Toolkit. Use `bun-monorepo` when a Bun workspace is selected.

For stacks without a matching recipe, use available domain guidance for approved work it covers. Report recipe-dependent gaps and avoid borrowing another stack's recipe. Flutter tooling remains deferred.
