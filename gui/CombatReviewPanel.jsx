import React,{useEffect,useState} from "react";
import {managementCommand} from "./managementCommand.js";
import {HERMES_AGENT_SERVICE, COMBAT_REVIEW_COMMAND} from "./hermesQueryCommands.mjs";
import {REVIEW_ACCOUNT_NAMES} from "./ui/game_admin/reviewCommands.mjs";
import ResultTable from "./ResultTable.jsx";
import {requestErrorMessage} from "./requestError.mjs";

const reviewIssueLabels = {
  LEGACY_ID:"구형 ID", UNKNOWN_SKILL:"미등록 스킬", UNKNOWN_EQUIPMENT:"미등록 장비",
  UNKNOWN_ACTION:"미등록 액션", REFERENCE_CONFLICT:"참조 충돌", INVALID_SNAPSHOT:"사본 형식 오류",
  UNLEARNED_SLOT:"미보유 스킬 등록", EQUIPMENT_MISMATCH:"장비 원장 불일치",
  WEAPON_MISMATCH:"무기 불일치", SLOT_MISSING:"검술 슬롯 미등록", SKILL_UNLEARNED:"공격 스킬 미습득",
  NOT_YOUR_TURN:"다른 유닛의 턴", ALREADY_ACTED:"공격 완료", INSUFFICIENT_AP:"AP 부족",
  NO_TARGET:"사거리 내 대상 없음", PREPARING:"전투 준비 중",
  WEAPON_BROKEN:"무기 파손", DATA_MISMATCH:"전투 데이터 불일치"
};
function summarizeReviewIssues(currentIssueCodes) {
  return currentIssueCodes.map(currentIssueCode =>
    Object.hasOwn(reviewIssueLabels, currentIssueCode) ? reviewIssueLabels[currentIssueCode] : currentIssueCode
  ).join(" · ") || "이상 없음";
}

export default function CombatReviewPanel(){
  const [selectedAccountName,setSelectedAccountName]=useState("");
  const [currentReviewResult,setCurrentReviewResult]=useState(null);
  const [currentReviewError,setCurrentReviewError]=useState("");
  const [reviewRequestNumber,setReviewRequestNumber]=useState(0);
  useEffect(() => {
    if (!selectedAccountName) return;
    const reviewRequestController = new AbortController();
    const reviewRequestSignal = reviewRequestController.signal;

    // 계정 전환과 같은 계정 재조회 모두 이전 진단의 성공·실패를 무시한다.
    async function loadCombatReview() {
      try {
        const receivedReviewResult = await managementCommand(
          HERMES_AGENT_SERVICE, COMBAT_REVIEW_COMMAND, {account: selectedAccountName}, {signal: reviewRequestSignal}
        );
        if (!Array.isArray(receivedReviewResult?.issues) || !Array.isArray(receivedReviewResult?.saves)) {
          throw new Error("전투 진단 결과 형식을 확인하세요.");
        }
        if (!reviewRequestSignal.aborted) setCurrentReviewResult(receivedReviewResult);
      } catch (reviewRequestError) {
        if (!reviewRequestSignal.aborted) setCurrentReviewError(requestErrorMessage(reviewRequestError));
      }
    }

    void loadCombatReview();
    return () => reviewRequestController.abort();
  }, [selectedAccountName, reviewRequestNumber]);

  function requestAccountReview(nextAccountName){
    setCurrentReviewResult(null);
    setCurrentReviewError("");
    setSelectedAccountName(nextAccountName);
    setReviewRequestNumber(previousRequestNumber=>previousRequestNumber+1);
  }
  const activeBattleSnapshot=currentReviewResult?.currentBattle;
  const latestAttackRecord=activeBattleSnapshot?.lastAttack;
  return <section>
    <p>장비와 슬롯으로 생성되는 액션을 현재 전투 사본과 비교합니다. 턴을 진행한 뒤 다시 조회하면 최신 공격 결과를 확인할 수 있습니다.</p>
    <label>검수 계정 <select value={selectedAccountName} onChange={accountChangeEvent=>requestAccountReview(accountChangeEvent.target.value)}>
      <option value="">계정 선택</option>
      {REVIEW_ACCOUNT_NAMES.map(reviewAccountName=><option key={reviewAccountName}>{reviewAccountName}</option>)}
    </select></label>{" "}
    <button disabled={!selectedAccountName} onClick={()=>requestAccountReview(selectedAccountName)}>다시 조회</button>
    {currentReviewError && <p role="alert">{currentReviewError}</p>}
    {selectedAccountName && !currentReviewError && !currentReviewResult && <p role="status">진단 중…</p>}
    {currentReviewResult && <>
      <h2>{selectedAccountName} · 전투 진단</h2>
      <p role="status">{summarizeReviewIssues([...currentReviewResult.issues,...(currentReviewResult.blocker?[currentReviewResult.blocker]:[])])}</p>
      {currentReviewResult.skills && <>
        <ResultTable table={{title:"장착 장비", columns:["부위","장비 ID","내구도"],emptyMessage:"장착 장비 없음",
          rows:currentReviewResult.equipment.map(equippedItemRecord=>[equippedItemRecord.slot,equippedItemRecord.definition,equippedItemRecord.durability+" / "+equippedItemRecord.maximum])}}/>
        <ResultTable table={{title:"습득 스킬", columns:["스킬 ID","레벨","전투 슬롯"],
          rows:Object.entries(currentReviewResult.skills).map(([currentSkillIdentifier,currentSkillLevel])=>
            [currentSkillIdentifier,currentSkillLevel,currentReviewResult.slots.indexOf(currentSkillIdentifier)+1 || "미등록"])}}/>
        <ResultTable table={{title:"새 전투 액션",summary:currentReviewResult.basic?"기본 공격 사용":"기본 공격 미사용",columns:["동작","액션 ID","필요 AP"],
          rows:currentReviewResult.actions.map(currentActionRecord=>[currentActionRecord.name,currentActionRecord.id,currentActionRecord.ap])}}/>
      </>}
      <h3>현재 전투</h3>
      {activeBattleSnapshot?.turn!=null && <p>턴 {activeBattleSnapshot.turn} · 남은 AP {activeBattleSnapshot.ap ?? "—"} · {activeBattleSnapshot.blocker ? summarizeReviewIssues([activeBattleSnapshot.blocker]) : "공격 가능"}</p>}
      {latestAttackRecord && <p>최근 공격 · 턴 {latestAttackRecord.turnId} · {latestAttackRecord.actionId ?? "기본 공격"} · 피해 {latestAttackRecord.damage} · 소모 AP {latestAttackRecord.apCost ?? "—"}</p>}
      {activeBattleSnapshot ? <p>{activeBattleSnapshot.actions.join(", ") || "스킬 액션 없음"} · {summarizeReviewIssues(activeBattleSnapshot.issues)}</p> : <p>참가 중인 전투 없음</p>}
      <ResultTable table={{title:"저장 슬롯",columns:["슬롯","참조 검사"],rows:currentReviewResult.saves.map(currentSaveRecord=>[currentSaveRecord.slot,summarizeReviewIssues(currentSaveRecord.issues)])}}/>
    </>}
  </section>;
}
