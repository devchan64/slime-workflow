import React, { useId } from "react";
import { DecimalStepField } from "../../../RatioField.jsx";

export default function PaletteIntegerField({ label, value, min, max, unit = "", onChange, problem = "" }) {
  const errorId = useId();
  const error =
    !Number.isInteger(value) || value < min || value > max
      ? label + "에 " + min + "~" + max + unit + " 범위의 정수를 입력하세요."
      : problem;
  return (
    <DecimalStepField
      label={label}
      value={value}
      min={min}
      max={max}
      unit={unit}
      increment={1}
      inputStep={1}
      invalid={Boolean(error)}
      description={error ? errorId : undefined}
      onChange={(text) => onChange(text === "" ? "" : Number(text))}
    >
      {error && (
        <small id={errorId} role="alert">
          {error}
        </small>
      )}
    </DecimalStepField>
  );
}
