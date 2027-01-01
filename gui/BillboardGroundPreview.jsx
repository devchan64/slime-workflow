import BillboardContactReview from './BillboardContactReview.jsx';
import { renderBillboard } from './billboardRender.mjs';
import { billboardEditValue } from './billboardNumberInput.mjs';
import { managementRequestPaths } from './managementPaths.mjs';
import React, { useEffect, useRef, useState } from 'react';
import { untilAborted } from './managementCommand.js';
import { requestErrorMessage } from './requestError.mjs';
import { imageRetryUrl } from './imageRetryUrl.mjs';

import { fitBillboardShadow } from './billboardShadowFit.mjs';

const groundModule = '/isloon-map-review/source-size-preview.js';
const rendererModule = '/management/assistant/field-renderer.mjs';

async function loadImage(url) {
  const image = new Image();
  image.src = url;
  await image.decode();
  return image;
}

export default function BillboardGroundPreview({ source, edits, invalidInputs = false, onFit }) {
  const [reviewValues, setReviewValues] = useState(null);
  const [fitNotice, setFitNotice] = useState(null);
  useEffect(() => {
    if (
      fitNotice?.scales &&
      Object.entries(fitNotice.scales).some(
        ([key, value]) => Number(edits[key] ?? source.properties[key]) !== value,
      )
    )
      setFitNotice(null);
  }, [edits, source, fitNotice]);
  const canvas = useRef(null),
    status = useRef(null),
    retryButton = useRef(null),
    [assets, setAssets] = useState(null),
    [error, setError] = useState(''),
    [warning, setWarning] = useState(''),
    [retry, setRetry] = useState(0);
  const [zoom, setZoom] = useState(2),
    [blocking, setBlocking] = useState(true),
    [guides, setGuides] = useState(true);
  const [character, setCharacter] = useState(true),
    [summary, setSummary] = useState('');
  const [shadowOnly, setShadowOnly] = useState(false);
  const [tileOverlay, setTileOverlay] = useState(true);
  const [characterLoading, setCharacterLoading] = useState(false);
  useEffect(() => {
    let active = true;
    const controller = new AbortController(),
      characterController = new AbortController();
    let timedOut = false,
      characterTimedOut = false,
      characterDeadline;
    const deadline = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 30000);
    async function load() {
      setAssets(null);
      setError('');
      setWarning('');
      setCharacterLoading(false);
      const retryImage = (url) => (retry ? imageRetryUrl(String(url), retry) : String(url));
      const [ground, renderer, image] = await untilAborted(
        Promise.all([
          import(groundModule),
          import(rendererModule),
          loadImage(
            source.imageUrl ||
              retryImage('/management/map-assets/billboards/' + encodeURIComponent(source.texture) + '.png'),
          ),
        ]),
        controller.signal,
      );
      clearTimeout(deadline);
      if (active) setAssets({ ground, renderer, image, person: null });
      if (character) {
        if (active) setCharacterLoading(true);
        try {
          characterDeadline = setTimeout(() => {
            characterTimedOut = true;
            characterController.abort();
          }, 15000);
          const person = await untilAborted(
            (async () => {
              const response = await fetch(managementRequestPaths.reviewCharacterJson, {
                signal: characterController.signal,
              });
              if (!response.ok) throw new Error('캐릭터 기준 이미지를 불러올 수 없습니다.');
              const record = await response.json();
              return { record, image: await loadImage(retryImage(new URL(record.image, response.url))) };
            })(),
            characterController.signal,
          );
          if (active) setAssets({ ground, renderer, image, person });
        } catch (problem) {
          if (active)
            setWarning(
              (characterTimedOut ? '캐릭터 조회 시간이 초과돼' : '캐릭터를 불러오지 못해') +
                ' 빌보드만 표시합니다.',
            );
        } finally {
          clearTimeout(characterDeadline);
          if (active) setCharacterLoading(false);
        }
      }
    }
    load()
      .catch((problem) => {
        if (active)
          setError(
            timedOut ? '미리보기 조회 시간이 초과됐습니다. 다시 불러오세요.' : requestErrorMessage(problem),
          );
      })
      .finally(() => clearTimeout(deadline));
    return () => {
      active = false;
      clearTimeout(deadline);
      clearTimeout(characterDeadline);
      controller.abort();
      characterController.abort();
    };
  }, [source, character, retry]);
  useEffect(() => {
    setReviewValues(null);
    if (!assets || invalidInputs) return;
    const values = { ...source.properties, ...edits };
    for (const key of Object.keys(edits)) {
      values[key] = billboardEditValue(key, edits[key], {preview: true});
    }
    if (source.initial)
      Object.assign(values, {
        billboardAnchorMode: 'tile-intersection',
        shadowSizeVersion: 2,
        shadowCoordinateVersion: 2,
      });
    if (
      Object.values(values).some((v) => typeof v === 'number' && !Number.isFinite(v)) ||
      ![values.groundFootprintRows, values.groundFootprintColumns].every(
        (v) => Number.isInteger(v) && v >= 1 && v <= 8,
      ) ||
      !(values.displayHeight > 0 && values.displayHeight <= 1024) ||
      Math.abs(values.anchorX) > 16 ||
      Math.abs(values.anchorY) > 16
    ) {
      canvas.current.width = 0;
      setSummary('앵커·점유·표시 높이의 입력 범위를 확인하세요.');
      return;
    }
    try {
      const mapRenderOptions = assets.renderer.resolveMapRenderOptions();
      const result = assets.ground.drawAssetGroundPreview(canvas.current, assets.image, values, {
        ...mapRenderOptions,
        previewZoom: zoom,
        characterPreview: assets.person,
        showBlockedAreas: blocking,
        showHeightGuidelines: guides,
        showTileOverlay: tileOverlay,
        shadowOnly,
        renderBillboard: (center) => renderBillboard(assets.renderer, values, { width: assets.image.naturalWidth, height: assets.image.naturalHeight, textureKey: source.texture }, center, mapRenderOptions),
      });
      setReviewValues(values);
      setSummary(
        `점유 ${result.occupiedCells}칸 · 설정 높이 ${values.displayHeight}px · 게임 적용 ${result.width.toFixed(1)} × ${result.height.toFixed(1)}px (×${mapRenderOptions.billboardScale ?? 1}) · ${result.shadow ? '그림자 폭 ' + (result.shadow.right - result.shadow.left).toFixed(1) + 'px' : '그림자 미표시'}`,
      );
    } catch (problem) {
      canvas.current.width = 0;
      setSummary(problem.message);
    }
  }, [source, edits, assets, zoom, blocking, guides, tileOverlay, invalidInputs, shadowOnly]);
  return (
    <>
      <fieldset hidden={invalidInputs} className="billboard-ground-preview">
        <legend>빌보드 배치 미리보기</legend>
        <canvas
          ref={canvas}
          hidden={!assets}
          aria-label="빌보드 점유와 그림자"
          style={{ maxWidth: '100%' }}
        />
        <div className="ui-control-panel billboard-preview-controls">
          <label>
            확대 배율 {zoom}배
            <input
              type="range"
              min=".5"
              max="4"
              step=".5"
              value={zoom}
              onChange={(e) => setZoom(Number(e.target.value))}
            />
          </label>
          <div className="ui-option-grid" role="group" aria-label="빌보드 표시 옵션">
            <label>
              <input type="checkbox" checked={shadowOnly} onChange={(e) => setShadowOnly(e.target.checked)} />
              본체 숨기고 그림자 확인
            </label>
            <label>
              <input
                type="checkbox"
                checked={tileOverlay}
                onChange={(e) => setTileOverlay(e.target.checked)}
              />
              바닥 타일 격자 오버레이
            </label>
            <label>
              <input type="checkbox" checked={character} onChange={(e) => setCharacter(e.target.checked)} />
              캐릭터 보기
            </label>
            <label>
              <input type="checkbox" checked={blocking} onChange={(e) => setBlocking(e.target.checked)} />
              통행 차단 표시
            </label>
            <label>
              <input type="checkbox" checked={guides} onChange={(e) => setGuides(e.target.checked)} />
              높이 기준선
            </label>
          </div>
        </div>
        <button
          type="button"
          disabled={!assets || source.hasFrames}
          onClick={() => {
            try {
              const scales = fitBillboardShadow(
                assets.image,
                { ...source.properties, ...edits },
                source.initial ? 2 : source.properties.shadowSizeVersion,
              );
              onFit(scales);
              setFitNotice({
                scales,
                message:
                  '그림자 크기를 맞췄습니다. 가로 ' +
                  scales.shadowScaleX +
                  '배 · 세로 ' +
                  scales.shadowScaleY +
                  '배',
              });
            } catch (problem) {
              setFitNotice({ message: requestErrorMessage(problem) });
            }
          }}
        >
          그림자 크기 자동 맞춤
        </button>
        {assets && reviewValues && !source.hasFrames && !invalidInputs &&
          <BillboardContactReview key={source.texture + assets.image.src} assets={assets} source={source}
            values={reviewValues} dirty={Object.keys(edits).length > 0} onFit={onFit} />}
        {source.hasFrames && <p>프레임 시트는 그림자 크기를 수동으로 조정하세요.</p>}
        {fitNotice && <p role="status">{fitNotice.message}</p>}
        <p ref={status} tabIndex={-1} role="status">
          {error || (assets ? summary : '원본과 렌더러를 불러오는 중…')}
        </p>
        {characterLoading && <p role="status">캐릭터 기준 이미지를 불러오는 중입니다.</p>}
        {warning && <p role="status">{warning}</p>}
        {(error || warning) && (
          <button
            ref={retryButton}
            type="button"
            onClick={() => {
              if (document.activeElement === retryButton.current) status.current?.focus();
              setRetry((n) => n + 1);
            }}
          >
            미리보기 다시 불러오기
          </button>
        )}
      </fieldset>
      {invalidInputs && <p role="status">입력 범위를 확인하면 미리보기가 다시 표시됩니다.</p>}
    </>
  );
}
