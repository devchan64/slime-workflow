import React, {useId, useLayoutEffect, useMemo, useRef, useState} from "react";
import GalleryToolbar from "../GalleryToolbar.jsx";
import GalleryPagination from "../GalleryPagination.jsx";
import {defaultItems, initialItem, itemFilters, itemLocationUrl, itemPage, itemSizes,
  nextUnanswered, pageForItem} from "./reportItems.mjs";
import {statusLabels} from "./reportProgress.mjs";

// 목록의 복귀 위치와 상세 문항의 위치는 독립적이다. 답변과 메모는 주소에 기록하지 않는다.
export function useReportItems(items, choices) {
  const [query, setQuery] = useState(defaultItems);
  const [target, setTarget] = useState(() => initialItem(location.search));
  const [anchor, setAnchor] = useState(target);
  const toolbar = useRef(null);
  const search = useRef(null);
  const list = useRef(null);
  const result = useMemo(() => itemPage(items, choices, query), [items, choices, query]);
  const visibleIds = new Set(result.visible.map(row => row.item.id));

  function jump(id, reset = false) {
    const next = reset ? defaultItems : query;
    const matches = reset ? itemPage(items, choices, next).matches : result.matches;
    setQuery({...next, page:pageForItem(matches, next.size, id)});
    setAnchor(id);
    setTarget(id);
  }

  useLayoutEffect(() => {
    if (!items.length || !target) return;
    const page = pageForItem(result.matches, result.size, target);
    if (page !== result.page) {
      setQuery(previous => ({...previous, page}));
      return;
    }
    const node = Array.from(list.current?.children ?? []).find(row => row.dataset.itemId === target);
    if (node && !node.hidden) {
      const bar = toolbar.current;
      const inset = bar && getComputedStyle(bar).position === "sticky" ? bar.offsetHeight : 0;
      node.style.scrollMarginTop = inset + 8 + "px";
      node.focus({preventScroll:true});
      node.scrollIntoView({block:"start"});
    }
    setTarget(null);
  }, [target, items, result]);

  const remember = React.useCallback(id => {
    setAnchor(id);
    const url = itemLocationUrl(location.href, id);
    if (url !== location.href) history.replaceState(history.state, "", url);
  }, []);

  function change(partial) {
    setQuery({...query, page:1, ...partial});
    remember(null);
  }

  function go(id) {
    remember(id);
    jump(id);
  }

  const next = nextUnanswered(result.matches, choices, anchor);
  return {result, query, list, toolbar, search, visibleIds, change, go, next, remember,
    reveal:id => {remember(id); jump(id, true);}};
}

export default function ReportItemNavigation({navigation, choices, disabled, review}) {
  const {query, result, next, go, change, toolbar} = navigation;
  const {matches, visible, size, total, page, pages, offset} = result;
  const hintId = useId();
  const first = visible[0]?.number;
  const last = visible.at(-1)?.number;
  const hint = !total ? "조건에 맞는 항목이 없습니다. 검색어와 상태를 확인하세요." :
    pages === 1 ? "한 페이지에 모두 표시됩니다." :
    page === 1 ? "첫 페이지입니다." : page === pages ? "마지막 페이지입니다." : "";
  return <>
    <div className="report-search">
      <GalleryToolbar search={<label>검수 항목 검색
        <input type="search" ref={navigation.search} value={query.term} placeholder="장면, 배역, ID, 메모" disabled={disabled}
          onChange={event => change({term:event.target.value})}/>
      </label>} actions={<>
        <label>검수 상태
          <select value={query.filter} disabled={disabled} onChange={event => change({filter:event.target.value})}>
            {itemFilters.map(([value,label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <button type="button" disabled={disabled} onClick={() => change(defaultItems)}>초기화</button>
      </>} pageSize={<label>페이지당
        <select value={query.size} disabled={disabled} onChange={event => {
          const size = Number(event.target.value);
          change({size, page:pageForItem(matches,size,visible[0]?.item.id)});
        }}>
          {itemSizes.map(size => <option key={size} value={size}>{size}건</option>)}
        </select>
      </label>}/>
    </div>
    <div className="report-item-nav" ref={toolbar}>
      <div>
        <GalleryPagination label="검수 항목 페이지 이동" hintId={hintId} hint={hint}
          count={"결과 "+total+"건"+(total ? " · 원번호 "+first+(first === last ? "" : "–"+last) : "")}
          range={(total ? page : 0)+" / "+pages}
          previous={{label:"이전 항목 페이지", disabled:disabled || page <= 1, onClick:() => go(matches[offset-size].item.id)}}
          next={{label:"다음 항목 페이지", disabled:disabled || page >= pages, onClick:() => go(matches[offset+size].item.id)}}/>
      </div>
      <select aria-label="검수 항목 바로가기" value="" disabled={disabled || !total}
        onChange={event => go(event.target.value)}>
        <option value="" disabled>번호·장면 바로가기</option>
        {matches.map(({item, number}) => <option key={item.id} value={item.id}>
          {number} · {choices.has(item.id) ? "확정 전 선택" : statusLabels.get(item.status)} · {item.question}
        </option>)}
      </select>
      <div className="ui-action-row">
        <button type="button" disabled={disabled} onClick={() => {
          navigation.search.current.focus();
          navigation.search.current.scrollIntoView({block:"center"});
        }}>검색·필터</button>
        <button type="button" disabled={disabled || !next} onClick={() => go(next)}>다음 미선택</button>
        {choices.size > 0 && <button type="button" disabled={disabled} onClick={review}>전체 선택분 검토 ({choices.size}건)</button>}
      </div>
    </div>
  </>;
}
