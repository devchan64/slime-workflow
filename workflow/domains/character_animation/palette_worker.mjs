import {createHash} from "node:crypto";
import {cleanResult} from "./palette_fringe.mjs";
// 게이트웨이에서 검증한 작업 하나를 처리한다. 파일 경로와 실행 인자는 입력받지 않는다.
import {readFileSync} from "node:fs";
import {resizePaletteSheet,extractSpritePalette} from "../../../gui/ui/character_animation/palette/resizePaletteSheet.mjs";
import {parseSpritePalette} from "../../../gui/ui/character_animation/palette/processSpritePalette.mjs";

try {
  const inputPixelBuffer = readFileSync(0);
  const headerByteCount = inputPixelBuffer.indexOf(10);
  const {width,height,settings} = JSON.parse(inputPixelBuffer.toString("utf8",0,headerByteCount));
  const sourceImageData = {width,height,data:inputPixelBuffer.subarray(headerByteCount+1)};
  if (sourceImageData.data.length !== width*height*4) throw Error("원본 픽셀 크기 오류");
  if (settings.fringe) {
    const {output, verification} = cleanResult(sourceImageData, settings);
    const pixelDigest = createHash("sha256").update(output).digest("hex");
    process.stdout.write(JSON.stringify({verification, pixelDigest})+"\n");
    process.stdout.write(output);
  } else {
    const sourceColorValues = settings.sourcePalette
      ? parseSpritePalette(settings.sourcePalette.join(" "))
      : await extractSpritePalette(sourceImageData.data);
    const outputSheetData = await resizePaletteSheet(sourceImageData,settings,sourceColorValues);
    process.stdout.write(JSON.stringify({palette:outputSheetData.colorHexValues,sourcePalette:sourceColorValues})+"\n");
    process.stdout.write(Buffer.from(outputSheetData.data.buffer));
  }
} catch (workerErrorValue) {
  process.stderr.write(workerErrorValue.message);
  process.exitCode = 1;
}
