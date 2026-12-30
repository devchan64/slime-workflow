"""관리 화면 검수 등록과 전달 확인. 사용자 판단이나 원장 반영은 수행하지 않는다."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from workflow.common.gpu_job_contract import HERMES_SERVICE_NAME
from workflow.common.management_client import execute_remote_management_command
from workflow.domains.hermes_agent import command_ids as commands, report_delivery as delivery, report_review as review

GUI = 'http://localhost:8770'
MEDIA = '/management/assistant/hermes-media?'
COMPARISON = 'comparison'
REFERENCE = 'reference'
SEARCH = 'reportSearch'
ROUTE = review.PAGE.rpartition('&')[0] + '&'
FORMAT_DEFAULT = 'html'
HEADERS = ('report_id', 'title', 'html')
RECIPIENTS = (delivery.THREAD_FIELD, *delivery.PAIR_FIELDS)
ATTACHMENTS = {**review.COMPARISON_FILES, REFERENCE: review.REFERENCE_FILE}


def check_images(report_id: str, items: list[dict], hashes: dict | None, *, remote: bool) -> int:
    """등록 전에는 디스크, 등록 후에는 관리 화면 응답까지 같은 첨부 명세와 대조한다."""
    if hashes is not None and hashes.keys() != {item['id'] for item in items}:
        raise ValueError('첨부 명세와 문항 ID가 다릅니다. 문구만 검수하는 항목은 null로 표시하세요.')
    total = 0
    for item in items:
        key = item['id']
        expected = hashes[key] if hashes is not None else None
        actual = item if remote else review.comparison_fields(report_id, key)
        if expected is None and COMPARISON not in actual:
            continue
        if not isinstance(expected, dict) or not review.COMPARISON_FILES.keys() <= expected.keys() <= ATTACHMENTS.keys():
            raise ValueError(f'{key} 비교 첨부 명세가 올바르지 않습니다.')
        paths = {slot: str(review.COMPARISON_ROOT / report_id / key / ATTACHMENTS[slot]) for slot in expected}
        if actual.get(COMPARISON) != paths:
            raise ValueError(f'{key} 첨부 경로나 파일을 확인하세요.')
        for slot, path in paths.items():
            if remote:
                with urlopen(GUI + MEDIA + urlencode(dict(path=path)), timeout=15) as response:
                    data = response.read()
            else:
                data = Path(path).read_bytes()
            if not data or sha256(data).hexdigest() != expected[slot]:
                raise ValueError(f'{key} {slot} 첨부 해시 불일치')
            total += 1
    return total


def compare_request(payload: dict, report: dict, targets: dict) -> None:
    """이미 답한 문항도 최초 질문과 선택지, 순서, 알림 대상은 동일해야 한다."""
    if any(payload[k] != report[k] for k in HEADERS) or report['path'] != review.PAGE + payload['report_id']:
        raise ValueError('등록본의 ID, 제목, 본문 또는 경로가 다릅니다.')
    if payload.get(review.BODY_FORMAT, FORMAT_DEFAULT) != report.get(review.BODY_FORMAT, FORMAT_DEFAULT):
        raise ValueError('본문 형식이 다릅니다.')
    for original, current in zip(payload['items'], report['items'], strict=True):
        fields = ('id', 'question', review.FOCUS, review.CHOICES)
        if any(original.get(k) != current.get(k) for k in fields):
            raise ValueError(f"{original['id']} 문항 내용 또는 순서가 다릅니다.")
    primary = payload[delivery.THREAD_FIELD]
    if (targets['report_id'] != payload['report_id'] or targets[delivery.THREAD_FIELD] != primary
            or any(payload.get(k, primary) != targets.get(k, primary) for k in delivery.PAIR_FIELDS)):
        raise ValueError('알림 대상이 일치하지 않습니다.')


def publish(payload: dict, hashes: dict | None, *, register: bool = False,
            request=execute_remote_management_command) -> dict:
    """등록은 명시한 경우 한 번만 요청한다. 응답이 끊겨도 같은 ID로 재조회하고 재전송하지 않는다."""
    key = payload['report_id']
    review.validate_id(key)
    delivery.validate_thread(payload[delivery.THREAD_FIELD])
    for field in delivery.PAIR_FIELDS:
        if field in payload:
            delivery.validate_thread(payload[field])
    review.create_report(payload, None)
    check_images(key, payload['items'], hashes, remote=False)
    lookup = dict(report_id=key)

    def listed():
        rows = request(HERMES_SERVICE_NAME, commands.REPORT_LIST_COMMAND, {})['reports']
        return next((row for row in rows if row['report_id'] == key), None)

    create_error = None
    if listed() is None:
        if not register:
            raise ValueError(f'{key} 관리 화면 미등록')
        try:
            request(HERMES_SERVICE_NAME, commands.REPORT_CREATE_COMMAND, payload)
        except (ValueError, OSError) as exc:
            create_error = exc
    try:
        report = request(HERMES_SERVICE_NAME, commands.REPORT_GET_COMMAND, lookup)
    except (ValueError, OSError) as lookup_error:
        if create_error is not None:
            raise ValueError(f'{key} 등록 미확인 · 자동 재전송 중지 · {create_error}') from lookup_error
        raise
    targets = request(HERMES_SERVICE_NAME, commands.REPORT_DELIVERY_COMMAND, lookup)
    compare_request(payload, report, targets)
    images = check_images(key, report['items'], hashes, remote=True)
    row = listed()
    if row is None or row != review.report_summary(report):
        raise ValueError(f'{key} 목록과 상세가 다릅니다. 답변 변경 여부를 다시 조회하세요.')
    counts = Counter(item['status'] for item in report['items'])
    return dict(url=GUI + report['path'], search=GUI + ROUTE + urlencode({SEARCH:key}),
                statuses=dict(counts), unanswered=counts[review.PENDING] == len(report['items']),
                images=images, recipients={k: targets[k] for k in RECIPIENTS if k in targets})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('payload', type=Path, help='게이트웨이 등록 요청 JSON')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--images', type=Path, help='문항별 비교 첨부 SHA-256 JSON')
    mode.add_argument('--text-only', action='store_true', help='모든 문항이 문구 검수 전용')
    parser.add_argument('--register', action='store_true', help='미등록이면 한 번 등록')
    args = parser.parse_args()
    try:
        payload = json.loads(args.payload.read_text())
        images = json.loads(args.images.read_text()) if args.images else None
        if args.images and not isinstance(images, dict):
            raise ValueError('첨부 명세는 문항 ID별 객체입니다.')
        result = publish(payload, images, register=args.register)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
