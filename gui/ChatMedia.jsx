import {hermesMediaUrl} from "./managementPaths.mjs";
import React,{useState} from "react";
import CopyTextButton from "./CopyTextButton.jsx";
import UiIcon from "./UiIcon.jsx";

export default function ChatMedia({path}) {
  const [failed,setFailed]=useState("");
  const name=path.split("/").pop();
  const href=hermesMediaUrl(path);
  const preview={src:href,onError:()=>setFailed(path)};
  return <span className="chat-media" role="group" aria-label={name}>
    {failed===path ? <span role="status">미리보기를 불러올 수 없습니다.</span>
      : /\.(mp4|webm)$/i.test(name) ? <video {...preview} aria-label={name} controls playsInline preload="metadata"/>
      : /\.(mp3|wav|ogg|m4a)$/i.test(name) ? <audio {...preview} aria-label={name} controls preload="none"/>
      : <img {...preview} alt={name} loading="lazy"/>}
    <span className="chat-media-footer">
      <span className="chat-media-name" title={path}>{name}</span>
      <span className="chat-media-actions">
        <a href={href} target="_blank" rel="noopener noreferrer" aria-label="새 창에서 열기" title="새 창에서 열기"><UiIcon name="open"/></a>
        <a href={href} download={name} aria-label="다운로드" title="다운로드"><UiIcon name="download"/></a>
        <CopyTextButton value={path} label="경로 복사"/>
      </span>
    </span>
  </span>;
}
