"""검수 서버에서 종료된 도구의 과거 URL과 쿼리 이름을 함께 판정한다."""
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit


REVIEW_TOOL_QUERY_KEY = 'tool'


@dataclass(frozen=True)
class RetiredReviewTool:
    retirement_notice_text: str
    retired_tool_ids: tuple[str, ...]
    retired_entry_paths: tuple[str, ...] = ()
    retired_path_prefixes: tuple[str, ...] = ()
    exact_request_paths: tuple[str, ...] = ()


# 여러 도구가 동시에 지정되면 기존 응답 순서를 유지한다. 마지막 그룹은 끝의 슬래시도 경로 계약에 포함한다.
RETIRED_REVIEW_TOOLS = (
    RetiredReviewTool(
        'Pose transfer has been retired.', ('pose-transfer-generator',),
        ('/pose-transfer',), ('/pose-transfer/', '/management/frame/pose-transfer-generator'),
    ),
    RetiredReviewTool(
        'HY-Motion has been retired. Use Kimodo.', ('hy-motion-generator',),
        ('/hy-motion-generator',), ('/hy-motion-generator/', '/management/frame/hy-motion-generator'),
    ),
    RetiredReviewTool(
        'MoMask has been retired. Use Kimodo.', ('momask-generator',),
        ('/momask-generator',), ('/momask-generator/', '/management/frame/momask-generator'),
    ),
    RetiredReviewTool(
        'This animation generator has been retired. Use VNCCS pose transfer.', ('character-animation',),
        ('/character-animation', '/management/frame/character-animation'), ('/management/frame/character-animation/',),
    ),
    RetiredReviewTool(
        'Character review page has been retired.', ('character-review',),
        ('/management/frame/character-review',), ('/management/frame/character-review/',),
    ),
    RetiredReviewTool(
        'This editor has been retired.', ('sprite-editor',),
        ('/character-animation/sprite-editor', '/management/frame/sprite-editor'),
    ),
    RetiredReviewTool(
        'This generator has been retired.',
        ('image-generator', 'three-reference-generator', 'floor-tile-generator', 'seamless-tile-generator'),
        retired_path_prefixes=(
            '/management/frame/image-generator/', '/management/frame/three-reference-generator/',
            '/management/frame/floor-tile-generator/', '/management/frame/seamless-tile-generator/',
        ),
        exact_request_paths=('/image-generation/', '/image-generation-2511/', '/floor-tile-generator/', '/seamless-tile-generator/'),
    ),
)


def retired_review_notice(requested_review_url: str) -> str | None:
    review_url_parts = urlsplit(requested_review_url)
    requested_tool_ids = parse_qs(review_url_parts.query).get(REVIEW_TOOL_QUERY_KEY, [])
    requested_review_path = review_url_parts.path
    normalized_entry_path = requested_review_path.rstrip('/')
    for retired_tool_record in RETIRED_REVIEW_TOOLS:
        if (
            normalized_entry_path in retired_tool_record.retired_entry_paths
            or requested_review_path.startswith(retired_tool_record.retired_path_prefixes)
            or requested_review_path in retired_tool_record.exact_request_paths
            or any(tool_identifier_value in requested_tool_ids for tool_identifier_value in retired_tool_record.retired_tool_ids)
        ):
            return retired_tool_record.retirement_notice_text
    return None
