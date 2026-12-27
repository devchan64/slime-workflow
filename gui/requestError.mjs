// 별도 오류 코드가 없는 기존 서비스는 메시지에 포함된 설정 키로 판별한다.
const CONTENT_SERVICE_ORIGIN_KEY = "SLIME_CONTENT_SERVICE_ORIGIN";

export function isContentOriginError(serviceRequestError) {
  return typeof serviceRequestError?.message === "string"
    && serviceRequestError.message.includes(CONTENT_SERVICE_ORIGIN_KEY);
}

export function requestErrorMessage(problem) {
  if (isContentOriginError(problem)) {
    return "콘텐츠 서비스 주소가 설정되지 않았거나 유효하지 않습니다. 서비스 설정을 확인하세요.";
  }
  if (problem instanceof TypeError && /fetch|network|load failed/i.test(problem.message || "")) {
    return "서버에 연결할 수 없습니다. 연결 상태를 확인하세요.";
  }
  return problem?.message || "요청을 처리할 수 없습니다. 다시 시도하세요.";
}

// 기존 맵 편집 API는 별도 오류 코드 없이 문구에 원인과 대상 맵을 담는다.
const MISSING_MAP_NAME_DOCUMENT = /DB 맵 문서가 없습니다: map_names\/([a-z][a-z0-9-]*)\.yaml/;
const UNCHANGED_BILLBOARD_MESSAGE = "변경 없는 에셋은 제외하세요";

export function billboardPreviewError(serviceRequestError) {
  const currentErrorMessage = requestErrorMessage(serviceRequestError);
  const missingMapName = currentErrorMessage.match(MISSING_MAP_NAME_DOCUMENT);
  if (missingMapName) {
    return `사용 맵 ‘${missingMapName[1]}’의 이름 문서가 없어 배치 영향을 검토할 수 없습니다. 입력값은 유지됩니다. 사용 맵 등록 정보를 확인한 뒤 다시 검토하거나 편집을 취소하세요.`;
  }
  if (currentErrorMessage.includes(UNCHANGED_BILLBOARD_MESSAGE)) {
    return "반올림 후 기존 값과 같아 변경할 내용이 없습니다. 다른 값을 입력하거나 편집을 취소하세요.";
  }
  return currentErrorMessage;
}
