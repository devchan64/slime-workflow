// 로컬 배치에서 PNG와 GIF를 내보내기 전에 편집기와 같은 이력에 등록한다.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { decode, encode } from "fast-png";
import {
  resizePaletteSheet,
  extractSpritePalette,
} from "./ui/character_animation/palette/resizePaletteSheet.mjs";

import { bladeMaskSettings, findBladeProtection } from "./ui/character_animation/palette/bladeProtection.mjs";
import { buildPaletteLookup } from "./ui/character_animation/palette/processSpritePalette.mjs";

export function restoreBladePixels(sourcePng, before, columns, rows, sourcePalette) {
  const { width, height, data, channels, depth } = decode(sourcePng);
  if (width !== before.width || height !== before.height || depth !== 8 || ![3, 4].includes(channels))
    throw Error("검날 보호에는 축소 전 시트와 동일한 크기의 8비트 RGB 또는 RGBA 원본이 필요합니다.");
  const rgba = channels === 4 ? data : new Uint8Array(width * height * 4);
  if (channels === 3) {
    for (let i = 0, j = 0; i < data.length; i += 3, j += 4) {
      rgba[j] = data[i];
      rgba[j + 1] = data[i + 1];
      rgba[j + 2] = data[i + 2];
      rgba[j + 3] = 255;
    }
  }
  const guard = findBladeProtection(rgba, width, width / columns, height / rows);
  const output = new Uint8ClampedArray(before.data);
  const lookup = sourcePalette && buildPaletteLookup(sourcePalette);
  const colors = sourcePalette?.map(hex => Buffer.from(hex, "hex"));
  for (let i = 0; i < guard.length; i++) {
    if (!guard[i]) continue;
    const j = i * 4;
    const rgb = rgba.subarray(j, j + 3);
    output.set(lookup ? colors[lookup.selectPaletteIndex(...rgb) - 1] : rgb, j);
    output[j + 3] = 255;
  }
  return { width, height, data: output };
}

const workflowRootPath = fileURLToPath(new URL("../", import.meta.url));
function encodePaletteImage({ width, height, data }) {
  return Buffer.from(
    encode({
      width,
      height,
      data: new Uint8Array(data.buffer, data.byteOffset, data.byteLength),
      channels: 4,
      depth: 8,
    }),
  ).toString("base64");
}
// 축소 후 보정은 기존 팔레트 색으로 RGBA 버퍼를 직접 수정한다. 보정 실패 시 이력을 만들지 않는다.
export async function generatePaletteSheet({
  sourcePng,
  before,
  name,
  columns,
  rows,
  width = 256,
  height = 256,
  optimize = true,
  cleanup = true,
  sourcePalette,
  processing = {},
  refinePixels,
}) {
  if (processing.protectBlade && !processing.maskEdited) {
    before = restoreBladePixels(sourcePng, before, columns, rows, sourcePalette);
    processing = { ...processing, backgroundMask: {
      ...bladeMaskSettings, bladeInterior: "preserve", bladeSource: "original",
    }};
  }
  const settings = {
    name,
    columns,
    rows,
    width,
    height,
    optimize,
    cleanup,
    processing: { margin: 2, ...processing },
    sourcePalette: sourcePalette ?? (await extractSpritePalette(before.data)),
  };
  const result = await resizePaletteSheet(before, settings, settings.sourcePalette);
  if (refinePixels) await refinePixels(result.data, result.width, result.height);
  const payload = {
    source: Buffer.from(sourcePng).toString("base64"),
    before: encodePaletteImage(before),
    result: encodePaletteImage(result),
    settings: { ...settings, palette: result.colorHexValues },
  };
  const temporaryDirectory = mkdtempSync(join(tmpdir(), "sprite-palette-"));
  try {
    const payloadFilePath = join(temporaryDirectory, "payload.json");
    writeFileSync(payloadFilePath, JSON.stringify(payload), { mode: 0o600 });
    const pythonExecutable = join(workflowRootPath, ".venv/bin/python");
    const record = JSON.parse(
      execFileSync(
        existsSync(pythonExecutable) ? pythonExecutable : "python3",
        [
          "tools/manager.py",
          "command",
          "character-animation",
          "palette-save",
          "--payload-file",
          payloadFilePath,
        ],
        { cwd: workflowRootPath, encoding: "utf8" },
      ),
    );
    if (!record.id) throw Error("팔레트 생성 이력 ID를 확인하지 못했습니다.");
    return { ...result, historyId: record.id };
  } finally {
    rmSync(temporaryDirectory, { recursive: true, force: true });
  }
}
