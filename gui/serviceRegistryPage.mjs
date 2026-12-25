// hermes-service-registration의 요청 한도와 화면의 페이지 이동 단위를 맞춘다.
export const SERVICES_PER_PAGE = 10;

function isServiceNameList(serviceNameList) {
  return Array.isArray(serviceNameList) && serviceNameList.every(serviceNameValue => typeof serviceNameValue === "string");
}

function isRestrictionList(serviceRestrictionList) {
  return Array.isArray(serviceRestrictionList) && serviceRestrictionList.every(serviceRestrictionEntry =>
    typeof serviceRestrictionEntry?.command === "string"
    && typeof (serviceRestrictionEntry.reason ?? serviceRestrictionEntry.note) === "string"
  );
}

function isServiceRegistration(serviceRegistrationRow) {
  return typeof serviceRegistrationRow?.service === "string"
    && isServiceNameList(serviceRegistrationRow.commands)
    && isServiceNameList(serviceRegistrationRow.hermes_links)
    && isRestrictionList(serviceRegistrationRow.gateway_blocked)
    && isRestrictionList(serviceRegistrationRow.known_service_blocked)
    && isRestrictionList(serviceRegistrationRow.conditional_limitations);
}

// 다음 페이지가 있으면 반드시 한 행 이상 전진해야 한다. 마지막 페이지는 전체 건수에서 끝난다.
export function isServiceRegistryPage(servicePageResponse, requestedPageOffset) {
  if (!servicePageResponse || servicePageResponse.offset !== requestedPageOffset) return false;
  const {services, total, note, next_offset: nextPageOffset} = servicePageResponse;
  if (note != null && typeof note !== "string") return false;
  if (!Number.isInteger(total) || total < 0) return false;
  if (!Array.isArray(services) || services.length > SERVICES_PER_PAGE) return false;
  if (!services.every(isServiceRegistration)) return false;

  const pageEndOffset = requestedPageOffset + services.length;
  if (nextPageOffset === null) return pageEndOffset === total;
  return services.length > 0 && nextPageOffset === pageEndOffset && pageEndOffset < total;
}
