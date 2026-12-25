import {managementCommandIds, managementServiceIds} from './managementIds.mjs';
import {managementRequestPaths} from './managementPaths.mjs';

export const KIMODO_RECEIPT_UNCERTAIN = '접수 여부를 확인할 수 없습니다. 접수 상태를 조회해 주세요.';

// 서버가 검토한 JSON을 다시 직렬화하면 1.0이 1로 바뀌어 원본 확인에 실패한다.
// 접수 및 양도 필드만 인코딩하고 검토된 요청 본문은 그대로 전달한다.
export async function submitReviewedKimodoRequest(registeredCommandId, requestMetadataFields, reviewedRequestJson) {
  const encodedMetadataFields = JSON.stringify(requestMetadataFields).slice(1, -1);
  const encodedCommandHeader = JSON.stringify({
    service: managementServiceIds.hermesAgent,
    command: registeredCommandId,
  }).slice(0, -1);
  const gatewayHttpResponse = await fetch(managementRequestPaths.command, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: `${encodedCommandHeader},"payload":{${encodedMetadataFields},"request":${reviewedRequestJson}}}`,
  });
  const gatewayCommandResult = await gatewayHttpResponse.json();
  if (gatewayHttpResponse.ok) return gatewayCommandResult;
  if (registeredCommandId === managementCommandIds.hermesDelegateKimodo) throw new Error(KIMODO_RECEIPT_UNCERTAIN);
  throw new Error(gatewayCommandResult.error || gatewayCommandResult.detail || 'GPU 양도 요청을 확인할 수 없습니다.');
}
