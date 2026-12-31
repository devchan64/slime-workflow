import { registrationKind, sheetVersion, spriteAction } from './spriteSheetIds.mjs';

export const candidateVersionPattern = /^(?:(?:v1-)?r|r[0-9]{2}[.])[1-9][0-9]{0,8}$/;
const variableFrameActions = [spriteAction.ready, spriteAction.idle, spriteAction.walk];
const extendedAttackActors = ['guard', 'captain', 'pursuer'];

function validFrameCount(kind, actor, action, count) {
  if (kind !== registrationKind.monster || variableFrameActions.includes(action)) {
    return count > 0 && count <= 128;
  }
  // 인간형 적의 기존 18프레임 공격도 일반 8프레임 시트와 함께 허용한다.
  return count === 8 || (action === spriteAction.attack && extendedAttackActors.includes(actor) && count === 18);
}

export function registrationIssues({rows,disabled,monster,version,source,action,kind=registrationKind.monster,referenceBodyHeight,alignmentReviewed}){
  const frameCountValid = validFrameCount(kind, monster, action, rows.length);
  return [
    !frameCountValid && `현재 ${rows.length}프레임입니다. 프레임 수를 확인하세요.`,
    kind===registrationKind.companion && !(Number(referenceBodyHeight)>0) && '신체 기준 높이를 입력하세요.',
    kind===registrationKind.companion && !alignmentReviewed && '앵커와 신체 기준 높이를 검수하세요.',
    disabled && "프레임과 출력 설정을 확인하세요.",
    kind===registrationKind.companion && (typeof monster!=='string'||!/^[a-z][a-z0-9_-]{0,63}$/.test(monster)) &&
      '동료 ID는 영문 소문자로 시작하고 영문 소문자·숫자·밑줄·하이픈으로 64자까지 입력하세요.',
    kind===registrationKind.monster && !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(monster) && "몬스터 ID는 영문 소문자와 숫자를 사용하고 단어 사이에 하이픈을 넣을 수 있습니다.",
    ![sheetVersion.test,sheetVersion.main,sheetVersion.v1].includes(version) && !candidateVersionPattern.test(version) && "확정은 main, 테스트는 test 또는 다음 rYY.N으로 지정하세요.",
    !/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(source.trim()) && "출처는 영문이나 숫자로 시작하고 영문·숫자·점·하이픈·밑줄로 80자까지 입력하세요.",
  ].filter(Boolean);
}

// 편집표의 각 변경은 새 배열을 만든다. 검토한 시점의 표와 열 수가 모두 같아야 한다.
export function isRegistrationCurrent(review,rows,columns,reasons){
  return review?.rows===rows && review.columns===columns && !reasons.length;
}
