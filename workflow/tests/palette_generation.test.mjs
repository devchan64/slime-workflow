import test from "node:test";
import assert from "node:assert/strict";
import childProcess from "node:child_process";
import { readFileSync } from "node:fs";
import { createRequire, syncBuiltinESMExports } from "node:module";
import { pathToFileURL } from "node:url";
import { generatePaletteSheet } from "../../gui/generatePaletteSheet.mjs";

const resolveGui = createRequire(new URL("../../gui/package.json", import.meta.url)).resolve;
const { encode, decode } = await import(pathToFileURL(resolveGui("fast-png")));

test("팔레트 생성이 보정 완료 후 최종 픽셀을 한 번 저장하고 보정 실패 시 저장하지 않는다", async (t) => {
  const saved = [];
  const command = t.mock.method(childProcess, "execFileSync", (_, args) => {
    assert.equal(args[3], "palette-save");
    saved.push(JSON.parse(readFileSync(args.at(-1), "utf8")));
    return JSON.stringify({ id: "test-history" });
  });
  syncBuiltinESMExports();
  t.after(() => {
    command.mock.restore();
    syncBuiltinESMExports();
  });
  const before = { width: 32, height: 32, data: new Uint8Array(32 * 32 * 4).fill(255) };
  const input = {
    before, sourcePng: encode({ ...before, channels: 4, depth: 8 }),
    columns: 1, rows: 1, width: 16, height: 16, name: "검날",
    sourcePalette: ["ffffff", "112233"], optimize: false, cleanup: false,
  };
  const center = (8 * 16 + 8) * 4;
  const color = [17, 34, 51, 255];
  const result = await generatePaletteSheet({
    ...input,
    async refinePixels(data) {
      await Promise.resolve();
      data.set(color, center);
    },
  });
  assert.equal(result.historyId, "test-history");
  const stored = decode(Buffer.from(saved[0].result, "base64")).data;
  assert.deepEqual([...stored.slice(center, center + 4)], color);
  assert.deepEqual([...stored], [...result.data]);
  await assert.rejects(generatePaletteSheet({
    ...input, refinePixels() { throw Error("보정 실패"); },
  }), /보정 실패/);
  assert.equal(saved.length, 1);
});
