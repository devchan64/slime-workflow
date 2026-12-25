import React, { useId } from 'react';

import { numberInputWidth } from './numberInputWidth.mjs';

function adjustedValue(value, direction, min, max, increment, positive, inputStep) {
  if (
    String(value).trim() === '' ||
    !Number.isFinite(Number(value)) ||
    Number(value) < min ||
    Number(value) > max
  )
    return null;
  if (positive && (Number(value) <= 0 || (direction < 0 && Number(value) <= increment))) return null;
  let candidate = Number(value) + direction * increment;
  if (inputStep !== 'any') {
    const position = Number(((Number(value) - (min ?? 0)) / inputStep).toPrecision(15));
    const index = direction > 0 ? Math.floor(position) + 1 : Math.ceil(position) - 1;
    candidate = (min ?? 0) + index * inputStep;
  }
  const next = Math.min(max ?? Infinity, Math.max(min ?? -Infinity, candidate));
  return Number.isFinite(next) ? String(Number(next.toPrecision(15))) : null;
}

export function DecimalStepField({
  label,
  value,
  onChange,
  invalid,
  description,
  children,
  name,
  inputRef,
  min,
  max,
  increment,
  unit = '',
  positive = false,
  readOnly = false,
  required = true,
  inputStep = 'any',
  decimalPlaces,
  tableCell = false,
}) {
  const inputId = useId(),
    hintId = inputId + '-help';
  const range = positive
    ? '0 초과' + (max == null ? '' : ' ' + max + ' 이하')
    : min == null
      ? '정수'
      : max == null
        ? min + unit + ' 이상'
        : min + '~' + max + unit;
  const decrease = adjustedValue(value, -1, min, max, increment, positive, inputStep),
    increase = adjustedValue(value, 1, min, max, increment, positive, inputStep);
  return (
    <div className="ratio-input-field">
      {!tableCell && <label htmlFor={inputId}>{label}</label>}
      <div
        className="number-control"
        style={{ '--number-content-width': numberInputWidth(min, max, increment, decimalPlaces, value) }}
      >
        <span className="number-value">
          <input
            id={inputId}
            ref={inputRef}
            aria-label={tableCell ? label : undefined}
            name={name}
            type="number"
            min={min}
            max={max}
            step={inputStep}
            readOnly={readOnly}
            required={required && !readOnly}
            value={value}
            aria-invalid={invalid || undefined}
            aria-describedby={[hintId, description].filter(Boolean).join(' ')}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={(event) => {
              if (readOnly) return;
              if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
              event.preventDefault();
              const next = event.key === 'ArrowUp' ? increase : decrease;
              if (next !== null) onChange(next);
            }}
          />
          {unit && <span aria-hidden="true">{unit}</span>}
        </span>
        <button
          type="button"
          aria-label={label + ' ' + increment + unit + ' 감소'}
          disabled={readOnly || decrease === null || Number(value) <= min}
          onClick={() => onChange(decrease)}
        >
          −
        </button>
        <button
          type="button"
          aria-label={label + ' ' + increment + unit + ' 증가'}
          disabled={readOnly || increase === null || Number(value) >= max}
          onClick={() => onChange(increase)}
        >
          +
        </button>
      </div>
      <small className={tableCell ? 'generator-visually-hidden' : undefined} id={hintId}>
        {readOnly ? '자동 계산 · 읽기 전용' : range + ' · ' + increment + unit + '씩 조정'}
      </small>
      {children}
    </div>
  );
}

export default function RatioField({ positive = false, ...props }) {
  return (
    <DecimalStepField
      {...props}
      min={positive ? Number.MIN_VALUE : 0}
      max={1}
      increment={0.01}
      positive={positive}
    />
  );
}
