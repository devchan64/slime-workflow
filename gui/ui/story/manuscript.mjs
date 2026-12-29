export const garamStory = "garam";
const saenyeokStory = "saenyeok";
const legacySaenyeokStory = "mimyeong";
export const storyLabels = Object.freeze({
  [garamStory]: "가람편",
  meari: "메아리편",
  [saenyeokStory]: "새녘편",
  feinn: "페인편",
  trace: "트레이스편",
  signa: "시그나편",
});

const storyQuery = "story";
const documentQuery = "manuscript";
export const indexDocument = "scenario-main.md";

export function manuscriptLocation(href) {
  const params = new URL(href).searchParams;
  const requested = params.get(storyQuery);
  const story = requested === legacySaenyeokStory ? saenyeokStory : requested;
  return {
    story: Object.hasOwn(storyLabels, story) ? story : garamStory,
    name: params.get(documentQuery) || indexDocument,
  };
}

// 가람편 에피소드와 기존 창의 다른 설정은 돌아올 때까지 보존한다.
export function manuscriptUrl(href, story, name) {
  const url = new URL(href);
  url.searchParams.delete(storyQuery);
  url.searchParams.delete(documentQuery);
  if (story !== garamStory) {
    url.searchParams.set(storyQuery, story);
    if (name && name !== indexDocument) url.searchParams.set(documentQuery, name);
  }
  return url.href;
}

export function searchManuscripts(documents, query) {
  const term = query.trim().toLowerCase();
  if (!term) return [];
  const results = [];
  for (const doc of documents) {
    let heading = 1;
    doc.body.split("\n").forEach((line, index) => {
      if (/^#{1,6} /.test(line)) heading = index + 1;
      const offset = line.toLowerCase().indexOf(term);
      if (offset < 0) return;
      const start = Math.max(0, offset - 30);
      results.push({doc, heading, line: index + 1, snippet: line.slice(start, offset + term.length + 55)});
    });
  }
  return results;
}
