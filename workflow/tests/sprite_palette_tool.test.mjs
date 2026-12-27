import { nextPaletteZoom } from "../../gui/ui/character_animation/palette/paletteZoom.mjs";
import test from "node:test";
import assert from "node:assert/strict";
import {
  classifyFootShadows,
  mergeFootShadowMask,
} from "../../gui/ui/character_animation/palette/footShadowIndices.mjs";
import {
  extractSpritePalette,
  resizePaletteSheet,
  cleanReducedPixels,
  validateResizeLayout,
} from "../../gui/ui/character_animation/palette/resizePaletteSheet.mjs";
import { correctHairOutline } from "../../gui/ui/character_animation/palette/correctHairOutline.mjs";
import {
  defaultMaskSettings,
  findOutlineSpecks,
} from "../../gui/ui/character_animation/palette/cleanSpriteOutline.mjs";
import {
  parseSpritePalette,
  expandBackgroundRoles,
  buildPaletteLookup,
  indexSpritePixels,
  cleanSpritePixels,
} from "../../gui/ui/character_animation/palette/processSpritePalette.mjs";
import {
  resolveEyeProtection,
  selectFrameMask,
  renderPaletteFrame,
  validateFrameLayout,
  convertSheetFrames,
} from "../../gui/ui/character_animation/palette/composeSpriteSheet.mjs";
import {
  selectWandPixels,
  eraseMaskSegment,
  combineWandSelections,
  resolveWandCombineMode,
  packSelectionBits,
  applyManualCorrections,
} from "../../gui/ui/character_animation/palette/spriteWandSelection.mjs";
import { restorationPassShaders } from "../../gui/ui/character_animation/palette/restoreSpriteFrame.mjs";
import { defaultSpritePalette } from "../../gui/ui/character_animation/palette/defaultSpritePalette.mjs";

