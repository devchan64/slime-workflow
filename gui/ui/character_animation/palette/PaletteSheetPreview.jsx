import PalettePlayback, { previewRate } from "./PalettePlayback.jsx";
import SegmentedControl from "../../../SegmentedControl.jsx";
import React, { useState } from "react";

export default function PaletteSheetPreview({ src, alt, onError, settings }) {
  const [previewBackground, setPreviewBackground] = useState("black");
  const [customBackgroundColor, setCustomBackgroundColor] = useState("#326479");
  const { columns, rows, width, height } = settings;
  const count = columns * rows;
  const [mode, setMode] = useState("sheet");
  const [frame, setFrame] = useState(0);
  const [rate, setRate] = useState(() => previewRate(settings.processing?.fps));
  const [playing, setPlaying] = useState(false);
  React.useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setFrame((i) => (i + 1) % count), 1000 / rate);
    return () => clearInterval(timer);
  }, [count, rate, playing]);
  return (
    <div className="palette-sheet-view">
      <div className="palette-actions">
        {count > 1 && (
          <SegmentedControl
            label="보기"
            value={mode}
            onChange={(next) => {
              setPlaying(false);
              setMode(next);
            }}
            options={[
              { value: "sheet", label: "전체 시트" },
              { value: "frame", label: "프레임 재생" },
            ]}
          />
        )}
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
      </div>
      {mode === "frame" && (
        <PalettePlayback
          {...{ frame, count, rate, playing }}
          onFrame={setFrame}
          onRate={setRate}
          onPlaying={setPlaying}
        />
      )}
      <div
        className="palette-resize-preview"
        data-tone={previewBackground}
        data-mode={mode}
        style={{
          backgroundColor: previewBackground === "custom" ? customBackgroundColor : undefined,
          ...(mode === "frame"
            ? {
                width: Math.max(1, Math.min(width, Math.floor((480 * width) / height))),
                aspectRatio: width + "/" + height,
              }
            : { width: columns * width }),
        }}
      >
        <img
          style={
            mode === "frame"
              ? {
                  width: columns * 100 + "%",
                  transform:
                    "translate(" +
                    (-(frame % columns) * 100) / columns +
                    "%," +
                    (-Math.floor(frame / columns) * 100) / rows +
                    "%)",
                }
              : undefined
          }
          src={src}
          alt={mode === "frame" ? alt + " · " + (frame + 1) + "번 프레임" : alt}
          onError={onError}
        />
      </div>
      <small>배경과 재생 속도는 검수에만 적용됩니다. PNG는 투명하게 저장됩니다.</small>
    </div>
  );
}
