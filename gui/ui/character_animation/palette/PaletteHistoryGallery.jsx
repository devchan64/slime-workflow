import React, { useState, useRef, useEffect, useId } from "react";
import GalleryCard, { GalleryLayout, GalleryDetailButton } from "../../../GalleryCard.jsx";
import GalleryToolbar from "../../../GalleryToolbar.jsx";
import GalleryPagination from "../../../GalleryPagination.jsx";
import GalleryIconButton from "../../../GalleryIconButton.jsx";
import { focusGeneratorRegion } from "../../../GeneratorSectionNavigation.jsx";
import SpriteColorPalette from "./SpriteColorPalette.jsx";

function HistorySheetImage({ id, load, thumbnail = false }) {
  const element = useRef(null);
  const [src, setSrc] = useState("");
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function fetchResult() {
      try {
        const png = await load(id, "result", controller.signal);
        if (!controller.signal.aborted) setSrc("data:image/png;base64," + png);
      } catch {
        if (!controller.signal.aborted) setError(true);
      }
    }
    let observer;
    if (thumbnail && typeof IntersectionObserver !== "undefined") {
      observer = new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          observer.disconnect();
          fetchResult();
        }
      });
      observer.observe(element.current);
    } else fetchResult();
    return () => {
      controller.abort();
      observer?.disconnect();
    };
  }, [id, load, retry, thumbnail]);
  if (error && !thumbnail)
    return (
      <button
        onClick={() => {
          setSrc("");
          setError(false);
          setRetry(retry + 1);
        }}
      >
        축소 결과 불러오기 실패 · 다시 시도
      </button>
    );
  return src && !error ? (
    <img
      className={thumbnail ? "history-card-image" : "palette-resize-preview"}
      alt={thumbnail ? "" : "축소 후 시트 " + id}
      src={src}
      onError={() => setError(true)}
    />
  ) : (
    <span ref={element} className={thumbnail ? "history-card-image-placeholder" : undefined}>
      {error ? "미리보기 없음" : "불러오는 중"}
    </span>
  );
}