const testColorPalette = parseSpritePalette("FFFFFF #eeeeee 111111");
const testPaletteLookup = buildPaletteLookup(testColorPalette);
const testSheetOptions = { frameWidthPixels: 3, colorHexValues: testColorPalette };
const testColorRoles = { FFFFFF: "background", EEEEEE: "shadow" };
const initialWandSettings = {
  seedPixelIndex: 0,
  requireAdjacentPixels: true,
  colorToleranceValue: 0,
  includeDiagonalPixels: false,
  expansionLevelCount: 0,
};
test("시트와 팔레트를 검증하고 CNN-S 네 패스를 준비한다", () => {
  assert.equal(parseSpritePalette(defaultSpritePalette).length, 64);
  assert.throws(() => parseSpritePalette("#000000 000000"));
  assert.throws(() => parseSpritePalette("zzzzzz"));
  assert.throws(() => validateFrameLayout({ width: 11, height: 5 }, 3, 2));
  assert.deepEqual(validateFrameLayout({ width: 1536, height: 1536 }, 3, 2), {
    frameWidthPixels: 512,
    frameHeightPixels: 768,
  });
  assert.equal(restorationPassShaders.length, 4);
  for (const currentPassShader of restorationPassShaders)
    assert.doesNotMatch(currentPassShader, /_texOff|MAIN_tex/);
});
test("원본 투명도와 선명화 비율을 유지하고 고립점만 정리한다", () => {
  const testImagePixels = Uint8Array.of(255, 255, 255, 255, 17, 17, 17, 0);
  assert.deepEqual([...indexSpritePixels(testImagePixels, new Uint8Array(8), 0, testPaletteLookup)], [1, 0]);
  assert.deepEqual(
    [...indexSpritePixels(testImagePixels, new Uint8Array(8), 100, testPaletteLookup)],
    [3, 0],
  );
  const testPixelIndices = Uint8Array.of(1, 1, 1, 1, 2, 1, 1, 1, 1);
  assert.equal(cleanSpritePixels(testPixelIndices, 3, testPaletteLookup.colorDistanceTable)[4], 1);
  testPixelIndices[0] = testPixelIndices[8] = 2;
  assert.equal(cleanSpritePixels(testPixelIndices, 3, testPaletteLookup.colorDistanceTable)[4], 2);
});
test("경계와 연결되지 않은 배경, 그림자, 행 넘김을 구분한다", () => {
  const testPixelIndices = Uint8Array.of(3, 3, 1, 2, 3, 2, 3, 3, 3);
  assert.deepEqual(
    [...selectFrameMask(testPixelIndices, testSheetOptions, testColorRoles, "connected")],
    [0, 0, 1, 0, 0, 1, 0, 0, 0],
  );
  assert.equal(selectFrameMask(testPixelIndices, testSheetOptions, testColorRoles, "all")[3], 1);
  assert.equal(selectFrameMask(testPixelIndices, testSheetOptions, testColorRoles, "white")[5], 0);
  assert.equal(
    selectFrameMask(Uint8Array.of(3, 3, 3, 3, 1, 3, 3, 3, 3), testSheetOptions, testColorRoles, "border")[4],
    0,
  );
});
test("외곽 흰색은 지우고 얼굴 안쪽 흰 점은 자동 선택과 완드에서 보호한다", () => {
  const frameColorIndices = new Uint8Array(100).fill(3);
  frameColorIndices[40] = frameColorIndices[41] = frameColorIndices[45] = 1;
  const faceSheetSettings = {
    ...testSheetOptions,
    frameWidthPixels: 10,
    frameFaceBounds: [[0, 0, 10]],
    frameIndexList: [frameColorIndices],
  };
  const protectedPixelMask = resolveEyeProtection(faceSheetSettings, 0, testColorRoles);
  const backgroundPixelMask = selectFrameMask(
    frameColorIndices,
    faceSheetSettings,
    testColorRoles,
    "connected",
    protectedPixelMask,
  );
  assert.equal(backgroundPixelMask[41], 1);
  assert.equal(backgroundPixelMask[45], 0);
  assert.equal(selectFrameMask(frameColorIndices, faceSheetSettings, testColorRoles, "connected")[45], 1);
  assert.equal(
    selectWandPixels(
      frameColorIndices,
      10,
      testPaletteLookup.colorDistanceTable,
      { ...initialWandSettings, seedPixelIndex: 40, requireAdjacentPixels: false },
      protectedPixelMask,
    )[45],
    0,
  );
});
test("완드 허용치, 대각선, 확장 한 겹, 색상 전체 선택", () => {
  const frameColorIndices = Uint8Array.of(1, 2, 3, 3, 1, 3, 3, 3, 1);
  const selectTestRegion = (settingOverrides) => [
    ...selectWandPixels(frameColorIndices, 3, testPaletteLookup.colorDistanceTable, {
      ...initialWandSettings,
      ...settingOverrides,
    }),
  ];
  assert.deepEqual(selectTestRegion({}), [1, 0, 0, 0, 0, 0, 0, 0, 0]);
  assert.deepEqual(selectTestRegion({ includeDiagonalPixels: true }), [1, 0, 0, 0, 1, 0, 0, 0, 1]);
  assert.deepEqual(selectTestRegion({ requireAdjacentPixels: false }), [1, 0, 0, 0, 1, 0, 0, 0, 1]);
  assert.deepEqual(selectTestRegion({ expansionLevelCount: 1 }), [1, 1, 0, 1, 0, 0, 0, 0, 0]);
  assert.deepEqual(selectTestRegion({ colorToleranceValue: 10 }), [1, 1, 0, 0, 1, 0, 0, 0, 0]);
});
test("선택 조합 및 수동 복원이 투명 PNG, 마스크와 컬러키에 일치한다", () => {
  const firstSelectionMask = Uint8Array.of(1, 1, 0),
    secondSelectionMask = Uint8Array.of(0, 1, 1);
  assert.deepEqual([...combineWandSelections(firstSelectionMask, secondSelectionMask, "add")], [1, 1, 1]);
  assert.deepEqual(
    [...combineWandSelections(firstSelectionMask, secondSelectionMask, "subtract")],
    [1, 0, 0],
  );
  assert.deepEqual(
    [...combineWandSelections(firstSelectionMask, secondSelectionMask, "intersect")],
    [0, 1, 0],
  );
  const testPixelIndices = Uint8Array.of(1, 2, 0);
  const correctedPixelMask = applyManualCorrections(Uint8Array.of(1, 1, 1), testPixelIndices, [
    { packedSelectionBits: packSelectionBits(secondSelectionMask), removeSelectedPixels: false },
  ]);
  assert.deepEqual([...correctedPixelMask], [1, 0, 1]);
  const renderTestView = (selectedViewName) => [
    ...renderPaletteFrame(testPixelIndices, correctedPixelMask, testColorPalette, selectedViewName, "00FF00"),
  ];
  assert.deepEqual(renderTestView("transparent"), [0, 0, 0, 0, 238, 238, 238, 255, 0, 0, 0, 0]);
  assert.deepEqual(renderTestView("mask"), [0, 0, 0, 255, 255, 255, 255, 255, 0, 0, 0, 255]);
  assert.deepEqual(renderTestView("key").slice(0, 4), [0, 255, 0, 255]);
});

