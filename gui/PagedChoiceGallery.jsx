import React, {Children, useLayoutEffect, useRef, useState} from "react";
import {GalleryLayout} from "./GalleryCard.jsx";
import GalleryPagination from "./GalleryPagination.jsx";

export function ChoiceCard({title, description, selected, selectedLabel="선택됨", ...props}) {
  return <button {...props} type="button" className="generator-history-select" aria-pressed={selected}>
    <span className="history-card-content">
      <span className="history-card-heading"><strong>{title}</strong>{selected && <span>{selectedLabel}</span>}</span>
      <small className="history-card-summary">{description}</small>
    </span>
  </button>;
}

export default function PagedChoiceGallery({children, label, count, describedBy}) {
  const cards = Children.toArray(children);
  const size = 10;
  const selectedIndex = cards.findIndex(card => card.props.selected);
  const selectedKey = cards[selectedIndex]?.key;
  const selectedPage = Math.max(0, Math.floor(selectedIndex / size));
  const [page, setPage] = useState(selectedPage);
  const previousSelection = useRef(selectedKey);
  useLayoutEffect(() => {
    if (selectedKey != null && previousSelection.current !== selectedKey) setPage(selectedPage);
    previousSelection.current = selectedKey;
  }, [selectedKey, selectedPage]);
  const pages = Math.ceil(cards.length / size);
  const current = Math.max(0, Math.min(page, pages - 1));
  const nav = useRef(null);
  const trigger = useRef(null);
  function move(event, destination) {
    trigger.current = document.activeElement === event.currentTarget ? event.currentTarget : null;
    setPage(destination);
  }
  useLayoutEffect(() => {
    const button = trigger.current;
    trigger.current = null;
    if (button?.disabled && (document.activeElement === button || document.activeElement === document.body)) {
      nav.current?.querySelector("button:enabled")?.focus();
    }
  }, [current]);
  return <>
    <GalleryPagination navRef={nav} label={label+" 페이지 이동"} count={count}
      range={`${pages ? current + 1 : 0} / ${pages} 페이지`}
      previous={{label:"이전 페이지", disabled:current === 0, onClick:event=>move(event, current - 1)}}
      next={{label:"다음 페이지", disabled:current + 1 >= pages, onClick:event=>move(event, current + 1)}}/>
    <GalleryLayout role="group" aria-label={label} aria-describedby={describedBy} className="model-choice-list">
      {cards.slice(current * size, (current + 1) * size)}
    </GalleryLayout>
  </>;
}
