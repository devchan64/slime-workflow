"""동일 조건의 관계 추출 실행 결과를 집계한다."""
import argparse
import json
from pathlib import Path
from statistics import median

from .implicit_impact import (
    GRAPH_SEARCH,
    HYBRID_SEARCH,
    IMPLICIT_IMPACT_QUERIES,
    NO_DIRECT_RELATION,
    PASSAGE_LABEL_CASES,
)


def summarize(result):
    """평가 순서가 다르면 거부하고, 양성 예측이 없으면 정밀도를 미정으로 둔다."""
    rows = result["passages"]
    expected = [label for _, _, label in PASSAGE_LABEL_CASES]
    if [row["gold"] for row in rows] != expected:
        raise ValueError("평가 구절 또는 정답 순서가 달라졌습니다.")
    predicted = [row for row in rows if row["label"] != NO_DIRECT_RELATION]
    correct = sum(row["label"] == row["gold"] for row in predicted)
    relevant = sum(label != NO_DIRECT_RELATION for label in expected)
    queries = result["queries"]
    if [query["rule"] for query in queries] != list(IMPLICIT_IMPACT_QUERIES):
        raise ValueError("평가 질문이 달라졌습니다.")
    retrieval = {}
    for method in (HYBRID_SEARCH, GRAPH_SEARCH):
        hits = sum(row[method]["hits"] for row in queries)
        returned = sum(row[method]["returned"] for row in queries)
        retrieval[method] = {"hits": hits, "false_positives": returned - hits}
    updated = result["update"]
    return {
        "true_positive": correct, "predicted_positive": len(predicted), "gold_positive": relevant,
        "precision": correct / len(predicted) if predicted else None, "recall": correct / relevant,
        "correct_abstentions": sum(row["label"] == row["gold"] == NO_DIRECT_RELATION for row in rows),
        "verbatim_positive_quotes": sum(bool(row["evidence"]) and row["evidence"] in row["source"] for row in predicted),
        "correct_update": updated["after"] == updated["expected"],
        "verbatim_update_quote": bool(updated["evidence"]) and updated["evidence"] in updated["source"],
        "median_seconds": median(result["extraction_seconds"]), "update_seconds": updated["seconds"],
        "retrieval": retrieval,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path, nargs="+")
    for path in parser.parse_args().result:
        print(path.name, json.dumps(summarize(json.loads(path.read_text())), ensure_ascii=False, indent=2))
