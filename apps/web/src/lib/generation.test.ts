import { observedSequence, type GenerationStep } from "./generation";

const step = (call: number, length: number, ids: number[]): GenerationStep => ({
  call,
  input_shape: [1, length],
  last_input_ids: ids,
  cache_tensors: [],
  top: [],
});

it("reconstructs the sequence with a KV cache", () => {
  expect(observedSequence([step(1, 3, [5, 6, 7]), step(2, 1, [8]), step(3, 1, [9])])).toEqual([5, 6, 7, 8, 9]);
});

it("reconstructs the sequence without a cache", () => {
  expect(observedSequence([step(1, 2, [5, 6]), step(2, 3, [5, 6, 8]), step(3, 4, [5, 6, 8, 9])])).toEqual([5, 6, 8, 9]);
});

it("refuses to guess when the prompt was truncated or calls jump", () => {
  expect(observedSequence([step(1, 40, [1, 2])])).toBeNull();
  expect(observedSequence([step(1, 2, [5, 6]), step(2, 7, [1])])).toBeNull();
});