export default function PaletteHistoryGallery({ records, load, loading, error, busy, refresh, children }) {
  const [query, setQuery] = useState(""),
    [size, setSize] = useState(5),
    [page, setPage] = useState(0),
    [selected, setSelected] = useState("");
  const detailRef = useRef(null),
    returnRef = useRef(null),
    searchRef = useRef(null);
  const detailId = useId(),
    hintId = useId();
  const matches = records.filter(({ id, settings }) =>
    (id + " " + settings.name).toLowerCase().includes(query.toLowerCase().trim()),
  );
  const pages = Math.ceil(matches.length / size),
    current = Math.max(0, Math.min(page, pages - 1));
  const visible = matches.slice(current * size, (current + 1) * size);
  const record = visible.find((item) => item.id === selected);
  function move(next) {
    setSelected("");
    setPage(next);
  }
  function search(text) {
    setQuery(text);
    move(0);
  }
  function open(event, id) {
    returnRef.current = event.currentTarget.closest("article").querySelector(".history-item-toggle");
    setSelected(id);
    requestAnimationFrame(() => {
      if (detailRef.current) focusGeneratorRegion(detailRef.current);
    });
  }
  function close() {
    setSelected("");
    focusGeneratorRegion(returnRef.current?.isConnected ? returnRef.current : searchRef.current);
  }
  return (
    <>
      <GalleryToolbar
        search={
          <label>
            파일명 또는 ID 검색{" "}
            <input ref={searchRef} type="search" value={query} onChange={(e) => search(e.target.value)} />
          </label>
        }
        actions={
          <>
            <GalleryIconButton
              icon="refresh"
              label="이력 새로고침"
              disabled={busy || loading}
              onClick={() => {
                move(0);
                refresh();
              }}
            />
            {query && (
              <GalleryIconButton
                icon="clear"
                label="검색 초기화"
                onClick={() => {
                  search("");
                  searchRef.current.focus();
                }}
              />
            )}
          </>
        }
        pageSize={
          <label>
            페이지당 이력{" "}
            <select
              value={size}
              onChange={(e) => {
                setSize(Number(e.target.value));
                move(0);
              }}
            >
              {[5, 10, 20, 30].map((n) => (
                <option key={n} value={n}>
                  {n}건
                </option>
              ))}
            </select>
          </label>
        }
      />
      {loading && <p role="status">이력을 불러오는 중입니다.</p>}
      {error && <p role="alert">{error}</p>}
      <GalleryPagination
        label="생성 이력 페이지 이동"
        className="building-guides-pages"
        hintId={hintId}
        count={`검색 결과 ${matches.length}건 · 전체 ${records.length}건`}
        range={`${pages ? current + 1 : 0} / ${pages} 페이지`}
        previous={{ label: "이전 페이지", disabled: current === 0, onClick: () => move(current - 1) }}
        next={{ label: "다음 페이지", disabled: current + 1 >= pages, onClick: () => move(current + 1) }}
        hint={
          pages <= 1
            ? "표시할 다른 페이지가 없습니다."
            : !current
              ? "첫 페이지입니다."
              : current + 1 === pages
                ? "마지막 페이지입니다."
                : ""
        }
      />
      {!loading && !error && !visible.length && (
        <p>
          {records.length
            ? "검색 결과가 없습니다. 파일명이나 ID를 확인하세요."
            : "축소한 시트가 여기에 저장됩니다."}
        </p>
      )}
      <GalleryLayout className="generator-history-list">
        {visible.map(({ id, settings }) => {
          const active = selected === id;
          return (
            <GalleryCard
              key={id}
              id={id}
              className="generator-history-item"
              data-selected={active || undefined}
              preview={
                <button
                  type="button"
                  className="gallery-preview-button"
                  tabIndex={-1}
                  onClick={(e) => open(e, id)}
                >
                  <HistorySheetImage key={id} id={id} load={load} thumbnail />
                  <span className="history-card-content">
                    <span className="history-card-heading">
                      <strong>{settings.name}</strong>
                      {active && <span className="history-card-selected">상세 열림</span>}
                      <span>
                        {id.slice(0, 10)} {id.slice(11, 19).replaceAll("-", ":")}
                      </span>
                    </span>
                    <span className="history-card-summary">
                      {settings.columns * settings.rows}프레임 · {settings.width} × {settings.height}px ·{" "}
                      {settings.palette.length}색
                    </span>
                  </span>
                </button>
              }
              action={
                <GalleryDetailButton
                  className="history-item-toggle"
                  itemName={settings.name + " " + id}
                  aria-expanded={active}
                  aria-controls={active ? detailId : undefined}
                  onClick={(e) => (active ? close() : open(e, id))}
                />
              }
            />
          );
        })}
      </GalleryLayout>
      {record && (
        <section key={selected} id={detailId} aria-label="생성 이력 상세" ref={detailRef} tabIndex={-1}>
          <div className="palette-actions">
            <button onClick={close}>이력 목록으로</button>
            <strong>
              {record.settings.name} · {record.id}
            </strong>
          </div>
          <p>
            축소 후 프레임 {record.settings.width} × {record.settings.height}px ·{" "}
            {record.settings.palette.length}색
          </p>
          <HistorySheetImage id={selected} load={load} />
          {children(record)}
          {[
            [record.settings.sourcePalette, "축소 전"],
            [record.settings.palette, "축소 후"],
          ].map(([colors, label]) => (
            <details key={label} className="palette-options">
              <summary>
                {label} 팔레트 · {colors.length}색
              </summary>
              <SpriteColorPalette colors={colors} label={label + " 팔레트"} />
            </details>
          ))}
        </section>
      )}
    </>
  );
}
