import React from "react";

export default function SpriteColorPalette({ colors, label, onSelect, describe, selected }) {
  return (
    <div role="list" aria-label={label} className={onSelect ? "palette-swatches" : "palette-color-grid"}>
      {colors.map((hex, index) => {
        const chip = <span aria-hidden="true" style={{ backgroundColor: "#" + hex }} />;
        return (
          <div role="listitem" key={hex}>
            {onSelect ? (
              <button
                type="button"
                onClick={() => onSelect(hex)}
                aria-current={selected === hex ? "true" : undefined}
              >
                {chip}#{hex}
                <small>{describe(hex, index)}</small>
              </button>
            ) : (
              <div title={"#" + hex}>
                {chip}
                <code>#{hex}</code>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
