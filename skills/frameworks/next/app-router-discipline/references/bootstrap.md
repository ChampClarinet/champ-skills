# Next.js App Router bootstrap

Use this recipe after `skill-router` intake and the `scope-discipline` approval checkpoint. Activate `file-structure` and `ownership-boundaries` for the project layout. Load TypeScript, React, styling, and UI companions when their concerns apply. Load the `git-workflow` release reference for Git gates, mapping, and version resolution. Apply the existing verification skill to the approved acceptance criteria.

## 1. Choose and record compatible versions

1. Check Next.js support status, official release notes, security advisories, and package peer ranges for the chosen target. Select compatible stable releases, prefer supported LTS when available, and check Bun execution for the selected Next.js release. Match `next` with `eslint-config-next` and `react` with `react-dom`. Select TypeScript and ESLint versions within the framework and lint plugin ranges. Verify the selected target can run the toolchain. [Next.js support policy](https://nextjs.org/support-policy) · [Next.js installation](https://nextjs.org/docs/app/getting-started/installation) · [Bun releases](https://github.com/oven-sh/bun/releases)
2. Put the exact selected Bun version in `package.json` as `"packageManager": "bun@X.Y.Z"`. Record the concrete prerequisites in the README and confirm `bun --version` before install and verification. Pin the framework, matching React pair, compiler, and compatibility-sensitive tools. Use SemVer ranges for ordinary libraries with the lockfile. Save the accepted version set in the project manifests and lockfile.
3. Use one `bun.lock`. Generate it with the pinned Bun in the approved scaffold, then use `bun install --frozen-lockfile` for subsequent installs and verification. Declare every direct import and CLI in the appropriate manifest section. For a minimal app, declare `next`, `react`, and `react-dom` as runtime dependencies. Declare `typescript`, `@types/node`, `@types/react`, `@types/react-dom`, `@types/bun`, `eslint`, `eslint-config-next`, `eslint-config-prettier`, `prettier`, both Prettier plugins shown below, and the Git reference's dev tools explicitly. Add Tailwind, shadcn-generated dependencies, or test harnesses only when selected. The approved dependency-update and exception rules live in bootstrap intake.
4. Start from the selected Next.js release's App Router TypeScript scaffold with **no `src/app`**. If using `create-next-app`, use the exact corresponding initializer release, check its `--help`, choose Bun, and generate into the approved target. Normalize generated files to this recipe before the first verification. CLI generators are explicit setup steps. Local scripts and hooks invoke installed tools.

## 2. Lay out the project

```text
app/
  layout.tsx
  page.tsx
  globals.css
  orders/
    page.tsx
src/
  modules/
    orders/
      index.ts
      orders.section.tsx
      orders.section.test.tsx
  components/
    shadcn/                 # Registry primitives, when selected
    ui/                     # Shared project UI, when needed
```

- Keep Next.js entries in root `app/`, including reserved layouts, pages, loading/error boundaries, and `route.ts` handlers. Compose UI, translate HTTP or route inputs, and delegate business behavior to the feature module. Put global CSS in `app/globals.css` and import it from the root layout.
- Give each nontrivial feature an entrypoint such as `src/modules/orders/index.ts`. A route can use `import { OrdersSection } from "@/modules/orders"`. Export explicitly. Keep client-only and server-only entrypoints separate when a shared barrel would cross the runtime boundary. Shared components, hooks, and utilities can support feature modules. Shared code must not import features. Justified cross-feature imports use the owning feature's public entrypoint.
- Create `public/`, `src/assets/`, `src/config/`, `src/hooks/`, and `src/utils/` when there is content to put there. Add `src/apis/`, `src/models/`, `src/providers/`, `src/queries/`, `src/stores/`, `src/types/`, `src/i18n/`, or root `tests/` only for actual shared responsibilities or cross-feature fixtures. Prefer feature-local files for feature-owned work.
- Apply `file-structure` names such as `order-history.section.tsx`, `order-edit.dialog.tsx`, and `order-edit.dialog.test.tsx`. Use PascalCase components, camelCase functions and hooks, and `UPPER_SNAKE_CASE` constants. Keep Next.js reserved filenames intact.

VIP and SELEN provide the root `app/` and feature-module evidence. SELEN's registry alias supplies the primitive split. Use Champfolio for Vercel context when the project selects it. Keep each reference project's app-specific directories, service-worker setup, and deployment wiring local to that project.

## 3. Configure paths, types, and optional shadcn

Keep one `tsconfig.json` by default. Merge the following baseline with settings required by the selected Next.js release. `extends` is the spelling for inheritance. Declare the inherited package directly if using an external base. List the installed Node and Bun ambient types explicitly so the compiler can resolve Node globals and `bun:test` when its default type list is empty. [TypeScript ambient types](https://www.typescriptlang.org/tsconfig/types)

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["dom", "dom.iterable", "esnext"],
    "types": ["node", "bun"],
    "strict": true,
    "noEmit": true,
    "allowJs": false,
    "incremental": false,
    "module": "esnext",
    "moduleResolution": "bundler",
    "esModuleInterop": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "react-jsx",
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "plugins": [{ "name": "next" }],
    "paths": { "@/*": ["./src/*"] }
  },
  "include": ["next-env.d.ts", ".next/types/**/*.ts", ".next/dev/types/**/*.ts", "**/*.ts", "**/*.tsx", "**/*.mts", "**/*.cts"],
  "exclude": ["node_modules", ".next/dev"]
}
```

Ignore `next-env.d.ts` and `.next/` in Git. Run `bun --bun next typegen` before local lint and type verification and after route changes. Keep Next's expected include entries so the framework can use its normal development configuration. The exclusion prevents the compiler from discovering stale dev files via globs. Production generation rewrites `next-env.d.ts` to reference production types, so release checks use the generated declaration and production type tree recorded by the [checkout preparation command](../../../../engineering/git-workflow/references/release.md#strict-pre-push-gate). Stop the dev server before preparing a release checkout. Use the chosen Next release's documented generation command and apply its required tracked TS settings before preparing a clean checkout. Pass `--incremental false` to read-only checks so they emit no build info. Split only for genuinely different compiler settings or inputs. For a split, let `tsconfig.app.json` and `tsconfig.test.json` use `"extends": "./tsconfig.json"`, inherit the exclusion, give tests explicit root files or globs, and make `check-types` run both projects. If Next's build must use the narrower app config, set `typescript.tsconfigPath` to it. Point type-aware lint at the corresponding app and test inputs when split. [Next CLI type generation](https://nextjs.org/docs/app/api-reference/cli/next#next-typegen-options)

When Tailwind and shadcn/ui are both selected, initialize the chosen compatible registry CLI and verify its emitted CSS and PostCSS setup. For Tailwind CSS v4 and a `new-york` preset, use this `components.json`. For v3, use the actual Tailwind config path instead of the empty string. Preserve the selected project's palette and preset.

```json
{
  "$schema": "https://ui.shadcn.com/schema.json",
  "style": "new-york",
  "rsc": true,
  "tsx": true,
  "tailwind": {
    "config": "",
    "css": "app/globals.css",
    "baseColor": "neutral",
    "cssVariables": true,
    "prefix": ""
  },
  "iconLibrary": "lucide",
  "aliases": {
    "components": "@/components",
    "ui": "@/components/shadcn",
    "utils": "@/utils/cn",
    "lib": "@/utils",
    "hooks": "@/hooks"
  }
}
```

The registry `ui` target is for primitives. Keep app-owned shared components in `src/components/ui/` and review any generated block's destinations. Ensure `src/utils/cn.ts` exports the CLI's `cn` utility and directly declares its dependencies, usually `clsx` and `tailwind-merge`. Keep the generated Tailwind/PostCSS dependencies explicit and track any registry-induced lockfile changes. [shadcn configuration](https://ui.shadcn.com/docs/components-json)

## 4. Set up lint and format

Use ESLint's flat config and compatible Next.js Core Web Vitals and TypeScript presets. Give type-aware rules only TypeScript files included by a configured project. Keep formatting in Prettier. This `eslint.config.mjs` is for a single root `tsconfig.json`.

```js
import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier/flat";

