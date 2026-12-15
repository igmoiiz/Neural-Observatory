import type { Discovery, DiscoveryReport } from "./api-types";
import { argumentTemplate, modelChoices, parseArguments, parseShape } from "./inspection";

function found(kind: string, name: string, path: string, details: Record<string, unknown> = {}): Discovery {
  return { kind, name, source: { path, line_start: 1 }, classification: "direct", details };
}

const model = found("model_class", "LM", "lm.py", {
  init_parameters: [
    { name: "config", annotation: "configs.LMConfig" },
    { name: "depth", annotation: "int" },
  ],
});

function report(...discoveries: Discovery[]): DiscoveryReport {
  return {
    scanned_at: "2026-12-12T00:00:00Z",
    executed_code: false,
    summary: { file_count: 1, truncated: false },
    frameworks: [],
    discoveries,
    notes: [],
  };
}

describe("argumentTemplate", () => {
  const config = found("config_class", "LMConfig", "configs.py");

  it("constructs a config class the scan found and leaves unknown values out", () => {
    expect(argumentTemplate(report(model, config), model)).toEqual({
      config: { $construct: { source_path: "configs.py", class_name: "LMConfig", arguments: {} } },
    });
  });

  it("fills the config class from the chosen file section", () => {
    const template = argumentTemplate(report(model, config), model, { file: "c.yaml", key: "model" });
    expect(template).toMatchObject({ config: { $construct: { arguments: { $config: { file: "c.yaml", key: "model" } } } } });
  });

  it("does not guess between two config classes with the same name", () => {
    const other = found("config_class", "LMConfig", "other.py");
    expect(argumentTemplate(report(model, config, other), model)).toEqual({});
  });

  it("uses the file as plain keyword arguments when there is no config class", () => {
    expect(argumentTemplate(report(model), model, { file: "c.yaml", key: "" })).toEqual({ $config: { file: "c.yaml" } });
  });
});

it("lists top-level models first and test code last", () => {
  const block = found("model_class", "Block", "b.py", { used_as_submodule: true });
  const dummy = found("model_class", "Dummy", "tests/t.py", { in_tests: true });
  expect(modelChoices(report(dummy, block, model)).map((m) => m.discovery.name)).toEqual(["LM", "Block", "Dummy"]);
});

it.each([
  ["1, 16", [1, 16]],
  ["1x3x8x8", [1, 3, 8, 8]],
  ["0, 4", null],
  ["1.5", null],
  ["batch, 4", null],
])("parses shape %s", (text, expected) => {
  expect(parseShape(text)).toEqual(expected);
});

it("accepts only JSON objects as arguments", () => {
  expect(parseArguments('{"a": 1}')).toEqual({ a: 1 });
  expect(parseArguments("[1]")).toBeNull();
  expect(parseArguments("{")).toBeNull();
});
