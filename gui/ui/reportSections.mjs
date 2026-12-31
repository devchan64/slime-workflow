const itemAttribute = "data-item-id";
const legacyArt = /^(\d+)\s*·\s*r(?:\d{2}\.)?\d+\s*→\s*r(?:\d{2}\.)?\d+\s*·/u;
const artPrefix = "art-";

// 기존 삽화 목록은 장면 번호로, 새 목록은 명시한 질문 ID로 연결한다.
// 중복 또는 미등록 ID가 섞인 목록은 일부만 이동하지 않고 공통 본문에 보존한다.
export function groupQuestionNotes(rows, itemIds) {
  const notes = new Map();
  for (const row of rows) {
    const scene = row.text.trim().match(legacyArt)?.[1];
    const id = row.id ?? (scene && artPrefix + scene);
    if (!itemIds.has(id) || notes.has(id)) return null;
    notes.set(id, row.node);
  }
  return notes;
}

export function extractQuestionNotes(fragment, items) {
  const ids = new Set(items.map(item => item.id));
  const lists = Array.from(fragment.children).filter(node => node.localName === "ul");
  const matches = [];
  for (const list of lists) {
    const rows = Array.from(list.childNodes).filter(node => node.localName || node.textContent.trim());
    if (!rows.length || rows.some(node => node.localName !== "li")) continue;
    const notes = groupQuestionNotes(rows.map(node => ({
      id:node.getAttribute(itemAttribute), text:node.textContent, node,
    })), ids);
    if (notes) matches.push({list, notes});
  }
  if (matches.length !== 1) return new Map();
  const [{list, notes}] = matches;
  list.remove();
  return notes;
}
