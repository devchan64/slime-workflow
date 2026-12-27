"""건물 표시 및 편집에서 사용하는 식별자와 명령."""
import re

WARD_TOWER_KIND = 'ward-tower'
WARD_TOWER_TEXTURE = 'ward-tower-v1'
REGISTER_BUILDING = 'register'
RETIRE_BUILDING = 'retire'
BUILDING_IMAGE_FORMAT = 'PNG'

TOWN_BUILDING_PATTERN = r'town-[a-z0-9-]+-v[1-9][0-9]*'
# 공용 결계탑은 표시 속성만 편집할 수 있고 이미지 교체 대상에서는 제외한다.
BUILDING_TEXTURE_PATTERN = rf'(?:{TOWN_BUILDING_PATTERN}|{re.escape(WARD_TOWER_TEXTURE)})'
BUILDING_PATH_PATTERN = rf'assets/buildings/{BUILDING_TEXTURE_PATTERN}\.png'