test("외곽 밝은 점은 크기 제한과 눈 보호, 유지 색상, 수동 복원을 따른다", () => {
  const frameColorIndices = Uint8Array.from([
    0, 0, 0, 0, 0, 0, 0, 2, 2, 0, 0, 3, 3, 0, 0, 0, 0, 0, 3, 0, 0, 3, 0, 2, 0, 0, 0, 2,
  ]);
  const backgroundPixelMask = frameColorIndices.map((colorIndexValue) => Number(!colorIndexValue));
  const protectedPixelMask = new Uint8Array(frameColorIndices.length);
  protectedPixelMask[23] = 1;
  function findTestSpecks(maximumIslandSize, paletteColorRoles) {
    return findOutlineSpecks(
      frameColorIndices,
      7,
      testColorPalette,
      backgroundPixelMask,
      protectedPixelMask,
      maximumIslandSize,
      false,
      paletteColorRoles,
    );
  }
  assert.equal(findTestSpecks(0).some(Boolean), false);
  assert.equal(
    findTestSpecks(1).reduce((total, value) => total + value),
    1,
  );
  assert.equal(findTestSpecks(2, { EEEEEE: "keep" }).some(Boolean), false);
  const removedPixelMask = findTestSpecks(2);
  assert.deepEqual(
    [...removedPixelMask.keys()].filter((index) => removedPixelMask[index]),
    [7, 8, 27],
  );
  applyManualCorrections(removedPixelMask, frameColorIndices, [
    { packedSelectionBits: packSelectionBits(removedPixelMask), removeSelectedPixels: false },
  ]);
  assert.equal(removedPixelMask.some(Boolean), false);
});

test("내부 구멍과 대각선 연결은 보존하고 밝은 돌기는 옵션으로 제거한다", () => {
  const frameColorIndices = new Uint8Array(9 * 9);
  for (let rowIndex = 2; rowIndex <= 6; rowIndex++)
    for (let columnIndex = 2; columnIndex <= 6; columnIndex++)
      if ([2, 6].includes(rowIndex) || [2, 6].includes(columnIndex))
        frameColorIndices[rowIndex * 9 + columnIndex] = 3;
  frameColorIndices[10] = frameColorIndices[40] = 2;
  const backgroundPixelMask = frameColorIndices.map((colorIndexValue) => Number(!colorIndexValue));
  for (const trimBrightTips of [false, true]) {
    const removedPixelMask = findOutlineSpecks(
      frameColorIndices,
      9,
      testColorPalette,
      backgroundPixelMask,
      null,
      4,
      trimBrightTips,
    );
    assert.equal(removedPixelMask[10], Number(trimBrightTips));
    assert.equal(removedPixelMask[40], 0);
  }
});

test("전체 유사색은 분리된 영역에도 적용하고 눈과 유지 색을 보호한다", () => {
  const colorHexValues = parseSpritePalette("FFFFFF F0F0F0 E0E0E0 F8F8F8 111111");
  const convertedSheetData = { colorHexValues, frameWidthPixels: 7, ...buildPaletteLookup(colorHexValues) };
  const originalColorRoles = { FFFFFF: "background", F8F8F8: "keep" };
  const effectiveColorRoles = expandBackgroundRoles(convertedSheetData, originalColorRoles, 6);
  assert.deepEqual(effectiveColorRoles, { ...originalColorRoles, F0F0F0: "background" });
  assert.deepEqual(expandBackgroundRoles(convertedSheetData, originalColorRoles, 0), originalColorRoles);
  const frameColorIndices = Uint8Array.of(1, 5, 2, 5, 2, 4, 3);
  const protectedPixelMask = Uint8Array.of(0, 0, 0, 0, 1, 0, 0);
  assert.deepEqual(
    [
      ...selectFrameMask(
        frameColorIndices,
        convertedSheetData,
        effectiveColorRoles,
        "connected",
        protectedPixelMask,
      ),
    ],
    [1, 0, 1, 0, 0, 0, 0],
  );
});

test("지우개는 빠른 드래그도 이어서 복원하며 행 경계와 원본 투명을 보존한다", () => {
  const strokePixelMask = new Uint8Array(15);
  eraseMaskSegment(strokePixelMask, 5, [0, 1], [4, 1], 0);
  eraseMaskSegment(strokePixelMask, 5, [0, 1], [0, 1], 1);
  assert.deepEqual([...strokePixelMask], [1, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0]);
  const frameColorIndices = new Uint8Array(15).fill(1);
  frameColorIndices[7] = 0;
  const appliedEditHistory = [
    { packedSelectionBits: packSelectionBits(strokePixelMask), removeSelectedPixels: false },
  ];
  const replayFrameHistory = (manualEditHistory) =>
    applyManualCorrections(new Uint8Array(15).fill(1), frameColorIndices, manualEditHistory);
  const restoredPixelMask = replayFrameHistory(appliedEditHistory);
  assert.deepEqual([...restoredPixelMask.slice(5, 10)], [0, 0, 1, 0, 0]);
  assert.ok(replayFrameHistory([]).every(Boolean));
  assert.deepEqual(replayFrameHistory(appliedEditHistory), restoredPixelMask);
});

