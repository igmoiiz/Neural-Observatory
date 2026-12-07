// Generate TypeScript types from the committed NO-IR JSON Schema (ADR 0004).
//
//   npm run generate -w @neural-observatory/frontend-types           # rewrite src/no-ir.ts
//   npm run check -w @neural-observatory/frontend-types              # fail if src/no-ir.ts is stale
//
// The schema file is the input; it is never modified. Pydantic adds a `title`
// to every property, which makes the generator emit one alias type per field,
// so property titles are stripped from an in-memory copy before generating.
import { readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { compile } from "json-schema-to-typescript";

const here = dirname(fileURLToPath(import.meta.url));
const SCHEMA_VERSION = "0.1.0";
const schemaPath = resolve(here, `../../no-ir/schema/no-ir-${SCHEMA_VERSION}.schema.json`);
const outPath = resolve(here, "../src/no-ir.ts");

function stripPropertyTitles(node) {
  if (Array.isArray(node)) return node.map(stripPropertyTitles);
  if (node === null || typeof node !== "object") return node;
  const out = {};
  for (const [key, value] of Object.entries(node)) {
    if (key === "properties") {
      out.properties = Object.fromEntries(
        Object.entries(value).map(([name, prop]) => {
          const { title: _title, ...rest } = prop;
          return [name, stripPropertyTitles(rest)];
        }),
      );
    } else {
      out[key] = stripPropertyTitles(value);
    }
  }
  return out;
}

async function render() {
  const schema = stripPropertyTitles(JSON.parse(await readFile(schemaPath, "utf8")));
  schema.title = "ArchitectureGraph";
  const banner = [
    "/* eslint-disable */",
    "/**",
    ` * GENERATED from packages/no-ir/schema/no-ir-${SCHEMA_VERSION}.schema.json`,
    " * by json-schema-to-typescript (pinned in package.json). Do not edit by hand:",
    " * run `npm run generate -w @neural-observatory/frontend-types`.",
    " *",
    " * Fields with a schema default are optional here because the schema is exported",
    " * in validation mode. Cross-field validators exist only in Python (ADR 0004).",
    " */",
  ].join("\n");
  const ts = await compile(schema, "ArchitectureGraph", {
    bannerComment: banner,
    additionalProperties: false,
    unknownAny: true,
    strictIndexSignatures: true,
    declareExternallyReferenced: true,
    format: true,
    style: { endOfLine: "lf", printWidth: 100, singleQuote: false, semi: true },
  });
  return `${ts.replace(/\r\n/g, "\n").trimEnd()}\n\nexport const NO_IR_SCHEMA_VERSION = "${SCHEMA_VERSION}";\n`;
}

const text = await render();
if (process.argv.includes("--check")) {
  let current = "";
  try {
    current = await readFile(outPath, "utf8");
  } catch {
    // missing file counts as drift
  }
  if (current.replace(/\r\n/g, "\n") !== text) {
    console.error(`${outPath} is out of date. Run: npm run generate -w @neural-observatory/frontend-types`);
    process.exit(1);
  }
  console.log("frontend-types are up to date");
} else {
  await writeFile(outPath, text, "utf8");
  console.log(`wrote ${outPath}`);
}
