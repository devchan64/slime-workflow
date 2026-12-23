"""현행 세계관 문서에서 규칙 원본을 명시한 근거 구절 검색을 비교한다."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from statistics import median
from time import perf_counter
from urllib.request import Request, urlopen

import numpy as np

from generators.writer_agent.documents import DOCUMENT_LINK_PATTERN
from generators.writer_agent.index import tokenize_search_terms

IMPACT_QUERY_CASES = (
    ('SYS-0068', '결계탑 안의 스킬 발동과 시설 제작 예외가 바뀌면 확인할 세계관 원문'),
    ('SYS-0080', '도시 시민권 발급과 시설 이용 자격이 바뀌면 어떤 생활 설정이 영향을 받는가'),
    ('SYS-0083', '이벤트 발생과 완료 기록 변경 시 검토할 이야기 설정'),
    ('SYS-0042', '몬스터 해체와 재료 회수 규칙 변경의 세계관 영향'),
    ('SYS-0058', '스킬 카드 습득 규칙을 수정할 때 관련된 세계관 서술'),
    ('SYS-0051', '장비 착용과 제작 규칙 변경 시 대조할 근거'),
    ('SYS-0070', '체력이 영이 된 모험가와 조우 판정 변경의 영향'),
    ('SYS-9999', '월식 경매 통행권 발급 기준의 변경 근거'),
)


def embed_query_text(embedding_service_url, model_input_text):
    request_body_bytes = json.dumps({'input': model_input_text, 'encoding_format':'float'}).encode()
    embedding_request = Request(embedding_service_url.rstrip('/') + '/v1/embeddings', data=request_body_bytes,
                                headers={'Content-Type':'application/json'})
    with urlopen(embedding_request, timeout=60) as embedding_response:
        return np.asarray(json.load(embedding_response)['data'][0]['embedding'], dtype=np.float64)


def extract_rule_links(chunk_source_text):
    return {match.group() for target in DOCUMENT_LINK_PATTERN.findall(chunk_source_text)
            for match in re.finditer(r'(?<=/)SYS-[0-9]{4}(?=-)', target)}


def run_impact_benchmark(document_root_path, index_database_path, embedding_service_url):
    with sqlite3.connect(index_database_path.resolve().as_uri()+'?mode=ro', uri=True) as index_database:
        selected_document_paths = set()
        for document_path, indexed_source_hash in index_database.execute(
                "SELECT path,hash FROM documents WHERE path LIKE 'world/%.md' AND path NOT LIKE 'world/character-story/%'"):
            source_file_path = document_root_path / document_path
            if source_file_path.is_file() and sha256(source_file_path.read_bytes()).hexdigest() == indexed_source_hash:
                selected_document_paths.add(document_path)
        selected_chunk_records, selected_chunk_vectors = [], []
        for document_path, chunk_record, vector_blob in index_database.execute('SELECT path,record,vector FROM chunks ORDER BY path,id'):
            if document_path in selected_document_paths:
                selected_chunk_records.append(json.loads(chunk_record))
                selected_chunk_vectors.append(np.frombuffer(vector_blob, dtype='<f4'))
    document_vector_matrix = np.asarray(selected_chunk_vectors, dtype=np.float64)
    document_vector_matrix /= np.linalg.norm(document_vector_matrix, axis=1)[:, None]
    chunk_lexical_terms = [tokenize_search_terms(' '.join(row[key] for key in ('path','heading','text'))) for row in selected_chunk_records]
    rule_evidence_index = defaultdict(set)
    extraction_start_time = perf_counter()
    for chunk_index, chunk_record in enumerate(selected_chunk_records):
        for rule_identifier in extract_rule_links(chunk_record['text']):
            rule_evidence_index[rule_identifier].add(chunk_index)
    initial_build_ms = (perf_counter()-extraction_start_time)*1000
    query_result_rows = []
    for rule_identifier, case_question_text in IMPACT_QUERY_CASES:
        for explicit_rule_query in (True, False):
            query_text = rule_identifier+' '+case_question_text if explicit_rule_query else case_question_text
            query_vector = embed_query_text(embedding_service_url, 'Instruct: Retrieve relevant documents for a writing request\nQuery: '+query_text)
            query_vector /= np.linalg.norm(query_vector)
            query_terms = tokenize_search_terms(query_text)
            scores = document_vector_matrix @ query_vector * .8 + .2 * np.array([len(query_terms & terms)/len(query_terms) for terms in chunk_lexical_terms])
            ranked_chunk_indices = sorted(range(len(scores)), key=lambda i:(-round(scores[i],6), selected_chunk_records[i]['path'],selected_chunk_records[i]['start']))
            # 문서 내 실제 Markdown 링크를 독립적으로 대조한 직접 인용만 정답으로 정의한다.
            gold_indices = {i for i,row in enumerate(selected_chunk_records) if re.search(
                r'\]\([^()\s]+/'+rule_identifier+r'-[^()\s]+\.md(?:#[^()\s]+)?\)', row['text'])}
            if explicit_rule_query:
                inferred_rule_identifier = rule_identifier
            else:
                # 혼합 검색의 상위 근거에서 규칙을 찾고, 같은 규칙을 참조하는 구절로 확장한다.
                candidate_rule_scores = defaultdict(float)
                for rank, index in enumerate(ranked_chunk_indices[:5], 1):
                    for candidate_rule_id in extract_rule_links(selected_chunk_records[index]['text']):
                        candidate_rule_scores[candidate_rule_id] += 1 / rank
                inferred_rule_identifier = min(candidate_rule_scores, key=lambda key: (-candidate_rule_scores[key],key), default=None)
            ranked_graph_indices = [i for i in ranked_chunk_indices if i in rule_evidence_index.get(inferred_rule_identifier, set())]
            row = {'rule':rule_identifier,'gold':len(gold_indices),'explicit':explicit_rule_query,'resolved':inferred_rule_identifier}
            for name, indices in [('hybrid', ranked_chunk_indices[:5]), ('citation_graph',ranked_graph_indices[:5])]:
                row[name] = {'hits':len(gold_indices.intersection(indices)), 'returned':len(indices)}
            query_result_rows.append(row)
    update_timings = []
    embedding_timings = []
    sample_path = 'world/cities/WARD-TOWERS.md'
    sample_indices = [i for i,row in enumerate(selected_chunk_records) if row['path']==sample_path]
    sample_index = next(i for i in sample_indices if extract_rule_links(selected_chunk_records[i]['text']))
    original_chunk_text = selected_chunk_records[sample_index]['text']
    revised_chunk_text = original_chunk_text.replace('SYS-0068-', 'SYS-9999-')
    for _ in range(5):
        started = perf_counter()
        for key in extract_rule_links(original_chunk_text): rule_evidence_index[key].discard(sample_index)
        for key in extract_rule_links(revised_chunk_text): rule_evidence_index[key].add(sample_index)
        update_timings.append((perf_counter()-started)*1000)
        assert sample_index in rule_evidence_index['SYS-9999'] and sample_index not in rule_evidence_index['SYS-0068']
        rule_evidence_index['SYS-9999'].remove(sample_index)
        rule_evidence_index['SYS-0068'].add(sample_index)
        started = perf_counter()
        embed_query_text(embedding_service_url, selected_chunk_records[sample_index]['heading']+'\n'+revised_chunk_text)
        embedding_timings.append((perf_counter()-started)*1000)
    return {'documents':len(selected_document_paths),'chunks':len(selected_chunk_records),'cases':query_result_rows,
            'citation_build_ms':initial_build_ms,'citation_update_median_ms':median(update_timings),
            'embedding_request_median_ms':median(embedding_timings)}


if __name__ == '__main__':
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument('document_root',type=Path)
    argument_parser.add_argument('index',type=Path)
    argument_parser.add_argument('embedding_url')
    benchmark_arguments = argument_parser.parse_args()
    print(json.dumps(run_impact_benchmark(benchmark_arguments.document_root,benchmark_arguments.index,benchmark_arguments.embedding_url),indent=2))