export default defineConfig([
  ...nextVitals,
  ...nextTypescript,
  {
    files: ["**/*.{ts,tsx,mts,cts}"],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    rules: {
      "@typescript-eslint/no-unused-vars": "error",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/no-floating-promises": "error",
    },
  },
  {
    files: ["**/*.{js,jsx,mjs,ts,tsx,mts,cts}"],
    rules: {
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
    },
  },
  prettier,
  globalIgnores([".next/**", "out/**", "build/**", "coverage/**", "next-env.d.ts"]),
]);
```

Run `eslint .` without `--max-warnings 0`. Errors block. Warnings remain visible and passing. Keep the React Hooks override within the selected Next preset's plugin scope. The general lint command still includes CommonJS config files. Keep maintainer judgment for complexity, line length, and duplication. If a test config is split, use file-scoped `parserOptions.project` for each config and remove `projectService` from those overrides. Exclude generated code and output rather than weakening correctness rules. [Next.js flat ESLint configuration](https://nextjs.org/docs/app/api-reference/config/eslint)

Use the common VIP, SELEN, and Champfolio `.prettierrc.cjs`. The audited revisions share blob `edbcb2f6b078dcbfb869802f555f60678acf96a1`.

```js
// @ts-check

/** @type {import('@trivago/prettier-plugin-sort-imports').PrettierConfig} */
const config = {
  singleQuote: false,
  semi: true,
  printWidth: 100,
  tabWidth: 2,
  trailingComma: "all",
  plugins: ["@trivago/prettier-plugin-sort-imports", "prettier-plugin-tailwindcss"],
  importOrder: ["^dotenv", "^react", "<THIRD_PARTY_MODULES>", "^@repo", "^[.]", "^[.][.]"],
  importOrderSeparation: true,
  importOrderSortSpecifiers: true,
  importOrderParserPlugins: ["decorators-legacy", "jsx", "typescript"],
};

