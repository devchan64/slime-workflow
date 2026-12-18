// 로컬 배치에서 PNG와 GIF를 내보내기 전에 편집기와 같은 이력에 등록한다.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { encode } from "fast-png";
import {
  resizePaletteSheet,
  extractSpritePalette,
} from "./ui/character_animation/palette/resizePaletteSheet.mjs";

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
}) {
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
