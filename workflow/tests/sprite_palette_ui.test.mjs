import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import test from "node:test";

const gui = new URL("../../gui/", import.meta.url);
const requireGui = createRequire(new URL("package.json", gui));

test("팔레트 도구의 숫자 입력은 모두 단위와 증감 버튼을 갖춘 공통 필드다", () => {
  const bundle = requireGui("esbuild").buildSync({
    absWorkingDir: fileURLToPath(gui),
    entryPoints: ["ui/character_animation/palette/SpritePaletteTool.jsx"],
    bundle: true,
    platform: "node",
    format: "cjs",
    packages: "external",
    write: false,
    loader: { ".css": "empty" },
  });
  const mod = { exports: {} };
  new Function("require", "module", "exports", bundle.outputFiles[0].text)(requireGui, mod, mod.exports);
  const markup = requireGui("react-dom/server").renderToStaticMarkup(
    requireGui("react").createElement(mod.exports.default),
  );
  assert.equal(markup.match(/type="number"/g)?.length, 5);
  assert.equal(markup.match(/class="number-control"/g)?.length, 5);
  for (const field of ["열 1", "행 1", "축소 전 여백 1px", "목표 너비 1px", "목표 높이 1px"]) {
    for (const action of ["증가", "감소"]) {
      assert.ok(markup.includes(`aria-label="${field} ${action}"`), field);
    }
  }
  const group = markup.match(/<span id="([^"]+)">처리 단위<\/span>/);
  assert.ok(group && markup.includes(`role="radiogroup" aria-labelledby="${group[1]}"`));
});
