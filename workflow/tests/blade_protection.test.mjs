import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { restoreBladePixels } from "../../gui/generatePaletteSheet.mjs";
import { findBladeProtection } from "../../gui/ui/character_animation/palette/bladeProtection.mjs";
import { convertSheetFrames, selectFrameMask } from "../../gui/ui/character_animation/palette/composeSpriteSheet.mjs";

const resolveGui = createRequire(new URL("../../gui/package.json", import.meta.url)).resolve;
const { encode } = await import(pathToFileURL(resolveGui("fast-png")));

const width = 32, height = 32;
const data = new Uint8Array(width * height * 4).fill(255);
for (let x = 4; x < 28; x++) {
  for (const [i, color] of [230, 255, 100, 60, 228].entries()) {
    const j = ((8 + i) * width + x) * 4;
    data.fill(color, j, j + 3);
  }
}
const tip = 8 * width + 10;

test("칼등과 날 사이의 흰색만 보호하고 바깥 테두리와 투명 영역을 제외한다", () => {
  const mask = findBladeProtection(data, width, width, height);
  assert.deepEqual([-1, 0, 1, 2, 3, 4].map(i => mask[tip + i * width]), [0, 1, 1, 1, 1, 0]);
  const cut = data.slice();
  cut[(tip + width) * 4 + 3] = 0;
  assert.equal(findBladeProtection(cut, width, width, height)[tip + width], 0);
  assert.equal(findBladeProtection(data, width, 4, height).some(Boolean), false);
  assert.equal(findBladeProtection(data, width, width, 8)[tip], 0);
});

test("편집기에서 검날 보호 선택 시 배경색과 같은 반사광을 유지한다", async () => {
  const canvas = {width,height,getContext:()=>({getImageData:()=>({data})})};
  for (const protectBlade of [false, true]) {
    const sheet = await convertSheetFrames(canvas, {
      columnCountValue:1,rowCountValue:1,colorHexValues:["FFFFFF","333333"],
      restoreStrengthPercent:0,removeIsolatedPixels:true,protectBlade,
    },()=>{},new AbortController().signal);
    const mask = selectFrameMask(sheet.frameIndexList[0],sheet,{FFFFFF:"background"},"connected",sheet.bladeGuards[0]);
    assert.equal(mask[tip + width], Number(!protectBlade));
    assert.equal(mask[0],1);
  }
});

test("배치 합성은 원본 RGB와 RGBA를 지원하고 입력을 변경하지 않는다", () => {
  const before = {width,height,data:new Uint8ClampedArray(data.length)};
  for (const channels of [3,4]) {
    const source = encode({width,height,channels,depth:8,data:channels===4?data:data.filter((_,i)=>i%4!==3)});
    const result = restoreBladePixels(source,before,1,1);
    assert.deepEqual([...result.data.slice(tip*4,tip*4+4)],[230,230,230,255]);
    assert.equal(result.data[3],0);
    assert.equal(before.data[tip*4+3],0);
  }
});
