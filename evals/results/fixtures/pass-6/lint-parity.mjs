// Focused rule-map and behavior probe. Run through Bun with an installed baseline and direct fixture.
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";

const fixture = resolve(process.argv[2]);
const bootstrap = readFileSync(new URL("../../../../skills/frameworks/next/app-router-discipline/references/bootstrap.md", import.meta.url), "utf8");
const extract = (language) => bootstrap.match(new RegExp(`^\x60{3}${language}\\n([\\s\\S]*?)^\x60{3}$`, "mu"))[1];
const paths = [
  "app/page.tsx", "app/api/ready/route.ts", "src/example.ts", "src/example.jsx", "src/example.js",
  "src/example.mts", "src/example.cts", "next.config.ts", "eslint.config.mjs", "scripts/release.mjs",
  "postcss.config.js", "commitlint.config.cjs", "next-env.d.ts", ".next/types/routes.d.ts",
  "out/app.js", "build/app.js", "coverage/app.js",
];
const probes = {
  warning_next: ["app/page.tsx", 'export default function Page() { return <img src="/cover.png" alt="cover" />; }'],
  warning_a11y: ["app/page.tsx", 'export default function Page() { return <Image src="/cover.png"/>; }\nfunction Image() { return null; }'],
  warning_import: ["src/example.js", "export default { value: 1 };"],
  warning_hooks: ["src/example.jsx", 'import { useEffect } from "react"; export function Pane({ id }) { useEffect(() => { console.log(id); }, []); return null; }'],
  error_hooks: ["src/example.jsx", 'import { useState } from "react"; export function Pane({ ok }) { if (ok) useState(0); return null; }'],
  error_types: ["src/example.ts", 'async function getData() { return 42; }\ngetData();\nexport function identity(value: any) { return value; }'],
  error_text: ["app/page.tsx", "export default function Page() { return <div>Don't close</div>; }"],
  error_legacy_class: ["src/example.jsx", 'import React from "react"; export class Pane extends React.Component { componentDidMount() { this.isMounted(); } render() { <div />; } }'],
  legacy_create_react_class: ["src/example.jsx", 'import createReactClass from "create-react-class"; export const Pane = createReactClass({ render() { <div />; } });'],
  class_throw_only: ["src/example.jsx", 'import React from "react"; export class Pane extends React.Component { render() { throw new Error("broken"); } }'],
  class_partial_return: ["src/example.jsx", 'import React from "react"; export class Pane extends React.Component { render() { if (this.props.show) return <div />; } }'],
  error_duplicate_props: ["src/example.jsx", 'export function Pane() { return <div title="first" title="again" />; }'],
  error_unbound_jsx: ["src/example.jsx", "export function Pane() { return <MissingView />; }"],
  commonjs: ["commitlint.config.cjs", "module.exports = { name: 'example' };"],
};

function emit(value) {
  process.stdout.write(`${JSON.stringify(value)}\n`);
}

function manifest(dir, packageName) {
  return JSON.parse(readFileSync(join(dir, "node_modules", packageName, "package.json"), "utf8"));
}

function sorted(value) {
  if (Array.isArray(value)) return value.map(sorted);
  if (value === null || typeof value !== "object") return value;
  return Object.fromEntries(Object.keys(value).sort().map((key) => [key, sorted(value[key])]));
}

