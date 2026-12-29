import test from "node:test";
import assert from "node:assert/strict";
import {storyLabels, manuscriptLocation, manuscriptUrl, searchManuscripts} from "../../gui/ui/story/manuscript.mjs";

test("여섯 편 모두 가람편에서 선택한 에피소드와 창 설정을 보존한다", () => {
  const original = "https://example.org/management/frame/story-editor?episode=CS-GARAM-EP07&storyBundle=123";
  assert.deepEqual(Object.keys(storyLabels), ["garam", "meari", "saenyeok", "feinn", "trace", "signa"]);
  for (const story of Object.keys(storyLabels).slice(1)) {
    const name = "chapter-12-main.md";
    const link = manuscriptUrl(original, story, name);
    assert.deepEqual(manuscriptLocation(link), {story, name});
    assert.equal(manuscriptUrl(link, "garam"), original);
  }
  assert.equal(manuscriptLocation(original + "&story=mimyeong").story, "saenyeok");
  assert.equal(manuscriptLocation(original + "&story=unknown").story, "garam");
});

test("본문 검색은 해당 문서의 가장 가까운 장면 제목을 가리킨다", () => {
  const docs = [{body:"# 색인\n시그나"}, {body:"# 원고\n## 사건\n### 02.01\n\n**시그나** 안녕"}];
  assert.deepEqual(searchManuscripts(docs, " 시그나 ").map(hit => hit.heading), [1,3]);
  assert.equal(searchManuscripts(docs,"  ").length,0);
});
