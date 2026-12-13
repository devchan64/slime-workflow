import assert from "node:assert/strict";
import test from "node:test";
import {numberInputWidth} from "../../gui/numberInputWidth.mjs";

test("sizes the number separately from units and controls", () => {
  assert.equal(numberInputWidth(1, 10, 1), "2ch");
  assert.equal(numberInputWidth(0, 16, 0.01, 2), "5ch");
  assert.equal(numberInputWidth(-4, 4, 0.1), "4ch");
  assert.equal(numberInputWidth(-4, 4, 0.05), "5ch");
  assert.equal(numberInputWidth(-4, 4, 0.1, undefined, "-0.375"), "6ch");
  assert.equal(numberInputWidth(-2048, 2048, 1), "5ch");
  assert.equal(numberInputWidth(0, 1, 1e-7), "9ch");
  assert.equal(numberInputWidth(0, 1, 1, 2), "4ch");
});
