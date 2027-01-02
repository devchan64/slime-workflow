import {decision, reviewLimit, statusLabels} from "./reportProgress.mjs";

export const itemFilter = Object.freeze({
  all:"all", pending:decision.pending, approved:decision.approved, rejected:decision.rejected,
  selected:"selected", memo:"memo",
});
export const itemFilters = [
  [itemFilter.all,"전체"], [itemFilter.pending,"미응답"], [itemFilter.selected,"확정 전 선택"],
  [itemFilter.approved,"승인"], [itemFilter.rejected,"반려"], [itemFilter.memo,"저장된 메모"],
];
export const itemSizes = [1, 5, reviewLimit];
export const defaultItems = {term:"", filter:itemFilter.all, size:reviewLimit, page:1};
const itemLocation = "reviewItem";

// 상세 위치와 목록의 검색 조건은 서로 다른 URL 키를 쓴다.
export function itemLocationUrl(href, id) {
  const url = new URL(href);
  if (id) url.searchParams.set(itemLocation, id);
  else url.searchParams.delete(itemLocation);
  return url.href;
}

export function initialItem(search) {
  return new URLSearchParams(search).get(itemLocation);
}

function matchesFilter(item, filter, choices) {
  switch (filter) {
    case itemFilter.pending: return item.status === decision.pending;
    case itemFilter.selected: return item.status === decision.pending && choices.has(item.id);
    case itemFilter.memo: return Boolean(item.memo?.trim());
    case itemFilter.approved:
      return statusLabels.has(item.status) && ![decision.pending, decision.rejected].includes(item.status);
    case itemFilter.rejected: return item.status === decision.rejected;
    default: return true;
  }
}

function searchText(value) {
  return value.normalize("NFC").toLowerCase();
}

// 원래 문항 번호는 검색 후에도 유지한다. 미응답 필터에서는 선택 직후 행을 숨기지 않는다.
export function itemPage(items, choices, query) {
  const words = searchText(query.term.trim()).split(/\s+/u).filter(Boolean);
  const matches = [];
  items.forEach((item, index) => {
    if (!matchesFilter(item, query.filter, choices)) return;
    if (words.length) {
      const text = searchText([item.id,item.question,item.focus,item.memo,item.result].join(" "));
      if (!words.every(word => text.includes(word))) return;
    }
    matches.push({item, number:index+1});
  });
  const total = matches.length;
  const size = itemSizes.includes(query.size) ? query.size : defaultItems.size;
  const pages = Math.ceil(total / size);
  const page = Math.max(1, Math.min(query.page, pages));
  const offset = (page-1) * size;
  const visible = matches.slice(offset, offset+size);
  return {matches, visible, total, pages, page, offset, size};
}

// 마지막에서 처음으로 한 번만 돌아간다. 아직 확정하지 않은 선택도 건너뛴다.
export function nextUnanswered(matches, choices, currentId) {
  const start = matches.findIndex(({item}) => item.id === currentId);
  for (let step = 1; step <= matches.length; step++) {
    const {item} = matches[(start+step) % matches.length];
    if (item.status === decision.pending && !choices.has(item.id)) return item.id;
  }
  return null;
}

export function pageForItem(matches, size, id) {
  const index = matches.findIndex(({item}) => item.id === id);
  return index < 0 ? 1 : Math.floor(index / size)+1;
}
