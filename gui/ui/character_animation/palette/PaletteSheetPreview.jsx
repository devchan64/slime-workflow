import React, { useState } from "react";

export default function PaletteSheetPreview({ src, alt, onError }) {
  const [previewBackground, setPreviewBackground] = useState("black");
  const [customBackgroundColor, setCustomBackgroundColor] = useState("#326479");
  return (
    <div>
      <div className="palette-actions">
        <label>
          미리보기 배경
          <select value={previewBackground} onChange={(event) => setPreviewBackground(event.target.value)}>
            <option value="black">검은색</option>
            <option value="white">흰색</option>
            <option value="grid">체크무늬</option>
            <option value="custom">직접 선택</option>
          </select>
        </label>
        {previewBackground === "custom" && (
          <label>
            배경색
            <input
              type="color"
              value={customBackgroundColor}
              onChange={(event) => setCustomBackgroundColor(event.target.value)}
            />
            {customBackgroundColor.toUpperCase()}
          </label>
        )}
        <small>PNG는 투명 배경으로 저장됩니다.</small>
      </div>
      <img
        className="palette-resize-preview"
        data-tone={previewBackground}
        style={previewBackground === "custom" ? { backgroundColor: customBackgroundColor } : undefined}
        src={src}
        alt={alt}
        onError={onError}
      />
    </div>
  );
}
