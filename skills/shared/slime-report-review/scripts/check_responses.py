"""세션 큐와 독립적으로 관리 게이트웨이에서 최신 검수 응답을 읽는다."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from workflow.common.gpu_job_contract import HERMES_SERVICE_NAME
from workflow.common.management_client import execute_remote_management_command
from workflow.domains.hermes_agent import command_ids, report_delivery, report_review


STATUS_LABELS = {
    report_review.APPROVED: "승인·미착수",
    report_review.PROCESSING: "처리 중",
    report_review.REJECTED: "반려",
    report_review.PENDING: "미응답",
    report_review.DONE: "완료",
}
ITEM_FIELDS = (report_review.CHOICE_ID, report_review.CHOICES, "id", "question", "status", "memo", "memo_revision", "memo_saved_at", "answered_at")
EVENT_FIELDS = ("id", "status", "approved_count", "rejected_count", "memo_count", "detail")


def delivery_summary(record):
    """신규 연결에 과거 이벤트를 잘못 붙이지 않도록 실제 수신자와 역할별로 묶는다."""
    author = record.get(report_delivery.AUTHOR_FIELD)
    coordinator = record.get(report_delivery.COORDINATOR_FIELD)
    primary = record.get(report_delivery.THREAD_FIELD)
    if author and coordinator and author != coordinator:
        targets = {report_delivery.AUTHOR: author, report_delivery.COORDINATOR: coordinator}
    else:
        targets = {report_delivery.SOLO: primary} if primary else {}
    events = record["notifications"]
    latest = {}
    for event in events:
        role = event.get("role", report_delivery.SOLO)
        key = role, event.get("thread_id", primary)
        if key not in latest or event["id"] > latest[key]["id"]:
            latest[key] = {field: event[field] for field in EVENT_FIELDS if field in event}
    return {
        "targets": targets,
        "counts": dict(Counter(event["status"] for event in events)),
        "latest": [dict(role=role, thread_id=thread, **row) for (role, thread), row in latest.items()],
    }


def inspect_report(report_id, request=execute_remote_management_command):
    """전달 상태 조회가 실패해도 이미 읽은 승인 내역은 보존한다."""
    payload = {"report_id": report_id}
    result = {**payload, "errors": []}
    try:
        report = request(HERMES_SERVICE_NAME, command_ids.REPORT_GET_COMMAND, payload)
        if report["report_id"] != report_id:
            raise ValueError("리포트 ID 불일치")
        items = report["items"]
        counts = Counter(row["status"] for row in items)
        result.update(title=report["title"], counts=dict(counts),
                      items=[{key: row[key] for key in ITEM_FIELDS if key in row} for row in items])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["errors"].append(f"답변 조회 실패 · {exc}")
        return result
    try:
        delivery = request(HERMES_SERVICE_NAME, command_ids.REPORT_DELIVERY_COMMAND, payload)
        if delivery["report_id"] != report_id:
            raise ValueError("알림 리포트 ID 불일치")
        result["delivery"] = delivery_summary(delivery)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["errors"].append(f"알림 조회 실패 · {exc}")
    return result


def print_summary(record):
    print(record["report_id"], record.get("title", ""))
    for error in record["errors"]:
        print("  ⚠", error)
    if "items" in record:
        print("  " + " · ".join(f"{label} {record['counts'].get(status, 0)}"
                               for status, label in STATUS_LABELS.items()))
    for item in record.get("items", []):
        status = item["status"]
        label = STATUS_LABELS.get(status, status)
        print(f"  [{label}] {item['id']} · {item['question']}")
        if report_review.CHOICE_ID in item:
            chosen = item[report_review.CHOICE_ID]
            label = next(row["label"] for row in item[report_review.CHOICES] if row["id"] == chosen)
            print(f"    선택 {chosen} · {label}")
        if item.get("memo") or status == report_review.REJECTED:
            print("    검수 메모", json.dumps(item.get("memo") or "없음", ensure_ascii=False))
    if "delivery" not in record:
        return
    delivery = record["delivery"]
    print("  알림 대상", delivery["targets"] or "미연결", "· 이력", delivery["counts"] or "없음")
    for row in delivery["latest"]:
        print(f"    #{row['id']} {row['role']} {row['thread_id']} · {row['status']} · "
              f"승인 {row['approved_count']} 반려 {row.get('rejected_count', 0)} "
              f"메모 {row.get('memo_count', 0)} · {row.get('detail', '')}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", metavar="report_id")
    parser.add_argument("--json", action="store_true", help="JSON 배열로 출력")
    args = parser.parse_args(argv)
    records = [inspect_report(key) for key in dict.fromkeys(args.reports)]
    if args.json:
        print(json.dumps(records, ensure_ascii=False, indent=2))
    else:
        for record in records:
            print_summary(record)
    return int(any(record["errors"] for record in records))


if __name__ == "__main__":
    sys.exit(main())
