import type { RunEvent } from "./api-types";
import { latestActivations, metricSeries, splitArguments } from "./training";

it.each([
  ["--config configs/debug.yaml --steps 20", ["--config", "configs/debug.yaml", "--steps", "20"]],
  ['--name "two words" x', ["--name", "two words", "x"]],
  ['--empty ""', ["--empty", ""]],
  ['say \\"hi\\"', ["say", '"hi"']],
  ["  spaced   out  ", ["spaced", "out"]],
  ["", []],
  ["; rm -rf / && echo $HOME", [";", "rm", "-rf", "/", "&&", "echo", "$HOME"]],
])("splits %j without a shell", (text, expected) => {
  expect(splitArguments(text)).toEqual(expected);
});

it("refuses an unclosed quote", () => {
  expect(splitArguments('--name "open')).toBeNull();
});

function step(n: number, metrics: Record<string, unknown>): RunEvent {
  return { sequence: n, type: "training.metrics", timestamp: "", payload: { step: n, metrics } };
}

it("keeps diverged values as gaps, not numbers", () => {
  const series = metricSeries([step(1, { loss: 2 }), step(2, { loss: "nan" }), step(3, { lr: 1 })], "loss");
  expect(series).toEqual([
    { step: 1, value: 2 },
    { step: 2, value: null, nonFinite: "nan" },
  ]);
});

it("keeps the latest activation per module in first-seen order", () => {
  const act = (n: number, path: string): RunEvent => ({
    sequence: n,
    type: "node.activation",
    timestamp: "",
    payload: { step: n, module_path: path, summary: { shape: [1], dtype: "float32", numel: 1, nan_count: 0, inf_count: 0 } },
  });
  expect(latestActivations([act(1, "a"), act(2, "b"), act(3, "a")]).map((a) => [a.module_path, a.step])).toEqual([
    ["a", 3],
    ["b", 2],
  ]);
});
