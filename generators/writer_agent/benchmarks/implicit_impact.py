"""링크 없는 원문에 대해 모델 추출 관계와 혼합 검색을 같은 근거 집합에서 평가한다."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen

import numpy as np
from generators.writer_agent.benchmarks.world_impact import embed_query_text
from generators.writer_agent.index import tokenize_search_terms

NO_DIRECT_RELATION = 'N'
HYBRID_SEARCH = 'hybrid'
GRAPH_SEARCH = 'graph'
RETRIEVAL_LIMIT = 3

# 각 구절에서 아래 세 변경 중 직접 재검토할 사항을 원문 대조로 사전 표기했다.
PASSAGE_LABEL_CASES = (
    ('WARD-TOWERS', '결계 안에서는 스킬', 'A'),
    ('WARD-TOWERS', '이는 같은 보호 기능', 'A'),
    ('WARD-TOWERS', '모험가는 낯선 지역', NO_DIRECT_RELATION),
    ('WARD-TOWERS', '갈대나루의 서린은 탑의 기원', NO_DIRECT_RELATION),
    ('WARD-TOWERS', '하린이 오래된 안내 그림', NO_DIRECT_RELATION),
    ('CITIZENS-AND-VISITORS', '이슬온의 시민권을 가진', 'B'),
    ('CITIZENS-AND-VISITORS', '누군가의 장비와 옷차림', 'B'),
    ('CITIZENS-AND-VISITORS', '이슬온의 모라가 갈대나루의 서린에게', 'B'),
    ('CITIZENS-AND-VISITORS', '시민권의 기간과 사람의 경험', 'B'),
    ('CITIZENS-AND-VISITORS', '공개 역사서는 자기 도시', 'C'),
    ('CITIZENS-AND-VISITORS', '따라서 이슬온에 초보가', 'C'),
    ('CITIZENS-AND-VISITORS', '접수원은 필요한 시민권의 도시', 'C'),
    ('CITIZENS-AND-VISITORS', '건물이 적은 이슬온도', NO_DIRECT_RELATION),
    ('CITIZENS-AND-VISITORS', 'NPC도 시민권을 부여받는다', NO_DIRECT_RELATION),
)
RELATION_TYPE_DESCRIPTIONS = {
    'A':'보호 구역 안에서 개인 스킬 발동 허용 여부',
    'B':'현지 시민권 소지·만료가 시설이나 계약 이용 자격에 미치는 영향',
    'C':'시민권 발급 가격을 산정하거나 견적을 설명하는 기준',
    'D':'경매 수수료 할인에 필요한 입찰 횟수',
    NO_DIRECT_RELATION:'위 어느 규칙에도 직접 의존하지 않음',
}
IMPLICIT_IMPACT_QUERIES = {
    'A':'탑 아래에서 능력을 시연할 수 있게 되면 고칠 문단',
    'B':'다른 정착지의 신분증도 현지 업무에 쓸 수 있게 되면 검토할 문단',
    'C':'도시 물가와 무관하게 신분증 요금을 고정하면 다시 써야 할 설명',
    'D':'경매 참여 횟수가 수수료 할인에 영향을 주면 바꿀 대목',
}


def extract_passage_relation(generation_url, passage_source_text):
    model_prompt_text = ('다음 원문이 직접 설명하는 규칙 하나를 골라라. 단순히 같은 단어가 등장하는 것으로 정하지 마라. '
                         + f' evidence에는 선택을 뒷받침하는 짧은 원문 구절을 그대로 복사하고 {NO_DIRECT_RELATION}이면 빈 문자열을 써라. ' + json.dumps(RELATION_TYPE_DESCRIPTIONS, ensure_ascii=False) + '\n원문: ' + passage_source_text)
    model_request_data = {'messages':[{'role':'user','content':model_prompt_text}], 'temperature':0, 'seed':7,
                          'chat_template_kwargs':{'enable_thinking':False}, 'max_tokens':192, 'response_format':{'type':'json_schema', 'json_schema':{
                              'name':'relation','schema':{'type':'object','properties':{'label':{'type':'string',
                              'enum':list(RELATION_TYPE_DESCRIPTIONS)},'evidence':{'type':'string'}},'required':['label','evidence'],'additionalProperties':False}}}}
    model_http_request = Request(generation_url+'/v1/chat/completions', data=json.dumps(model_request_data).encode(),
                                 headers={'Content-Type':'application/json'})
    with urlopen(model_http_request,timeout=240) as model_response:
        return json.loads(json.load(model_response)['choices'][0]['message']['content'])


def matching_passage_indices(ranked_indices, edges, query_label):
    """직접 관계가 없는 질문은 같은 무관 판정의 구절과 연결하지 않는다."""
    if query_label == NO_DIRECT_RELATION:
        return []
    return [index for index in ranked_indices if edges[index] == query_label]


def benchmark_implicit_relations(document_root, embedding_url, generation_url):
    evidence_graph_edges, evidence_vectors, evidence_terms, extraction_seconds = [], [], [], []
    evidence_rows = []
    for document_name, paragraph_prefix, gold in PASSAGE_LABEL_CASES:
        source_relative_path = 'world/cities/'+document_name+'.md'
        source_lines = (document_root/source_relative_path).read_text().splitlines()
        matched_paragraphs = [line for line in source_lines if line.startswith(paragraph_prefix)]
        if len(matched_paragraphs)!=1 or '](' in matched_paragraphs[0]:
            raise ValueError('평가 구절 원문이 달라졌습니다: '+paragraph_prefix)
        paragraph_source_text = matched_paragraphs[0]
        current_heading_names = [source_lines[0][2:]]
        for source_line in source_lines[:source_lines.index(paragraph_source_text)]:
            if source_line.startswith('## '):
                current_heading_names = [source_lines[0][2:],source_line[3:]]
        heading_path_text = ' / '.join(current_heading_names)
        evidence_vectors.append(embed_query_text(embedding_url, source_lines[0][2:]+'\n'+heading_path_text+'\n'+paragraph_source_text))
        evidence_terms.append(tokenize_search_terms(source_relative_path+' '+heading_path_text+' '+paragraph_source_text))
        extraction_start_time = perf_counter()
        prediction = extract_passage_relation(generation_url, paragraph_source_text)
        evidence_graph_edges.append(prediction['label'])
        evidence_rows.append({'source': paragraph_source_text, 'gold': gold, **prediction})
        extraction_seconds.append(perf_counter()-extraction_start_time)
    embedding_vector_matrix = np.asarray(evidence_vectors)
    embedding_vector_matrix /= np.linalg.norm(embedding_vector_matrix,axis=1)[:,None]
    result_query_rows = []
    for query_label, query_text in IMPLICIT_IMPACT_QUERIES.items():
        query_vector = embed_query_text(embedding_url,'Instruct: Retrieve relevant documents for a writing request\nQuery: '+query_text)
        query_terms = tokenize_search_terms(query_text)
        scores = .8 * (embedding_vector_matrix @ (query_vector/np.linalg.norm(query_vector))) + .2 * np.array(
            [len(terms & query_terms)/len(query_terms) for terms in evidence_terms])
        ranked_indices = sorted(range(len(scores)),key=lambda i:(-round(scores[i],6),i))
        resolved_query_label = extract_passage_relation(generation_url, query_text)['label']
        graph_ranked_indices = matching_passage_indices(ranked_indices, evidence_graph_edges, resolved_query_label)
        gold_indices = {i for i,(_,_,label) in enumerate(PASSAGE_LABEL_CASES) if label==query_label}
        query_result = {'rule':query_label,'resolved':resolved_query_label,'gold':len(gold_indices)}
        for method_name, ranking in ((HYBRID_SEARCH, ranked_indices), (GRAPH_SEARCH, graph_ranked_indices)):
            candidates = ranking[:RETRIEVAL_LIMIT]
            query_result[method_name] = {'hits':len(gold_indices.intersection(candidates)),'returned':len(candidates)}
        result_query_rows.append(query_result)
    # 같은 문단 ID가 다른 규칙을 다루도록 바뀐 상황에서 기존 간선을 교체한다.
    revised_passage_text = '시민권 발급 비용은 시장 물가에 따라 달라지고 접수 때 견적을 안내한다.'
    update_start_time = perf_counter()
    revised_relation_type = extract_passage_relation(generation_url, revised_passage_text)
    update_elapsed_seconds = perf_counter()-update_start_time
    return {'passages':evidence_rows,'edges':evidence_graph_edges,'queries':result_query_rows,'extraction_seconds':extraction_seconds,
            'update':{'before':evidence_graph_edges[0],'source':revised_passage_text,'evidence':revised_relation_type['evidence'],'after':revised_relation_type['label'],'expected':'C','seconds':update_elapsed_seconds}}


if __name__ == '__main__':
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument('document_root',type=Path)
    argument_parser.add_argument('embedding_url')
    argument_parser.add_argument('generation_url')
    benchmark_args = argument_parser.parse_args()
    print(json.dumps(benchmark_implicit_relations(benchmark_args.document_root,benchmark_args.embedding_url,benchmark_args.generation_url),indent=2))