test("3열 2행 시트 전체는 한 장으로 편집하고 프레임별 모드는 여섯 장으로 유지한다", async () => {
  const canvasPixelContext = {
    getImageData(leftPixelIndex, topPixelIndex, widthPixelCount, heightPixelCount) {
      return { data: new Uint8Array(widthPixelCount * heightPixelCount * 4).fill(255) };
    },
  };
  const testSheetCanvas = { width: 96, height: 64, getContext: () => canvasPixelContext };
  for (const processWholeSheet of [true, false]) {
    const convertedSheetData = await convertSheetFrames(
      testSheetCanvas,
      {
        processWholeSheet,
        columnCountValue: 3,
        rowCountValue: 2,
        colorHexValues: testColorPalette,
        restoreStrengthPercent: 0,
        removeIsolatedPixels: true,
      },
      () => {},
      new AbortController().signal,
    );
    assert.equal(convertedSheetData.frameFaceBounds.length, 6);
    assert.equal(convertedSheetData.frameIndexList.length, processWholeSheet ? 1 : 6);
    assert.equal(convertedSheetData.frameWidthPixels, processWholeSheet ? 96 : 32);
    assert.equal(convertedSheetData.frameHeightPixels, processWholeSheet ? 64 : 32);
    assert.equal(convertedSheetData.paletteUsageCounts[1], 96 * 64);
  }
});

test("통합 시트에서 두 번째 행까지 여섯 얼굴의 눈을 함께 보호한다", () => {
  const frameColorIndices = new Uint8Array(600).fill(3);
  const frameFaceBounds = Array.from({ length: 6 }, (_, cellFrameIndex) => [
    (cellFrameIndex % 3) * 10,
    Math.floor(cellFrameIndex / 3) * 10,
    10,
  ]);
  const eyePixelIndices = frameFaceBounds.map(
    ([leftPixelIndex, topPixelIndex]) => (topPixelIndex + 4) * 30 + 4 + leftPixelIndex,
  );
  for (const eyePixelIndex of eyePixelIndices) frameColorIndices[eyePixelIndex] = 1;
  const convertedSheetData = {
    processWholeSheet: true,
    frameFaceBounds,
    frameIndexList: [frameColorIndices],
    frameWidthPixels: 30,
    colorHexValues: testColorPalette,
  };
  const paletteColorRoles = { FFFFFF: "background" };
  const combinedEyeGuard = resolveEyeProtection(convertedSheetData, 0, paletteColorRoles);
  const backgroundPixelMask = selectFrameMask(
    frameColorIndices,
    convertedSheetData,
    paletteColorRoles,
    "all",
    combinedEyeGuard,
  );
  for (const eyePixelIndex of eyePixelIndices) {
    assert.equal(combinedEyeGuard[eyePixelIndex], 1);
    assert.equal(backgroundPixelMask[eyePixelIndex], 0);
  }
});

test("흰색 허용치 16은 밝은 베이지까지 포함하고 다른 배경색과 유지 지정은 보존한다", () => {
  const colorHexValues = parseSpritePalette("FFFFFF E4C8B8 DDBFAE 000000 111111");
  const convertedSheetData = { colorHexValues, ...buildPaletteLookup(colorHexValues) };
  const paletteColorRoles = { FFFFFF: "background", "000000": "background" };
  assert.deepEqual(expandBackgroundRoles(convertedSheetData, paletteColorRoles, 0, 13), paletteColorRoles);
  assert.deepEqual(expandBackgroundRoles(convertedSheetData, paletteColorRoles, 0, 16), {
    ...paletteColorRoles,
    E4C8B8: "background",
  });
  const protectedColorRoles = { ...paletteColorRoles, E4C8B8: "keep" };
  assert.deepEqual(
    expandBackgroundRoles(convertedSheetData, protectedColorRoles, 0, 16),
    protectedColorRoles,
  );
});

