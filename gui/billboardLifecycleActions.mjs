import { managementCommandIds } from './managementIds.mjs';

// 화면의 검토 종류와 최종 실행 명령은 서로 다른 값이다.
export const billboardActionKinds = Object.freeze({ resize: 'resize', retire: 'retire' });

export function billboardActionCommand(kind) {
  if (kind === billboardActionKinds.retire) return managementCommandIds.assetRetire;
  if (kind === billboardActionKinds.resize) return managementCommandIds.resize;
  throw new Error('검토한 빌보드 작업 종류를 확인하세요.');
}
