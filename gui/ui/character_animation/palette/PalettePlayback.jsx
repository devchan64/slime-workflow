import React, { useEffect } from "react";
import GalleryIconButton from "../../../GalleryIconButton.jsx";

export function previewRate(fps) {
  return Number.isFinite(fps) && fps > 0 && fps <= 1000 ? fps : 4;
}

export default function PalettePlayback({ frame, count, rate, playing, onFrame, onRate, onPlaying }) {
  const rates = [...new Set([1, 3, 4, 6, 8, 10, 12, 15, 16, 24, 30, rate])].sort((a, b) => a - b);
  function seek(next) {
    onPlaying(false);
    onFrame((next + count) % count);
  }
  const panel = React.useRef(null);
  useEffect(() => {
    if (!playing) return;
    const details = panel.current.closest("details");
    const pause = () => {
      if (document.hidden || details?.open === false) onPlaying(false);
    };
    details?.addEventListener("toggle", pause);
    document.addEventListener("visibilitychange", pause);
    return () => {
      details?.removeEventListener("toggle", pause);
      document.removeEventListener("visibilitychange", pause);
    };
  }, [playing, onPlaying]);
  return (
    <div ref={panel} className="palette-actions palette-playback" role="group" aria-label="프레임 재생">
      <GalleryIconButton icon="previous" label="이전 프레임" onClick={() => seek(frame - 1)} />
      <button type="button" onClick={() => onPlaying(!playing)}>
        {playing ? "정지" : "재생"}
      </button>
      <GalleryIconButton icon="next" label="다음 프레임" onClick={() => seek(frame + 1)} />
      <span>
        {frame + 1} / {count}
      </span>
      <input
        type="range"
        aria-label="프레임"
        min={1}
        max={count}
        value={frame + 1}
        onChange={(e) => seek(Number(e.target.value) - 1)}
      />
      <label>
        FPS
        <select value={rate} onChange={(e) => onRate(Number(e.target.value))}>
          {rates.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
      </label>
    </div>
  );
}
