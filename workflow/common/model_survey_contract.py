"""모델 저장소 관측 기록의 링크 상태와 파일 내용 비교 결과."""

LINK_PRESENT = 'present'
LINK_MISSING = 'missing'
LINK_OUTSIDE = 'outside'
LINK_UNKNOWN = 'unknown'
CONTENT_MATCHES = 'matches'
CONTENT_DIFFERENT = 'different'
CONTENT_UNAVAILABLE = 'unavailable'

LINK_STATES = (LINK_PRESENT, LINK_MISSING, LINK_OUTSIDE, LINK_UNKNOWN)
CONTENT_STATES = (CONTENT_MATCHES, CONTENT_DIFFERENT, CONTENT_UNAVAILABLE)

# 현재 파일의 장치·아이노드·크기·시각은 과거 내용 비교 결과와 독립적으로 확인한다.
IDENTITY_MATCHES = 'matches'
IDENTITY_CHANGED = 'changed'
IDENTITY_UNAVAILABLE = 'unavailable'
