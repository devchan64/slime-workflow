import {managementCommand} from "../../managementCommand.js";

const GAME_ADMIN_SERVICE = "game-admin";
const LOCAL_RESTART_CONFIRMATION = "restart-local-game";
const REVIEW_ACCOUNT_PREFIX = "test0";
export const REVIEW_ACCOUNT_NAMES = Array.from({length: 10}, (_, reviewAccountIndex) =>
  REVIEW_ACCOUNT_PREFIX + reviewAccountIndex
);

export const REVIEW_BATTLE_PRESETS = {guard: "경비전", pursuit: "추격조전"};

// 입력 필드와 확인 절차를 선택할 때도 같은 명령 정의를 참조한다.
export const GAME_REVIEW_COMMANDS = {
  status: {id: "review-status", label: "상태 조회", readOnly: true},
  preset: {id: "review-preset", label: "창고 전투 준비"},
  story: {id: "review-story", label: "장면 이동"},
  restore: {id: "review-restore", label: "원래 스토리 복구"},
  map: {id: "review-map", label: "맵 이동"},
  health: {id: "review-health", label: "HP 지정"},
  heal: {id: "review-heal", label: "체력 모두 회복"},
  flee: {id: "review-flee", label: "도주", warning: "도주 시 체력과 전리품을 잃을 수 있습니다. "},
  ready: {id: "review-ready", label: "서비스 상태", serverOnly: true, readOnly: true},
  restart: {id: "review-restart", label: "개발 서버 재기동", serverOnly: true},
};

// 취소하면 요청을 만들지 않는다. 재기동 확인값은 사용자가 동의한 뒤에만 추가한다.
export function prepareReviewPayload(selectedReviewCommand, submittedFormFields, confirmReviewAction) {
  const reviewCommandPayload = Object.fromEntries(submittedFormFields);
  if (Object.hasOwn(reviewCommandPayload, "hp")) reviewCommandPayload.hp = Number(reviewCommandPayload.hp);
  if (Object.hasOwn(reviewCommandPayload, "step")) reviewCommandPayload.step = Number(reviewCommandPayload.step);
  if (selectedReviewCommand.readOnly) return reviewCommandPayload;

  if (selectedReviewCommand === GAME_REVIEW_COMMANDS.restart) {
    if (!confirmReviewAction("다른 검수자의 연결도 잠시 끊깁니다. 개발 서버를 재기동할까요?")) return null;
    return {confirm: LOCAL_RESTART_CONFIRMATION};
  }

  const accountChangeQuestion = `${reviewCommandPayload.account}에 ${selectedReviewCommand.label} 명령을 적용할까요?`;
  return confirmReviewAction((selectedReviewCommand.warning ?? "") + accountChangeQuestion)
    ? reviewCommandPayload : null;
}

export function sendReviewCommand(selectedReviewCommand, reviewCommandPayload) {
  return managementCommand(GAME_ADMIN_SERVICE, selectedReviewCommand.id, reviewCommandPayload);
}
