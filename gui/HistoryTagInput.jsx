import React from "react";

export default function HistoryTagInput({value,onChange,disabled=false}) {
  return <label>생성 이력 태그 · 선택<input value={value} maxLength={80} onChange={event=>onChange(event.target.value)} placeholder="예: 라이트아머 대기" disabled={disabled}/></label>;
}
