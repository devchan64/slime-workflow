#!/usr/bin/env python3
"""에셋 저장소의 등록 맵으로 검수 서버용 패키지를 만든다."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse
import sys

WORKFLOW_ROOT = Path(__file__).resolve().parents[1]
def load_map_render_profiles():
    import yaml
    profile_record_values = yaml.safe_load((WORKFLOW_ROOT/'gui/ui/map/config/render-profiles.yaml').read_text())
    if not isinstance(profile_record_values,dict) or set(profile_record_values)!={'schema_version','field','town','wall_height','character_height','block_height'} or profile_record_values['schema_version']!=1:
        raise ValueError('맵 렌더링 프로필 형식 오류')
    for profile_kind_name in ('field','town'):
        profile_size_record = profile_record_values[profile_kind_name]
        if set(profile_size_record)!={'tile_width','tile_height'} or any(type(size_value) is not int or size_value<=0 for size_value in profile_size_record.values()) or profile_size_record['tile_width']!=2*profile_size_record['tile_height']:
            raise ValueError('맵 타일은 양의 정수 2:1 크기여야 합니다.')
    if any(type(profile_record_values[metric_name]) is not int or profile_record_values[metric_name] <= 0
           for metric_name in ('wall_height', 'character_height', 'block_height')):
        raise ValueError('벽·캐릭터·블록 높이 기준은 양의 정수여야 합니다.')
    return profile_record_values

load_map_render_profiles()

sys.path.insert(0, str(WORKFLOW_ROOT))


def build_map_review(map_path=None, output_root=None):
    from workflow.build_block_map_review import build_block_map_review
    if map_path is not None:
        raise ValueError('로컬 맵 사본 입력은 폐기되었습니다. 에셋 저장소의 등록 맵을 사용하세요.')
    selected_output_directory = output_root or WORKFLOW_ROOT / '.tmp/test/map-review' / datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')
    return build_block_map_review(selected_output_directory)


def run_map_review_build_command():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--map', type=Path)
    parser.add_argument('--output', type=Path)
    arguments = parser.parse_args()
    print(build_map_review(arguments.map, arguments.output))


if __name__ == '__main__':
    run_map_review_build_command()
