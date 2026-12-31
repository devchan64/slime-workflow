"""도시·야외 원장과 월드맵을 대조해 네 방향 검수용 CSV를 만들거나 기존 검수 기록을 확인한다."""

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
REVIEW_PENDING_RESULT = "미판정"
OPEN_REVIEW_RESULTS = {REVIEW_PENDING_RESULT, "재검 대기", "차이"}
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
                    camera_angle_degrees, "", "", "", "", REVIEW_PENDING_RESULT, "", "",
                ))
    missing_map_ids = set(selected_map_ids) - available_map_ids
    if missing_map_ids:
        raise ValueError(f"원장에 없는 요청 지도 {sorted(missing_map_ids)}")
    if world_map_ids != available_map_ids:
        print(f"월드맵에만 있음 {sorted(world_map_ids - available_map_ids)}, "
              f"배치 원장에만 있음 {sorted(available_map_ids - world_map_ids)}", file=sys.stderr)
    return review_matrix_rows


def check_review_evidence(review_matrix_rows: list[tuple], review_csv_path: Path) -> list[str]:
    """관찰 지점마다 자료의 최신성과 기록 누락만 검사한다. 자유 서술 판정의 의미는 사람이 확인한다."""
    expected_map_views = {
        (map_review_kind, map_record_id, str(camera_angle_degrees)): (map_file_hash, str(world_map_member))
        for map_review_kind, map_record_id, map_file_hash, world_map_member, camera_angle_degrees, *_ in review_matrix_rows
    }
    missing_map_views = set(expected_map_views)
    review_evidence_issues = []
    with review_csv_path.open(encoding="utf-8-sig", newline="") as review_input_file:
        review_csv_reader = csv.reader(review_input_file, strict=True)
        if tuple(next(review_csv_reader, [])) != REVIEW_RECORD_COLUMNS:
            raise ValueError("검수표 열 이름과 순서를 확인하세요.")
        for review_input_row in review_csv_reader:
            current_line_number = review_csv_reader.line_num
            if len(review_input_row) != len(REVIEW_RECORD_COLUMNS):
                raise ValueError(f"{current_line_number}행의 열 수가 다릅니다.")
            normalized_review_fields = [review_field_text.strip() for review_field_text in review_input_row]
            map_review_kind, map_record_id, map_file_hash, world_map_member, camera_angle_degrees = normalized_review_fields[:5]
            recorded_review_result = normalized_review_fields[9]
            current_map_view = (map_review_kind, map_record_id, camera_angle_degrees)
            current_row_label = f"{current_line_number}행 {map_review_kind} {map_record_id} {camera_angle_degrees}°"
            if current_map_view not in expected_map_views:
                review_evidence_issues.append(f"{current_row_label} 범위 밖")
                continue
            missing_map_views.discard(current_map_view)
            if expected_map_views[current_map_view] != (map_file_hash, world_map_member):
                review_evidence_issues.append(f"{current_row_label} 원장 또는 월드맵 등록 변경")
            for evidence_field_name, evidence_field_value in zip(
                REVIEW_RECORD_COLUMNS[5:10], normalized_review_fields[5:10], strict=True,
            ):
                if not evidence_field_value:
                    review_evidence_issues.append(f"{current_row_label} {evidence_field_name} 누락")
            if recorded_review_result in OPEN_REVIEW_RESULTS:
                review_evidence_issues.append(f"{current_row_label} {recorded_review_result}")
    for map_review_kind, map_record_id, camera_angle_degrees in sorted(missing_map_views):
        review_evidence_issues.append(f"{map_review_kind} {map_record_id} {camera_angle_degrees}° 행 누락")
    return review_evidence_issues


def print_review_matrix() -> None:
    review_argument_parser = argparse.ArgumentParser(description=__doc__)
    review_argument_parser.add_argument("map_ids", nargs="*", help="생략하면 전체 지도")
    review_argument_parser.add_argument("--check", type=Path, help="기존 CSV의 시점·원장·근거 누락 확인")
    review_cli_arguments = review_argument_parser.parse_args()
    try:
        review_matrix_rows = collect_review_rows(WORKSPACE_MAP_LEDGER, review_cli_arguments.map_ids)
        if review_cli_arguments.check:
            review_evidence_issues = check_review_evidence(review_matrix_rows, review_cli_arguments.check)
            for current_review_issue in review_evidence_issues:
                print(current_review_issue, file=sys.stderr)
            print(f"대상 {len(review_matrix_rows)}시점 · 확인 필요 {len(review_evidence_issues)}건 · 화면 내용은 별도 판정")
            if review_evidence_issues:
                raise SystemExit(1)
            return
    except (OSError, ValueError, KeyError, csv.Error, yaml.YAMLError) as review_input_error:
        review_argument_parser.error(str(review_input_error))
    review_csv_writer = csv.writer(sys.stdout, lineterminator="\n")
    review_csv_writer.writerow(REVIEW_RECORD_COLUMNS)
    review_csv_writer.writerows(review_matrix_rows)


if __name__ == "__main__":
    print_review_matrix()