test("기본 외곽 허용치 13으로 외부 배경부터 기본 다섯 겹까지 제거한다", () => {
  assert.deepEqual(defaultMaskSettings, { globalTolerance: 10, outlineTolerance: 13, outlineDepth: 5 });
  const colorHexValues = parseSpritePalette("FFFFFF D6D5D5 111111");
  const convertedSheetData = { colorHexValues, ...buildPaletteLookup(colorHexValues) };
  const paletteColorRoles = { FFFFFF: "background" };
  const globalColorRoles = expandBackgroundRoles(
    convertedSheetData,
    paletteColorRoles,
    defaultMaskSettings.globalTolerance,
  );
  const outlineColorRoles = expandBackgroundRoles(
    convertedSheetData,
    paletteColorRoles,
    defaultMaskSettings.outlineTolerance,
  );
  assert.equal(globalColorRoles.D6D5D5, undefined);
  assert.equal(outlineColorRoles.D6D5D5, "background");
  const frameColorIndices = Uint8Array.from([
    3, 3, 3, 3, 3, 3, 3, 3, 3, 1, 2, 2, 2, 2, 3, 1, 2, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3,
  ]);
  const backgroundPixelMask = frameColorIndices.map((colorIndexValue) => Number(colorIndexValue === 1));
  const protectedPixelMask = new Uint8Array(frameColorIndices.length);
  function findEdgePixels(outlineDepthPixels) {
    return [
      ...findOutlineSpecks(
        frameColorIndices,
        9,
        colorHexValues,
        backgroundPixelMask,
        protectedPixelMask,
        0,
        false,
        paletteColorRoles,
        outlineColorRoles,
        outlineDepthPixels,
      ),
    ].flatMap((pixelMaskValue, framePixelIndex) => (pixelMaskValue ? [framePixelIndex] : []));
  }
  assert.deepEqual(findEdgePixels(0), []);
  assert.deepEqual(findEdgePixels(2), [10, 11]);
  assert.deepEqual(findEdgePixels(3), [10, 11, 12]);
  assert.deepEqual(findEdgePixels(defaultMaskSettings.outlineDepth), [10, 11, 12, 13]);
  frameColorIndices[14] = 2;
  frameColorIndices[15] = 2;
  backgroundPixelMask[15] = 0;
  assert.deepEqual(findEdgePixels(defaultMaskSettings.outlineDepth), [10, 11, 12, 13, 14]);
  protectedPixelMask[11] = 1;
  assert.deepEqual(findEdgePixels(3), [10]);
  paletteColorRoles.D6D5D5 = "keep";
  assert.deepEqual(findEdgePixels(3), []);
});

test("머리 외곽 보정은 다른 셀, 눈, 유지 색과 투명도를 보존한다", () => {
  const frameColorIndices = new Uint8Array(400).fill(1);
  const backgroundPixelMask = new Uint8Array(400);
  const protectedPixelMask = new Uint8Array(400);
  const convertedSheetData = {
    frameWidthPixels: 20,
    frameHeightPixels: 20,
    processWholeSheet: true,
    columnCountValue: 1,
    rowCountValue: 2,
    colorHexValues: ["442E26", "DDBFAE", "BF9E8E"],
    frameIndexList: [frameColorIndices],
    frameFaceBounds: [null, [8, 12, 7]],
  };
  backgroundPixelMask[185] = backgroundPixelMask[205] = 1;
  frameColorIndices[186] = frameColorIndices[206] = frameColorIndices[207] = 2;
  frameColorIndices[208] = 3;
  protectedPixelMask[207] = 1;
  const originalMaskCopy = backgroundPixelMask.slice();
  const { outputColorIndices, changedPixelCount } = correctHairOutline(
    convertedSheetData,
    0,
    backgroundPixelMask,
    protectedPixelMask,
    { BF9E8E: "keep" },
  );
  assert.equal(changedPixelCount, 1);
  assert.equal(outputColorIndices[206], 1);
  assert.equal(frameColorIndices[206], 2);
  assert.equal(outputColorIndices[186], 2);
  assert.equal(outputColorIndices[207], 2);
  assert.equal(outputColorIndices[208], 3);
  assert.deepEqual(backgroundPixelMask, originalMaskCopy);
  convertedSheetData.frameFaceBounds[1] = null;
  assert.equal(
    correctHairOutline(convertedSheetData, 0, backgroundPixelMask, null).outputColorIndices,
    frameColorIndices,
  );
});

test("축소는 투명색과 옆 프레임을 섞지 않고 중앙에 배치한다", async () => {
  const data = new Uint8ClampedArray(8 * 4 * 4);
  for (let rowIndex = 0; rowIndex < 4; rowIndex++)
    for (let columnIndex = 0; columnIndex < 8; columnIndex++)
      data.set(columnIndex < 4 ? [255, 0, 0, 255] : [0, 0, 255, 255], 4 * (rowIndex * 8 + columnIndex));
  data.set([0, 255, 0, 0], 0);
  const settings = { width: 4, height: 2, columns: 2, rows: 1, optimize: false, cleanup: false };
  const sourceColorValues = ["FF0000", "0000FF", "00FF00"];
  for (const optimize of [true, false])
    for (const cleanup of [true, false]) {
      const output = await resizePaletteSheet(
        { data, width: 8, height: 4 },
        { ...settings, optimize, cleanup },
        sourceColorValues,
      );
      assert.equal(output.width, 8);
      assert.equal(output.height, 2);
      assert.deepEqual([...output.data.slice(0, 8)], [0, 0, 0, 0, 255, 0, 0, 255]);
      assert.deepEqual([...output.data.slice(16, 24)], [0, 0, 0, 0, 0, 0, 255, 255]);
      if (!optimize) assert.deepEqual(output.colorHexValues, sourceColorValues);
      else assert.equal(output.colorHexValues.length, 2);
    }
});

