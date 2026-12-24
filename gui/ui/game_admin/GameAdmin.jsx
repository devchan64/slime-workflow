import React, {useState} from "react";
import {managementCommand} from "../../managementCommand.js";

const commands = {
  "review-status":"상태 조회", "review-preset":"창고 전투 준비", "review-story":"장면 이동",
  "review-restore":"원래 스토리 복구", "review-map":"맵 이동", "review-health":"HP 지정",
  "review-heal":"체력 모두 회복", "review-flee":"도주", "review-ready":"서비스 상태",
  "review-restart":"개발 서버 재기동"
};

export default function GameAdmin() {
  const [command, select] = useState("review-status");
  const [busy, setBusy] = useState(false);
  const [result, show] = useState(null);
  const server = ["review-ready","review-restart"].includes(command);
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const payload = Object.fromEntries(new FormData(event.currentTarget));
    for (const field of ["hp","step"]) if (field in payload) payload[field] = Number(payload[field]);
    if (command === "review-restart") {
      if (!window.confirm("다른 검수자의 연결도 잠시 끊깁니다. 개발 서버를 재기동할까요?")) return;
      payload.confirm = "restart-local-game";
    } else if (!["review-ready","review-status"].includes(command)) {
      const risk = command === "review-flee" ? "도주 시 체력과 전리품을 잃을 수 있습니다. " : "";
      if (!window.confirm(risk + payload.account + "에 " + commands[command] + " 명령을 적용할까요?")) return;
    }
    setBusy(true);
    show(null);
    try { show(await managementCommand("game-admin",command,payload)); }
    catch (error) { show({error:error.message}); }
    finally { setBusy(false); }
  }
  return <details>
    <summary>로컬 게임 관리자 도구</summary>
    <p>접속 중인 계정은 조회만 가능합니다. 설정 전에는 게임에서 로그아웃하세요.</p>
    <form onSubmit={submit} onChange={()=>show(null)}>
      <fieldset disabled={busy} style={{display:"flex",flexWrap:"wrap",alignItems:"center",gap:12}}>
        <legend>검수 설정</legend>
        <label>작업 <select value={command} onChange={e=>select(e.target.value)}>
          {Object.entries(commands).map(([key,label])=><option key={key} value={key}>{label}</option>)}
        </select></label>
        {!server && <label>계정 <select name="account" required defaultValue="">
          <option value="">검수 계정 선택</option>
          {Array.from({length:10},(_,n)=><option key={n}>{'test0'+n}</option>)}
        </select></label>}
        {command==="review-preset" && <label>전투 <select name="preset"><option value="guard">경비전</option><option value="pursuit">추격조전</option></select></label>}
        {command==="review-story" && <><label>장면 <input required name="sceneId" placeholder="CS-GARAM-SC0009"/></label>
          <label>단계 <input required type="number" min="1" name="step"/></label></>}
        {command==="review-map" && <label>맵 ID <input required name="mapId"/></label>}
        {command==="review-health" && <label>HP <input required name="hp" min="0" type="number"/></label>}
        {command==="review-flee" && <label>조회한 전투 ID <input required name="battleId"/></label>}
        <button type="submit">{busy?"처리 중…":"실행"}</button>
      </fieldset>
    </form>
    <div role="status">{result && <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(result,null,2)}</pre>}</div>
  </details>;
}