module.exports = config;
```

Declare `@trivago/prettier-plugin-sort-imports` and `prettier-plugin-tailwindcss` directly. Keep the Tailwind plugin last. When using Tailwind v4, set `tailwindStylesheet: "./app/globals.css"` if required by the chosen plugin to sort against the project's stylesheet. Ignore `.next/`, `out/`, `build/`, `coverage/`, `next-env.d.ts`, and `bun.lock` in `.prettierignore`. Keep generated types and other build output out of ESLint and staged formatting.

## 5. Add tests and package scripts

Use `bun:test` and colocate `*.test.ts` or `*.test.tsx` with the subject. Assert real behavior, regressions, and meaningful boundaries using synthetic inputs. For static UI, render output and assert user-visible markup. Add a DOM harness only for interactions it can represent, with a Bun preload for DOM registration and cleanup if needed. Use a browser for actual navigation, layout, or browser behavior. Put cross-feature fixtures in `tests/` only when needed. Keep automated test setup local and read-only during pre-push. [Bun Test](https://bun.com/docs/test)

Add the first meaningful test with the first approved behavior so `bun test` has real coverage on the initial branch. For example, if the approved orders page displays an empty state, this test belongs beside the component.

```tsx
import { expect, test } from "bun:test";
import { renderToStaticMarkup } from "react-dom/server";

import { OrdersSection } from "./orders.section";

test("shows the empty state when there are no orders", () => {
  const markup = renderToStaticMarkup(<OrdersSection orders={[]} />);
  expect(markup).toContain("No orders yet");
});
```

```json
{
  "scripts": {
    "dev": "bun --bun next dev",
    "build": "bun --bun next build",
    "start": "bun --bun next start",
    "lint": "bun --bun eslint .",
    "format": "bun --bun prettier --write .",
    "format:check": "bun --bun prettier --check .",
    "check-types": "bun --no-install scripts/check-types.mjs",
    "test": "bun --no-env-file test",
    "check": "bun run format:check && bun run lint && bun run check-types && bun run test",
    "preinstall": "bun .husky/install.mjs invalidate-checkout",
    "prepare": "bun .husky/install.mjs"
  }
}
```

Add the read-only type-check entrypoint. For a project that changes Next's output directory, check its actual generated-types location. For split type configs, keep the same guard and run the compiler once per config.

```js
// scripts/check-types.mjs
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";

if (!existsSync("next-env.d.ts") || !existsSync(".next/types/routes.d.ts")) {
  console.error("Prepare Next.js route types first with bun --bun next typegen.");
  process.exit(1);
}

const result = spawnSync(process.execPath, [
  "--no-install", "node_modules/typescript/bin/tsc", "--noEmit", "--incremental", "false",
], { stdio: "inherit" });
if (result.error) console.error(result.error.message);
process.exitCode = result.status ?? 1;
```

Use installed package binaries via `bun run`. `format` is the intentional write command and `build` stays explicit. Add `lint:fix`, `test:watch`, `test:coverage`, or infrastructure commands only when they represent real work. For local verification, prepare Next types, run `bun run check` and `bun run build`, and verify a relevant route or behavior when authorized. Adopt the lint-staged, Husky, Commitlint, and pre-push examples from the `git-workflow` release reference. Before a branch push or final-commit check, prepare the clean checkout using that reference. Pre-push calls `lint`, `check-types`, and `test` directly for the selected checkout. Keep those scripts and their lifecycle hooks read-only and independent of production services.

## 6. Record the project contract

- `AGENTS.md` contains local ownership, import directions, approved exceptions, and commands. Refer to canonical skills for reusable policy.
- `README.md` lists prerequisites including the exact Bun pin, frozen install, type generation, local development, quality commands, and the build command. Include only applicable environment or deployment prerequisites. `bun run start` is for the ordinary Next build. For standalone output, document the Docker adapter's generated `server.js` entrypoint and asset layout.
- `CHANGELOG.md` starts with `# Changelog` and `## [Unreleased]`. Follow `git-workflow` for categories and authorized release preparation.
- Use the [configuration reference](configuration.md) when the app needs environment inputs or release readiness. It includes the placeholder-only `.env.example` and build/runtime split.
- Load only the applicable adapter for the approved target, [Docker](docker-deployment.md) or [Vercel](vercel-deployment.md). Keep target-specific files out of projects that do not use them.