test("축소 후 보정은 윤곽과 대비가 큰 점을 유지하고 저대비 고립점만 바꾼다", () => {
  const palette = [null, [90, 90, 90], [95, 95, 95], [200, 200, 200]];
  const pixels = Uint8Array.from([1, 1, 1, 1, 1, 1, 2, 1, 3, 1, 1, 1, 1, 1, 1]);
  const output = cleanReducedPixels(pixels, 5, palette);
  assert.equal(output[6], 1);
  assert.equal(output[8], 3);
  assert.equal(pixels[6], 2);
  pixels[5] = 0;
  assert.equal(cleanReducedPixels(pixels, 5, palette)[6], 2);
});

test("목표 크기와 출력 시트 한도를 확인하고 원본을 확대하지 않는다", () => {
  const settings = { columns: 3, rows: 2, width: 256, height: 256 };
  assert.equal(validateResizeLayout(1536, 1536, settings).samplingScaleValue, 3);
  for (const width of [0, 1.5, 8192, NaN])
    assert.throws(() => validateResizeLayout(1536, 1536, { ...settings, width }));
  assert.throws(() => validateResizeLayout(1536, 1536, { ...settings, width: 1024, height: 1024 }));
});

test("발바닥 그림자는 각 칸 하단의 흰 배경에서만 네 방향으로 연결된다", () => {
  const frameWidthPixels = 12,
    cellHeightPixels = 20;
  const framePixelBytes = new Uint8ClampedArray(frameWidthPixels * cellHeightPixels * 2 * 4);
  const fillTestPixel = (column, row, gray) =>
    framePixelBytes.set([gray, gray, gray, 255], (row * frameWidthPixels + column) * 4);
  fillTestPixel(0, 18, 255);
  fillTestPixel(1, 18, 170);
  fillTestPixel(2, 18, 80);
  fillTestPixel(2, 17, 80);
  fillTestPixel(2, 16, 80);
  fillTestPixel(3, 18, 57);
  fillTestPixel(3, 19, 145);
  fillTestPixel(5, 19, 255);
  fillTestPixel(6, 19, 90);
  fillTestPixel(8, 17, 255);
  fillTestPixel(8, 18, 90);
  fillTestPixel(4, 39, 255);
  fillTestPixel(4, 38, 105);
  framePixelBytes.set([145, 100, 70, 255], (38 * 12 + 3) * 4);
  const tags = classifyFootShadows(framePixelBytes, frameWidthPixels, 6, cellHeightPixels);
  assert.deepEqual([...tags.slice(18 * 12, 18 * 12 + 4)], [65, 66, 67, 0]);
  assert.equal(tags[17 * 12 + 2], 67);
  for (const index of [16 * 12 + 2, 19 * 12 + 3, 19 * 12 + 6, 18 * 12 + 8, 38 * 12 + 3])
    assert.equal(tags[index], 0);
  assert.equal(tags[38 * 12 + 4], 67);
});

test("그림자 전용 인덱스는 팔레트와 독립적이며 보호와 수동 복원이 우선한다", () => {
  const colorHexValues = Array.from({ length: 255 }, (_, i) => i.toString(16).padStart(6, "0"));
  const frameColorIndices = Uint8Array.of(65, 66, 67, 255, 1);
  const sheet = {
    colorHexValues,
    frameIndexList: [frameColorIndices],
    frameShadowIndices: [Uint8Array.of(0, 66, 67, 67, 65)],
  };
  const mask = Uint8Array.of(0, 0, 0, 0, 1);
  const extra = mergeFootShadowMask(sheet, 0, mask, Uint8Array.of(0, 1, 0, 0, 0), {
    [colorHexValues[66]]: "keep",
  });
  assert.deepEqual(extra, [3]);
  assert.deepEqual([...mask], [0, 0, 0, 1, 1]);
  applyManualCorrections(mask, frameColorIndices, [
    { packedSelectionBits: packSelectionBits(Uint8Array.of(0, 0, 0, 1, 0)), removeSelectedPixels: false },
  ]);
  assert.deepEqual([...mask], [0, 0, 0, 0, 1]);
});

