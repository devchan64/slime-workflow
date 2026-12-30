"""MCP 검수 자료를 만들고 확인한 내용과 일치하는 답변만 기존 확정 명령에 전달한다."""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat

from . import report_review as review

REVIEW_TOKEN_FIELD = 'review_token'
REPORT_COMPARISON_FIELD = 'comparison'
REPORT_DECISION_FIELD = 'decision'
REPORT_ITEM_IDENTIFIER = 'id'
HOLD_REVIEW_DECISION = 'hold'
COMPARISON_FILE_LIMIT = 16 * 1024 * 1024
WEBP_RIFF_SIGNATURE = b'RIFF'
WEBP_FORMAT_SIGNATURE = b'WEBP'


def read_comparison_image(image_file_path: Path) -> bytes:
    """검수 폴더에서 확인한 경로만 읽고 비정상 파일은 이미지로 내보내지 않는다."""
    image_file_descriptor = os.open(image_file_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(image_file_descriptor, 'rb') as image_file_stream:
        if not stat.S_ISREG(os.fstat(image_file_stream.fileno()).st_mode):
            raise ValueError('일반 이미지 파일이 아닙니다.')
        image_file_bytes = image_file_stream.read(COMPARISON_FILE_LIMIT + 1)
    if (len(image_file_bytes) > COMPARISON_FILE_LIMIT or len(image_file_bytes) < 20
            or image_file_bytes[:4] != WEBP_RIFF_SIGNATURE or image_file_bytes[8:12] != WEBP_FORMAT_SIGNATURE
            or int.from_bytes(image_file_bytes[4:8], 'little') + 8 != len(image_file_bytes)):
        raise ValueError('비교 이미지의 WebP 형식과 크기(최대 16 MiB)를 확인하세요.')
    return image_file_bytes


def inspect_report_item(current_review_report: dict, current_review_item: dict) -> tuple[dict, dict]:
    """문항과 메모, 실제 첨부 바이트를 묶어 확인한다. 다른 문항의 답변은 영향을 주지 않는다."""
    current_report_id = current_review_report['report_id']
    current_item_id = current_review_item[REPORT_ITEM_IDENTIFIER]
    local_comparison_fields = review.comparison_fields(current_report_id, current_item_id)
    reported_comparison_fields = {key: value for key, value in current_review_item.items()
                                  if key == REPORT_COMPARISON_FIELD}
    if local_comparison_fields != reported_comparison_fields:
        raise ValueError('리포트 첨부 경로가 변경됐습니다. 다시 조회하세요.')
    comparison_image_bytes = {}
    for image_role_name, image_file_path in (local_comparison_fields.get(REPORT_COMPARISON_FIELD) or {}).items():
        comparison_image_bytes[image_role_name] = read_comparison_image(Path(image_file_path))
    item_review_record = {key: value for key, value in current_review_report.items() if key != 'items'}
    item_review_record.update(item=current_review_item, image_sha256={
        image_role_name: sha256(image_bytes_value).hexdigest()
        for image_role_name, image_bytes_value in comparison_image_bytes.items()
    })
    review_snapshot_bytes = json.dumps(item_review_record, sort_keys=True, ensure_ascii=False).encode()
    item_review_record[REVIEW_TOKEN_FIELD] = sha256(review_snapshot_bytes).hexdigest()
    return item_review_record, comparison_image_bytes


def prepare_review_answers(current_review_report: dict, proposed_review_answers: list[dict]) -> tuple[list, list]:
    """일괄 확정 전에 전체 선택을 대조한다. 보류 문항은 저장과 알림에서 제외한다."""
    review.validate_rows(proposed_review_answers, {REPORT_ITEM_IDENTIFIER, REPORT_DECISION_FIELD, REVIEW_TOKEN_FIELD},
                         {review.CHOICE_ID})
    report_item_index = {item[REPORT_ITEM_IDENTIFIER]: item for item in current_review_report['items']}
    confirmed_review_answers = []
    held_item_ids = []
    for proposed_review_answer in proposed_review_answers:
        current_item_id = proposed_review_answer[REPORT_ITEM_IDENTIFIER]
        current_review_item = report_item_index.get(current_item_id)
        if not current_review_item or current_review_item['status'] != review.PENDING:
            raise ValueError(f'{current_item_id} 미응답 문항만 검수할 수 있습니다.')
        current_review_record, _ = inspect_report_item(current_review_report, current_review_item)
        gateway_answer_record = proposed_review_answer.copy()
        if gateway_answer_record.pop(REVIEW_TOKEN_FIELD) != current_review_record[REVIEW_TOKEN_FIELD]:
            raise ValueError(f'{current_item_id} 검수 자료 또는 메모가 변경됐습니다. 다시 조회하세요.')
        proposed_item_decision = gateway_answer_record[REPORT_DECISION_FIELD]
        if proposed_item_decision == HOLD_REVIEW_DECISION:
            if review.CHOICE_ID in gateway_answer_record:
                raise ValueError('미응답 보류에는 choice_id를 지정하지 마세요.')
            held_item_ids.append(current_item_id)
            continue
        if proposed_item_decision not in review.DECISIONS:
            raise ValueError('승인, 반려, 보류 중 하나를 선택하세요.')
        if proposed_item_decision == review.APPROVED and current_review_item.get(REPORT_COMPARISON_FIELD, {}) is None:
            raise ValueError('비교 그림을 확인할 수 없어 승인할 수 없습니다.')
        review.record_choice(current_review_item.copy(), gateway_answer_record)
        confirmed_review_answers.append(gateway_answer_record)
    return confirmed_review_answers, held_item_ids
