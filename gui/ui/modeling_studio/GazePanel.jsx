import React, { useState } from 'react';
import { lipControls, applyMouthPreset, mouthPresets, jawLimit, blinkControls, defaultGazeStep, gazeSteps, stepGaze, customGaze, dragGazeAnchor, gazeLimits, gazePresets, neutralAnchor, selectedGazePreset } from './GazeAnchor.mjs';

const gazeControls = [
  ['yaw', '양쪽 좌우', gazeLimits.yaw], ['pitch', '양쪽 상하', gazeLimits.pitch],
  ['leftYaw', '왼눈 좌우', gazeLimits.yaw], ['leftPitch', '왼눈 상하', gazeLimits.pitch],
  ['rightYaw', '오른눈 좌우', gazeLimits.yaw], ['rightPitch', '오른눈 상하', gazeLimits.pitch],
];

export function GazePanel({ hasJaw, morphNames = [], anchor = neutralAnchor, onChange, showMarkers, onMarkersChange }) {
  const [step, setStep] = useState(defaultGazeStep);
  function axisControl([field, label, limit], index) {
    const value = anchor[field];
    const vertical = index % 2 === 1;
    function adjust(delta) {
      onChange({ ...anchor, [field]: stepGaze(value, delta, limit) });
    }
    return (
      <div className="studio-gaze-axis" key={field}>
        <span>{label}</span>
        <button type="button" disabled={value <= -limit} aria-label={label + ' 감소'}
          onClick={() => adjust(-step)}>{vertical ? '↓' : '←'}</button>
        <input type="range" aria-label={label} min={-limit} max={limit} step={0.5} value={value}
          onChange={(event) => onChange({ ...anchor, [field]: Number(event.target.value) })} />
        <button type="button" disabled={value >= limit} aria-label={label + ' 증가'}
          onClick={() => adjust(step)}>{vertical ? '↑' : '→'}</button>
        <output>{value}°</output>
      </div>
    );
  }
  function moveAnchor(event) {
    const pad = event.currentTarget;
    if (!pad.hasPointerCapture(event.pointerId)) return;
    onChange({ ...anchor, ...dragGazeAnchor(event, pad.getBoundingClientRect()) });
  }
  return (
    <div className="studio-gaze">
      <div className="studio-row">
        <label>
          안구 방향
          <select value={selectedGazePreset(anchor)}
            onChange={(event) => onChange({ ...anchor, ...gazePresets[event.target.value].anchor })}>
            {Object.entries(gazePresets).map(([key, preset]) => (
              <option key={key} value={key}>{preset.label}</option>
            ))}
            <option value={customGaze} disabled>직접 조정</option>
          </select>
        </label>
        <button type="button" onClick={() => onChange(neutralAnchor)}>정면으로 초기화</button>
        <small>머리 기준 · 검수용</small>
      </div>
      <div className="studio-row">
        <label>
          화살표 한 단계
          <select value={step} onChange={(event) => setStep(Number(event.target.value))}>
            {gazeSteps.map((degrees) => <option key={degrees} value={degrees}>{degrees}°</option>)}
          </select>
        </label>
        <label>
          <input type="checkbox" checked={showMarkers}
            onChange={(event) => onMarkersChange(event.target.checked)} />
          안구 회전 기준점
        </label>
      </div>
      <div className="studio-gaze-fields">{gazeControls.slice(0, 2).map(axisControl)}</div>
      {hasJaw && (
        <label className="studio-row">
          입 벌리기
          <input type="range" min="0" max={jawLimit} step="0.5" value={anchor.jawOpen ?? 0}
            onChange={(event) => onChange({ ...anchor, jawOpen: Number(event.target.value) })} />
          {anchor.jawOpen ?? 0}°
        </label>
      )}
      {hasJaw && lipControls.every(({ name }) => morphNames.includes(name)) && (
        <div className="studio-row">
          {mouthPresets.map((preset) => (
            <button key={preset.label} type="button" onClick={() => onChange(applyMouthPreset(anchor, preset))}>
              {preset.label}
            </button>
          ))}
        </div>
      )}
      {[...blinkControls, ...lipControls].filter(({ name }) => morphNames.includes(name)).map(({ field, label }) => (
        <label key={field} className="studio-row">
          {label}
          <input type="range" min="0" max="1" step="0.01" value={anchor[field] ?? 0}
            onChange={(event) => onChange({ ...anchor, [field]: Number(event.target.value) })} />
          {Math.round((anchor[field] ?? 0) * 100)}%
        </label>
      ))}
      <details>
        <summary>시선 앵커 · 검수 전용</summary>
        <p>점을 끌어 양쪽 눈의 방향을 조정하세요. 좌우 눈은 캐릭터 기준입니다. 모델에는 저장되지 않습니다.</p>
        <div className="studio-row">
          <svg className="studio-gaze-pad" viewBox="-120 -80 240 160" aria-label="시선 방향"
            onPointerDown={(event) => {
              event.currentTarget.setPointerCapture(event.pointerId);
              moveAnchor(event);
            }}
            onPointerMove={moveAnchor}
          >
            <path d="M-120 0H120 M0 -80V80" stroke="currentColor" opacity=".4" />
            <circle cx={anchor.yaw * 10} cy={-anchor.pitch * 10} r="7" fill="var(--accent)" />
          </svg>
          <div className="studio-gaze-fields">
            {gazeControls.slice(2).map(axisControl)}
          </div>
        </div>
        <div className="studio-row">
          <label>
            <input type="checkbox" checked={anchor.converge}
              onChange={(event) => onChange({ ...anchor, converge: event.target.checked })} />
            한 점 바라보기
          </label>
          {anchor.converge && (
            <label>
              주시점 깊이
              <input type="range" min="0.3" max="4" step="0.1" value={anchor.distance}
                onChange={(event) => onChange({ ...anchor, distance: Number(event.target.value) })} />
              {anchor.distance.toFixed(1)} m
            </label>
          )}
        </div>
        <small>
          {anchor.converge ? '머리 정면을 기준으로 각 눈에서 주시점을 향합니다.' : '머리 정면을 0°로 사용합니다.'}
          {' '}개별 보정 포함 좌우 ±12°, 상하 ±8°로 제한합니다.
        </small>
      </details>
    </div>
  );
}