test("입력 팔레트는 투명색을 제외하고 원색과 순백 배경을 유지한다", async () => {
  const pixels = [10, 20, 30, 0, 255, 255, 255, 255, 1, 2, 3, 255];
  assert.deepEqual(await extractSpritePalette(Uint8ClampedArray.from(pixels)), ["FFFFFF", "010203"]);
  for (let i = 0; i < 200; i++) pixels.push(i, 200 - i, i, 255);
  const colors = await extractSpritePalette(Uint8ClampedArray.from(pixels));
  assert.ok(colors.includes("FFFFFF") && colors.length <= 64 && colors.length > 1);
  await assert.rejects(extractSpritePalette([1, 2, 3, 0]));
});

test("축소 전 공통 영역은 2px 여백과 프레임 간 이동을 유지한다", async () => {
  const data = new Uint8ClampedArray(40 * 20 * 4);
  for (let y = 8; y < 12; y++)
    for (let x = 5; x < 9; x++) for (const dx of [0, 24]) data.set([255, 0, 0, 255], 4 * (y * 40 + x + dx));
  const settings = { width: 6, height: 4, columns: 2, rows: 1, optimize: false };
  const result = await resizePaletteSheet({ data, width: 40, height: 20 }, settings, ["FF0000"]);
  assert.deepEqual(
    [...result.data.filter((_, i) => i % 4 === 3).slice(12, 24)],
    [0, 255, 255, 0, 0, 0, 0, 0, 0, 255, 255, 0],
  );
  assert.throws(() => validateResizeLayout(40, 20, { ...settings, processing: { margin: -1 } }));
});

test("이력 마스크는 기존 보정색을 유지하고 가려진 원본 색을 프레임별로 복원한다", async () => {
  const { restorePaletteHistory } =
    await import("../../gui/ui/character_animation/palette/restorePaletteHistory.mjs");
  const sheet = {
    frameWidthPixels: 2,
    frameHeightPixels: 1,
    colorHexValues: ["FFFFFF", "FF0000"],
    frameIndexList: [Uint8Array.of(1, 1), Uint8Array.of(2, 2)],
    paletteUsageCounts: new Uint32Array(3),
  };
  const data = Uint8ClampedArray.of(255, 0, 0, 255, 0, 0, 0, 0, 0, 0, 0, 0, 255, 255, 255, 255);
  restorePaletteHistory(sheet, { width: 4, height: 1, data });
  const [first, second] = sheet.frameIndexList;
  assert.deepEqual([...first], [2, 1]);
  assert.deepEqual([...second], [2, 1]);
  assert.deepEqual([...sheet.savedMasks[0]], [0, 1]);
  assert.deepEqual([...sheet.savedMasks[1]], [1, 0]);
  const mask = sheet.savedMasks[0].slice();
  applyManualCorrections(mask, first, [
    { packedSelectionBits: packSelectionBits([0, 1]), removeSelectedPixels: false },
  ]);
  assert.deepEqual(
    [...renderPaletteFrame(first, mask, sheet.colorHexValues, "transparent", "000000")],
    [255, 0, 0, 255, 255, 255, 255, 255],
  );
  assert.deepEqual([...sheet.savedMasks[0]], [0, 1]);
});

test("순백 없는 팔레트에서 흰 배경과 외곽을 구분하고 유지색과 눈을 보호한다", () => {
  const colorHexValues = parseSpritePalette("F8F4F2 D6D5D5 F7F7F7 382720");
  const convertedSheetData = { colorHexValues, ...buildPaletteLookup(colorHexValues), frameWidthPixels: 5 };
  const originalColorRoles = { FFFFFF: "background", F7F7F7: "keep" };
  const globalColorRoles = expandBackgroundRoles(convertedSheetData, originalColorRoles, 10);
  assert.deepEqual(globalColorRoles, { ...originalColorRoles, F8F4F2: "background" });
  assert.equal(expandBackgroundRoles(convertedSheetData, originalColorRoles, 13).D6D5D5, "background");
  assert.deepEqual(expandBackgroundRoles(convertedSheetData, {}, 10), {});
  assert.deepEqual(expandBackgroundRoles(convertedSheetData, originalColorRoles, 0), originalColorRoles);
  const frameColorIndices = Uint8Array.of(1, 1, 4, 3, 1);
  const protectedPixelMask = Uint8Array.of(0, 1, 0, 0, 0);
  assert.deepEqual(
    [...selectFrameMask(frameColorIndices, convertedSheetData, globalColorRoles, "connected", protectedPixelMask)],
    [1, 0, 0, 0, 1],
  );
});

