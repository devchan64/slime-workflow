import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import { billboardNumberInput, billboardShadowShapes } from './billboardNumberInput.mjs';
import { BillboardNumericField, BillboardShapeField } from './BillboardProperties.jsx';
import React, { useEffect, useId, useMemo, useState } from 'react';
import BillboardGroundPreview from './BillboardGroundPreview.jsx';

const defaults = {
  anchorX: 0,
  anchorY: 0,
  displayHeight: 320,
  groundFootprintColumns: 2,
  groundFootprintRows: 2,
  shadowShape: billboardShadowShapes.ellipse,
  shadowOffsetColumn: 0,
  shadowOffsetRow: 0,
  shadowScaleX: 1,
  shadowScaleY: 1,
  billboardBlocksMovement: false,
};
const fields = [
  ['displayHeight', '표시 높이'],
  ['anchorX', '앵커 X'],
  ['anchorY', '앵커 Y'],
  ['groundFootprintColumns', '점유 열'],
  ['groundFootprintRows', '점유 행'],
  ['shadowOffsetColumn', '그림자 열 이동'],
  ['shadowOffsetRow', '그림자 행 이동'],
  ['shadowScaleX', '그림자 가로 배율'],
  ['shadowScaleY', '그림자 세로 배율'],
];
export default function BillboardCandidatePreview() {
  const [previousScale, setPreviousScale] = useState(null);
  const [file, setFile] = useState(null),
    [url, setUrl] = useState(''),
    [values, setValues] = useState(defaults);
  useEffect(() => {
    if (!file) {
      setUrl('');
      return;
    }
    const next = URL.createObjectURL(file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [file]);
  const source = useMemo(
    () => ({ texture: 'temporary-candidate', imageUrl: url, properties: defaults, initial: true }),
    [url],
  );
  const id = useId();
  const fieldsWithLimits = fields.map(([key, label]) => {
    const limits = billboardNumberInput(key, { tileAnchor: true, shadowVersion: 2 });
    const number = Number(values[key]);
    const invalid =
      values[key] === '' ||
      !Number.isFinite(number) ||
      number < limits.min ||
      number > limits.max ||
      (limits.step === 1 && !Number.isInteger(number));
    return { key, label, limits, invalid };
  });
  const previewReady = fieldsWithLimits.every((field) => !field.invalid);
  return (
    <GeneratorSectionCard title={<>등록 전 빌보드 후보 검수{url && !previewReady && ' · 입력 확인 필요'}</>}>
      <p>선택한 이미지는 현재 화면에서만 사용합니다. 원본·맵·에셋 속성은 변경되지 않습니다.</p>
      <label>
        후보 PNG
        <input
          type="file"
          accept="image/png"
          onChange={(event) => {
            setPreviousScale(null);
            setFile(event.target.files?.[0] || null);
          }}
        />
      </label>
      {url && (
        <>
          <div className="billboard-properties-grid">
            <BillboardShapeField value={values.shadowShape}
              onChange={shadowShape => setValues(previous => ({ ...previous, shadowShape }))} />
            {fieldsWithLimits.map(({ key, label, limits, invalid }) => (
              <BillboardNumericField
                key={key}
                property={key}
                tileAnchor
                shadowVersion={2}
                label={label}
                required
                value={values[key]}
                error={
                  invalid
                    ? [
                        id + key,
                        `${limits.min}~${limits.max} 범위의 ${limits.step === 1 ? '정수를' : '값을'} 입력하세요.`,
                      ]
                    : null
                }
                onChange={(value) => setValues((previous) => ({ ...previous, [key]: value }))}
              />
            ))}
          </div>
          <BillboardGroundPreview
            key={url}
            source={source}
            edits={values}
            invalidInputs={!previewReady}
            onFit={(scales) => {
              setPreviousScale({ shadowScaleX: values.shadowScaleX, shadowScaleY: values.shadowScaleY });
              setValues((previous) => ({ ...previous, ...scales }));
            }}
          />
          {previousScale && (
            <button
              type="button"
              onClick={() => {
                setValues((previous) => ({ ...previous, ...previousScale }));
                setPreviousScale(null);
              }}
            >
              자동 맞춤 취소
            </button>
          )}
        </>
      )}
    </GeneratorSectionCard>
  );
}
