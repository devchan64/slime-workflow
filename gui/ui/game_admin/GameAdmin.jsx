import React, {useState} from "react";
import {
  GAME_REVIEW_COMMANDS, REVIEW_ACCOUNT_NAMES, REVIEW_BATTLE_PRESETS, prepareReviewPayload, sendReviewCommand,
} from "./reviewCommands.mjs";

const availableReviewCommands = Object.values(GAME_REVIEW_COMMANDS);

export default function GameAdmin() {
  const [selectedReviewCommand, selectReviewCommand] = useState(GAME_REVIEW_COMMANDS.status);
  const [isCommandPending, setCommandPending] = useState(false);
  const [reviewCommandResult, showCommandResult] = useState(null);

  async function submitReviewCommand(reviewFormEvent) {
    reviewFormEvent.preventDefault();
    if (isCommandPending) return;
    const reviewCommandPayload = prepareReviewPayload(
      selectedReviewCommand, new FormData(reviewFormEvent.currentTarget), confirmationMessageText => window.confirm(confirmationMessageText)
    );
    if (!reviewCommandPayload) return;

    setCommandPending(true);
    showCommandResult(null);
    try {
      showCommandResult(await sendReviewCommand(selectedReviewCommand, reviewCommandPayload));
    } catch (reviewCommandError) {
      showCommandResult({error: reviewCommandError.message});
    } finally {
      setCommandPending(false);
    }
  }

  return <details>
    <summary>로컬 게임 관리자 도구</summary>
    <p>접속 중인 계정은 조회만 가능합니다. 설정 전에는 게임에서 로그아웃하세요.</p>
    <form onSubmit={submitReviewCommand} onChange={() => showCommandResult(null)}>
      <fieldset disabled={isCommandPending} style={{display:"flex",flexWrap:"wrap",alignItems:"center",gap:12}}>
        <legend>검수 설정</legend>
        <label>작업 <select value={selectedReviewCommand.id} onChange={commandSelectEvent => {
          const nextReviewCommand = availableReviewCommands.find(reviewCommandEntry =>
            reviewCommandEntry.id === commandSelectEvent.target.value
          );
          if (nextReviewCommand) selectReviewCommand(nextReviewCommand);
        }}>
          {availableReviewCommands.map(reviewCommandEntry =>
            <option key={reviewCommandEntry.id} value={reviewCommandEntry.id}>{reviewCommandEntry.label}</option>
          )}
        </select></label>
        {!selectedReviewCommand.serverOnly && <label>계정 <select name="account" required defaultValue="">
          <option value="">검수 계정 선택</option>
          {REVIEW_ACCOUNT_NAMES.map(reviewAccountName => <option key={reviewAccountName}>{reviewAccountName}</option>)}
        </select></label>}
        {selectedReviewCommand === GAME_REVIEW_COMMANDS.preset && <label>전투 <select name="preset">
          {Object.entries(REVIEW_BATTLE_PRESETS).map(([battlePresetId, battlePresetLabel]) =>
            <option key={battlePresetId} value={battlePresetId}>{battlePresetLabel}</option>
          )}
        </select></label>}
        {selectedReviewCommand === GAME_REVIEW_COMMANDS.story && <><label>장면 <input required name="sceneId" placeholder="CS-GARAM-SC0009"/></label>
          <label>단계 <input required type="number" min="1" name="step"/></label></>}
        {selectedReviewCommand === GAME_REVIEW_COMMANDS.map && <label>맵 ID <input required name="mapId"/></label>}
        {selectedReviewCommand === GAME_REVIEW_COMMANDS.health && <label>HP <input required name="hp" min="0" type="number"/></label>}
        {selectedReviewCommand === GAME_REVIEW_COMMANDS.flee && <label>조회한 전투 ID <input required name="battleId"/></label>}
        <button type="submit">{isCommandPending?"처리 중…":"실행"}</button>
      </fieldset>
    </form>
    <div role="status">{reviewCommandResult && <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(reviewCommandResult,null,2)}</pre>}</div>
  </details>;
}
