"""등록·교체 테스트에서 사용하는 현행 웨이포인트 원본 쌍."""

WAYPOINT_IMAGE_PATH = 'assets/sprites/effects/waypoint/waypoint-guide-v1.png'
WAYPOINT_ANIMATION_PATH = 'assets/sprites/effects/waypoint/waypoint-guide-v1.animation.json'
WAYPOINT_RENDERER_NAME = 'waypoint-animation'


def build_waypoint_test_effect(test_effect_identifier, test_display_name):
    """테스트별 DB 식별자는 등록된 원본의 버전과 독립적으로 정한다."""
    return {
        'id': test_effect_identifier,
        'name': test_display_name,
        'image': WAYPOINT_IMAGE_PATH,
        'animation': WAYPOINT_ANIMATION_PATH,
        'renderer': WAYPOINT_RENDERER_NAME,
        'columns': 4,
        'rows': 2,
        'frames': 8,
    }
