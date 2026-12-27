import {requestErrorMessage} from './requestError.mjs';

export const folderAction = Object.freeze({open:'open', inspect:'inspect'});
export const FOLDER_ENDPOINT = '/management/record-folder/';

// 열기 요청은 응답이 없어도 이미 실행됐을 수 있으므로 재시도를 유도하지 않는다.
export function folderFailure(action, timedOut, problem) {
  if (action === folderAction.open) {
    const notice = '폴더 열기 결과를 확인하지 못했습니다. 이미 열렸는지 확인하세요.';
    return timedOut ? notice : notice + ' ' + requestErrorMessage(problem);
  }
  return timedOut ? '폴더 경로 조회 시간이 초과됐습니다. 다시 확인하세요.' : requestErrorMessage(problem);
}
