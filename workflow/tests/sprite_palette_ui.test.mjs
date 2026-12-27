import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import test from "node:test";

const gui = new URL("../../gui/", import.meta.url);
const requireGui = createRequire(new URL("package.json", gui));

function loadPaletteComponent(name) {
  const bundle = requireGui("esbuild").buildSync({
    absWorkingDir: fileURLToPath(gui),
    entryPoints: [`ui/character_animation/palette/${name}.jsx`],
    bundle: true,
    platform: "node",
    format: "cjs",
    packages: "external",
    write: false,
    loader: { ".css": "empty" },
  });
  const mod = { exports: {} };
  new Function("require", "module", "exports", bundle.outputFiles[0].text)(requireGui, mod, mod.exports);
  return mod.exports.default;
}

test("팔레트 도구의 숫자 입력은 모두 단위와 증감 버튼을 갖춘 공통 필드다", () => {
  const markup = requireGui("react-dom/server").renderToStaticMarkup(
    requireGui("react").createElement(loadPaletteComponent("SpritePaletteTool")),
  );
  assert.equal(markup.match(/type="number"/g)?.length, 3);
  assert.equal(markup.match(/class="number-control"/g)?.length, 3);
  for (const field of ["열 1", "행 1", "축소 전 여백 1px"]) {
    for (const action of ["증가", "감소"]) {
      assert.ok(markup.includes(`aria-label="${field} ${action}"`), field);
    }
  }
  for (const targetSizeLabel of ["목표 너비", "목표 높이"]) {
    const sizeSelectMarkup = markup.match(new RegExp(`<label>${targetSizeLabel}<select>(.*?)</select></label>`))?.[1];
    assert.ok(sizeSelectMarkup, targetSizeLabel);
    const renderedSizeOptions = [...sizeSelectMarkup.matchAll(/<option value="([0-9]+)"( selected="")?>([0-9]+)px<\/option>/g)];
    assert.deepEqual(
      renderedSizeOptions.map((sizeOptionMatch) => sizeOptionMatch.slice(1)),
      ["128", "256", "384", "512"].map((frameSizePixels) => [
        frameSizePixels, frameSizePixels === "256" ? ' selected=""' : undefined, frameSizePixels,
      ]),
    );
  }
  const group = markup.match(/<span id="([^"]+)">처리 단위<\/span>/);
  assert.ok(group && markup.includes(`role="radiogroup" aria-labelledby="${group[1]}"`));
});

test("시트 미리보기는 재생 전에도 전체 이미지와 대체 텍스트를 표시한다", () => {
  const markup = requireGui("react-dom/server").renderToStaticMarkup(
    requireGui("react").createElement(loadPaletteComponent("PaletteSheetPreview"), {
      src: "sheet.png",
      alt: "검수 시트",
      settings: { columns: 2, rows: 1, width: 128, height: 64 },
    }),
  );
  assert.match(markup, /alt="검수 시트"/);
  assert.match(markup, /전체 시트/);
});
