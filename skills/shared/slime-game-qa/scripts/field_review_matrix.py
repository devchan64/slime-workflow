"""도시·야외 원장과 월드맵을 대조해 네 방향 검수용 빈 CSV를 출력한다."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import sys

import yaml


MAP_LEDGER_DIRECTORIES = {"town": "cities", "field": "outdoor"}
WORKSPACE_MAP_LEDGER = Path(__file__).resolve().parents[5] / "slime-assets/ledger/maps"
WORLD_MAP_FILENAME = "world-map.yaml"
WORLD_MAP_DIRECTORY = "world"
WORLD_MAP_DATA_KEY = "data"
WORLD_MAP_ENTRIES_KEY = "maps"
REVIEW_CAMERA_ANGLES = (0, 90, 180, 270)
REVIEW_RECORD_COLUMNS = (
    "종류", "지도ID", "원장파일SHA256", "월드맵등록", "시점", "관찰칸", "사전계산",
    "검수화면근거", "게임화면근거", "판정", "차이와조치", "재검근거",
)


def collect_review_rows(map_ledger_root: Path, selected_map_ids: list[str]) -> list[tuple]:
    """양쪽 목록의 차이는 별도로 알리고, 잘못된 범위로 빈 검수표를 만들지 않는다."""
    world_map_path = map_ledger_root / WORLD_MAP_DIRECTORY / WORLD_MAP_FILENAME
    world_map_ids = set(yaml.safe_load(world_map_path.read_bytes())[WORLD_MAP_FILENAME][WORLD_MAP_DATA_KEY][WORLD_MAP_ENTRIES_KEY])
    available_map_ids = set()
    review_matrix_rows = []
    for map_review_kind, map_directory_name in MAP_LEDGER_DIRECTORIES.items():
        map_file_paths = sorted((map_ledger_root / map_directory_name).glob("*.yaml"))
        if not map_file_paths:
            raise ValueError(f"지도 원장이 없습니다. {map_directory_name}")
        for map_file_path in map_file_paths:
            current_map_id = map_file_path.stem
            available_map_ids.add(current_map_id)
            if selected_map_ids and current_map_id not in selected_map_ids:
                continue
            map_file_hash = sha256(map_file_path.read_bytes()).hexdigest()
            for camera_angle_degrees in REVIEW_CAMERA_ANGLES:
                review_matrix_rows.append((
                    map_review_kind, current_map_id, map_file_hash, current_map_id in world_map_ids,
                    camera_angle_degrees, "", "", "", "", "미판정", "", "",
                ))
    missing_map_ids = set(selected_map_ids) - available_map_ids
    if missing_map_ids:
        raise ValueError(f"원장에 없는 요청 지도 {sorted(missing_map_ids)}")
    if world_map_ids != available_map_ids:
        print(f"월드맵에만 있음 {sorted(world_map_ids - available_map_ids)}, "
              f"배치 원장에만 있음 {sorted(available_map_ids - world_map_ids)}", file=sys.stderr)
    return review_matrix_rows


def print_review_matrix() -> None:
    review_argument_parser = argparse.ArgumentParser(description=__doc__)
    review_argument_parser.add_argument("map_ids", nargs="*", help="생략하면 전체 지도")
    requested_map_ids = review_argument_parser.parse_args().map_ids
    try:
        review_matrix_rows = collect_review_rows(WORKSPACE_MAP_LEDGER, requested_map_ids)
    except (OSError, ValueError, KeyError, yaml.YAMLError) as review_input_error:
        review_argument_parser.error(str(review_input_error))
    review_csv_writer = csv.writer(sys.stdout, lineterminator="\n")
    review_csv_writer.writerow(REVIEW_RECORD_COLUMNS)
    review_csv_writer.writerows(review_matrix_rows)


if __name__ == "__main__":
    print_review_matrix()
