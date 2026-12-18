import React, { useEffect, useRef } from "react";

export default function PaletteInputGrid({ source, columns, rows }) {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    const scale = Math.min(1, 960 / source.width, 400 / source.height);
    canvas.width = Math.max(1, Math.round(source.width * scale));
    canvas.height = Math.max(1, Math.round(source.height * scale));
    canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
  }, [source]);
  return (
    <figure className="palette-input-grid">
      <div style={{ "--cell-width": 100 / columns + "%", "--cell-height": 100 / rows + "%" }}>
        <canvas ref={ref} aria-label="입력 시트 프레임 경계" />
      </div>
      <figcaption>
        {columns}열 × {rows}행 · {columns * rows}프레임 · 한 칸 {source.width / columns} ×{" "}
        {source.height / rows}px
      </figcaption>
    </figure>
  );
}