test("출력 여백은 원본 테두리에 닿은 셀과 비대칭 여백에서도 사방 2px을 지킨다", async () => {
  const sourceSheetData = new Uint8ClampedArray(1024 * 1024 * 4);
  for (let sourceRowIndex = 0; sourceRowIndex < 941; sourceRowIndex++)
    for (let sourceColumnIndex = 0; sourceColumnIndex < 871; sourceColumnIndex++)
      sourceSheetData[(sourceRowIndex * 1024 + sourceColumnIndex) * 4 + 3] = 255;
  for (const sourceMarginPixels of [0, 2, 60]) {
    const resizedSheetData = await resizePaletteSheet(
      { data: sourceSheetData, width: 1024, height: 1024 },
      { width: 384, height: 384, rows: 1, columns: 1, processing: { margin: sourceMarginPixels } },
      ["000000"],
    );
    for (let outputRowIndex = 0; outputRowIndex < 384; outputRowIndex++) {
      for (let outputColumnIndex = 0; outputColumnIndex < 384; outputColumnIndex++) {
        if (Math.min(outputRowIndex, outputColumnIndex, 383 - outputRowIndex, 383 - outputColumnIndex) < 2)
          assert.equal(resizedSheetData.data[(outputRowIndex * 384 + outputColumnIndex) * 4 + 3], 0);
      }
    }
    if (sourceMarginPixels <= 2) {
      for (const outputRowIndex of [2, 381])
        assert.equal(resizedSheetData.data[(outputRowIndex * 384 + 192) * 4 + 3], 255);
    }
  }
});

test("가로가 긴 공통 영역은 모든 셀에 동일 배율과 출력 여백을 적용한다", async () => {
  const sourceSheetData = new Uint8ClampedArray(40 * 10 * 4);
  for (let sourceRowIndex = 0; sourceRowIndex < 10; sourceRowIndex++)
    for (let sourceColumnIndex = 0; sourceColumnIndex < 10; sourceColumnIndex++)
      for (const framePixelOffset of [0, 30])
        sourceSheetData[(sourceRowIndex * 40 + framePixelOffset + sourceColumnIndex) * 4 + 3] = 255;
  const resizedSheetData = await resizePaletteSheet(
    { data: sourceSheetData, width: 40, height: 10 },
    { width: 14, height: 9, columns: 2, rows: 1, optimize: true, cleanup: true }, ["000000"],
  );
  for (let outputRowIndex = 0; outputRowIndex < 9; outputRowIndex++)
    for (let outputColumnIndex = 0; outputColumnIndex < 28; outputColumnIndex++) {
      const insideFrameContent = outputRowIndex >= 2 && outputRowIndex < 7 &&
        ((outputColumnIndex >= 2 && outputColumnIndex < 7) || (outputColumnIndex >= 21 && outputColumnIndex < 26));
      assert.equal(resizedSheetData.data[(outputRowIndex * 28 + outputColumnIndex) * 4 + 3], insideFrameContent ? 255 : 0);
    }
});

test("원본 투명 인덱스와 배경 마스크가 다를 때 출력별 알파를 구분한다", () => {
  const indices = Uint8Array.of(0, 1);
  const mask = Uint8Array.of(0, 1);
  const render = (view) => [...renderPaletteFrame(indices, mask, ["123456"], view, "00FF00")];
  assert.deepEqual(render("palette"), [0, 0, 0, 0, 18, 52, 86, 255]);
  assert.deepEqual(render("transparent"), [0, 0, 0, 255, 0, 0, 0, 0]);
  assert.deepEqual(render("unknown"), [0, 0, 0, 255, 18, 52, 86, 255]);
});

test("완드 보조 키는 현재 선택에만 적용하고 미등록 결합 방식은 교집합을 유지한다", () => {
  assert.equal(resolveWandCombineMode({}, "subtract"), "subtract");
  assert.equal(resolveWandCombineMode({shiftKey: true}, "replace"), "add");
  assert.equal(resolveWandCombineMode({altKey: true}, "replace"), "subtract");
  assert.equal(resolveWandCombineMode({shiftKey: true, altKey: true}, "replace"), "intersect");
  const previous = Uint8Array.of(1, 1, 0);
  const next = Uint8Array.of(0, 1, 1);
  assert.deepEqual([...combineWandSelections(previous, next, "unknown")], [0, 1, 0]);
  assert.equal(combineWandSelections(previous, next, "replace"), next);
});

test("팔레트 화면 맞춤 배율을 기준으로 인접 단계로 이동하고 양 끝에서는 멈춘다", () => {
  assert.equal(nextPaletteZoom("in", 0.7), 1);
  assert.equal(nextPaletteZoom("out", 0.7), 0.5);
  assert.equal(nextPaletteZoom("in", 16), undefined);
  assert.equal(nextPaletteZoom("out", 0.125), undefined);
  assert.equal(nextPaletteZoom("0", 2), 0);
  assert.equal(nextPaletteZoom("4", 2), 4);
});
