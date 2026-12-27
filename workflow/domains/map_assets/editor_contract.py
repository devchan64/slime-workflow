"""맵 편집기 검증 토큰과 도시 배치 문서의 저장 계약."""

PREVIEW_TOKEN_FIELD = 'token'
CITY_PROPERTIES_FIELD = 'properties'
CITY_PLAN_AVAILABLE = 'available'
CITY_PLAN_UNAVAILABLE = 'unavailable'
FACILITY_KIND = 'facility'
RESIDENCE_KIND = 'residence'

CITY_MANAGEMENT_PREFIX = 'config.city-layouts.'


def city_management_id(city_id: str) -> str:
    return CITY_MANAGEMENT_PREFIX + city_id