function digest(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

async function load(arm) {
  const cwd = join(fixture, arm);
  const require = createRequire(join(cwd, "package.json"));
  const { ESLint } = require("eslint");
  writeFileSync(join(cwd, "tsconfig.json"), extract("json"));
  for (const path of paths) {
    if (path === "eslint.config.mjs") continue;
    mkdirSync(join(cwd, dirname(path)), { recursive: true });
    writeFileSync(join(cwd, path), "// fixture\n");
  }
  return { cwd, require, ESLint };
}

const baseline = await load("baseline");
const direct = await load("direct");
writeFileSync(join(baseline.cwd, "eslint.config.mjs"), extract("js"));
const canonical = new baseline.ESLint({ cwd: baseline.cwd });
const base = {};
for (const file of paths) {
  const effective = await canonical.calculateConfigForFile(file);
  base[file] = effective ? { sourceType: effective.languageOptions.sourceType, rules: sorted(effective.rules) } : null;
}

// These are investigated mappings, not equivalence claims. Preserve the baseline settings and
// severities to show exactly which requirements lack a rule or differ in the behavioral probes.
const alternatives = {
  "display-name": ["no-missing-component-display-name", "no-missing-context-display-name"],
  "jsx-key": ["no-missing-key", "no-duplicate-key", "no-implicit-key"],
  "jsx-no-comment-textnodes": ["jsx-no-comment-textnodes"],
  "no-children-prop": ["jsx-no-children-prop"],
  "no-danger-with-children": ["dom-no-dangerously-set-innerhtml-with-children"],
  "no-direct-mutation-state": ["no-direct-mutation-state"],
  "no-find-dom-node": ["dom-no-find-dom-node"],
  "no-render-return-value": ["dom-no-render-return-value"],
};
const constructors = `
import next from '@next/eslint-plugin-next';
import hooks from 'eslint-plugin-react-hooks';
import typescript from 'typescript-eslint';
import importer from 'eslint-plugin-import-x';
import a11y from 'eslint-plugin-jsx-a11y-x';
import react from '@eslint-react/eslint-plugin';
import features from 'eslint-plugin-react-features';
import ternaus from '@ternaus/eslint-plugin-react';
import { globalIgnores } from 'eslint/config';
import prettier from 'eslint-config-prettier/flat';
const plugins = { '@next/next': next, 'react-hooks': hooks, '@typescript-eslint': typescript.plugin,
  import: importer, 'jsx-a11y': a11y, '@eslint-react': react, 'react-features': features, ternaus };
`;
writeFileSync(join(direct.cwd, "eslint.config.mjs"), constructors + "\nexport { plugins };\nexport default [];\n");
const { plugins } = await import(join(direct.cwd, "eslint.config.mjs"));
const installedRules = new Map(Object.entries(plugins).map(([key, value]) => [key, new Set(Object.keys(value.rules))]));
const configs = [];
const missing = {};
const rewrites = {};
for (const [file, effective] of Object.entries(base)) {
  if (effective === null) continue;
  const rules = {};
  missing[file] = {};
  for (const [key, value] of Object.entries(effective.rules)) {
    const slash = key.lastIndexOf("/");
    const namespace = key.slice(0, slash);
    const name = key.slice(slash + 1);
    const options = Array.isArray(value) ? value : [value];
    if (slash === -1 || options[0] === 0 || installedRules.get(namespace)?.has(name)) {
      rules[key] = options;
    } else if (namespace === "react") {
      const candidates = ["react-features", "ternaus"].filter((alias) => installedRules.get(alias).has(name));
      const mapped = candidates.length ? [`${candidates[0]}/${name}`] : (alternatives[name] ?? [])
        .filter((alternative) => installedRules.get("@eslint-react").has(alternative))
        .map((alternative) => `@eslint-react/${alternative}`);
      if (mapped.length) {
        rewrites[key] = mapped;
        for (const rule of mapped) rules[rule] = options;
      } else {
        missing[file][key] = options;
      }
    } else {
      missing[file][key] = options;
    }
  }
  const typed = /\.[cm]?tsx?$/u.test(file);
  configs.push(`{ files: [${JSON.stringify(file)}], plugins, languageOptions: {
    sourceType: ${JSON.stringify(effective.sourceType)}, globals: ${JSON.stringify((await canonical.calculateConfigForFile(file)).languageOptions.globals ?? {})},
    ${typed ? "parser: typescript.parser, parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname }," :
      'parserOptions: { ecmaFeatures: { jsx: true } },'}
  }, settings: { react: { version: "detect" } }, rules: ${JSON.stringify(rules)} }`);
}
const candidate = constructors + `\nexport default [${configs.join(",\n")}, prettier,
  globalIgnores([".next/**", "out/**", "build/**", "coverage/**", "next-env.d.ts"])];\n`;
writeFileSync(join(direct.cwd, "eslint.config.mjs"), candidate);
const compared = new direct.ESLint({ cwd: direct.cwd });
for (const [arm, target] of [["baseline", baseline], ["direct", direct]]) {
  const declared = JSON.parse(readFileSync(join(target.cwd, "package.json"), "utf8")).devDependencies;
  const names = new Set([...Object.keys(declared), "typescript-eslint", "eslint-plugin-react-hooks", "@next/eslint-plugin-next"]);
  if (arm === "baseline") {
    for (const name of ["eslint-plugin-import", "eslint-plugin-react", "eslint-plugin-jsx-a11y", "eslint-import-resolver-typescript", "eslint-import-resolver-node"]) names.add(name);
  }
  const packages = [...names].sort().map((name) => {
    const { version, peerDependencies } = manifest(target.cwd, name);
    return [name, { version, peerDependencies }];
  });
  emit({ arm, declared, effective_packages: Object.fromEntries(packages),
    bun: Bun.version, node: spawnSync("node", ["--version"], { encoding: "utf8" }).stdout.trim(),
    frozen_lock_sha256: digest(readFileSync(join(target.cwd, "bun.lock"))),
    config_sha256: digest(readFileSync(join(target.cwd, "eslint.config.mjs"))),
    strict_npm_resolution: existsSync(join(target.cwd, "npm-peer.log")),
    installed_graph_problems: JSON.parse(readFileSync(join(target.cwd, "npm-tree.json"), "utf8")).problems ?? [] });
}

const profiles = new Map();
for (const file of paths) {
  const effective = await compared.calculateConfigForFile(file);
  const difference = sorted({ baseline: base[file], direct: effective ? {
    sourceType: effective.languageOptions.sourceType, rules: sorted(effective.rules),
  } : null, missing: missing[file] ?? {} });
  const key = JSON.stringify(difference);
  if (!profiles.has(key)) profiles.set(key, []);
  profiles.get(key).push(file);
}
for (const [profile, files] of profiles) emit({ files, ...JSON.parse(profile) });
emit({ experimental_rule_mappings: sorted(rewrites), candidate_configuration_purpose: "parity probe only" });
for (const [name, [file, content]] of Object.entries(probes)) {
  const results = {};
  for (const [arm, cwd] of [["baseline", baseline.cwd], ["direct", direct.cwd]]) {
    const process = spawnSync("bun", ["--bun", "node_modules/eslint/bin/eslint.js",
      "--stdin", "--stdin-filename", file, "--format", "json"], { cwd, input: content, encoding: "utf8" });
    if (!process.stdout) throw new Error(`${arm} ${name}: ${process.stderr.replaceAll(fixture, "<fixture>")}`);
    const [result] = JSON.parse(process.stdout);
    results[arm] = { exit: process.status, findings: result.messages.map(({ ruleId, severity, message }) => ({ ruleId, severity, message })) };
  }
  emit({ probe: name, file, source_sha256: digest(content), ...results });
}
