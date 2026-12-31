"""운영 대화와 관리 메뉴가 공유하는 도구 카탈로그."""
import json
from workflow.common.review_service import MONITOR_ID, MONITOR_PATH
from generators.music.service_constants import is_unregistered_music_service
from urllib.parse import quote
from workflow.common.static_review_registry import retired_design_review


MAP_REVIEW_PREFIX = 'map-review-'
MAP_REVIEW_CATEGORY = 'map-review'
TOWN_MAP_CATEGORY = 'town-map-review'
MAP_CATEGORIES = ('field-map-review', TOWN_MAP_CATEGORY)
ANIMATION_CATEGORY = 'animation'
ANIMATION_TOOL_CATEGORY = 'animation-tool'

CATEGORY_LABEL_VALUES={'all':'전체','model-management':'모델 관리',MAP_REVIEW_CATEGORY:'맵 검수','sound-management':'소리 관리','writer-agent':'텍스트 기반','image-generation':'이미지 생성',ANIMATION_TOOL_CATEGORY:'애니메이션 도구','game-ui':'게임 UI'}
ARCHIVED_IMAGE_PAGE_IDENTIFIERS=frozenset(('qwen-image-layered-generator','see-through-generator','mannequin-generator','character-generator','qwen-21-generator','qwen-21-circular-generator','expression-generator','vegetation-generator','prop-generator','billboard-generator','building-generator'))
from workflow.common.management_gateway import RETIRED_GENERATOR_SERVICES
ARCHIVED_IMAGE_PAGE_IDENTIFIERS |= {name+'-generator' for name in RETIRED_GENERATOR_SERVICES if name.startswith('flux-')}
LEGACY_SOUND_CATEGORY_NAMES=('music-generation','sound-effects')
MANAGEMENT_FRAME_PATH_PREFIX='/management/frame/'
MANAGEMENT_FRAME_IDENTIFIER_VALUES={}
MINIMAX_IMAGE_PROFILES = {'character': '캐릭터', 'expression': '표정', 'prop': '소품', 'vegetation': '식생', 'billboard': '빌보드 가이드', 'seamless': '심리스 타일'}
NATIVE_MANAGEMENT_APPLICATIONS = frozenset(['agent-hub',
 'asset-editor',
 'building-editor',
 'dwpose-generator',
 'effect-editor',
 'hermes-agent',
 'modeling-studio',
 'animationgpt-generator',
 'kimodo-generator',
 'map-review',
 'minimax-h3-billboard-generator',
 'minimax-h3-building-generator',
 'minimax-h3-character-generator',
 'minimax-h3-expression-generator',
 'minimax-h3-i2v-generator',
 'minimax-h3-image-generator',
 'minimax-h3-mannequin-generator',
 'minimax-h3-prop-generator',
 'minimax-h3-ref2va-generator',
 'minimax-h3-seamless-generator',
 'minimax-h3-vegetation-generator',
 'model-management',
 'music-minimax',
 'prompt-translation',
 'sfx-dasheng-audiogen',
 'sprite-sheet-editor',
 'sprite-palette-tool',
 'story-editor',
 'world-map',
 'writer-agent'])
NATIVE_MANAGEMENT_APPLICATIONS = NATIVE_MANAGEMENT_APPLICATIONS | {'prompt-translation'}
NATIVE_MANAGEMENT_APPLICATIONS = NATIVE_MANAGEMENT_APPLICATIONS | {'hermes-agent', 'agent-hub'}
LEGACY_PAGE_IDENTIFIER_VALUES={'map-review':'map-review-iseulon','animation-2':'animation-1','animation-3':'animation-1'}
REACT_REVIEW_PATHS = {'animationgpt-generator': '/management/frame/animationgpt-generator/',
 'modeling-studio': '/management/frame/modeling-studio/',
 'kimodo-generator': '/management/frame/kimodo-generator/',
 'asset-editor': '/management/frame/asset-editor/',
 'sprite-sheet-editor': '/management/frame/sprite-sheet-editor/',
 'sprite-palette-tool': '/management/frame/sprite-palette-tool/',
 'effect-editor': '/management/frame/effect-editor/',
 'building-editor': '/management/frame/building-editor/',
 'map-review': '/management/frame/map-review/',
 'writer-agent': '/management/frame/writer-agent/',
 'music-minimax': '/management/frame/music-minimax/',
 'sfx-dasheng-audiogen': '/management/frame/sfx-dasheng-audiogen/',
 'dwpose-generator': '/management/frame/dwpose-generator/',
 'hermes-agent': '/management/frame/hermes-agent/',
 'model-management': '/management/frame/model-management/',
 'world-map': '/management/frame/world-map/',
 'prompt-translation': '/management/frame/prompt-translation/'}
REACT_REVIEW_PATHS['agent-hub'] = '/management/frame/agent-hub/'
REACT_REVIEW_PATHS['minimax-h3-i2v-generator'] = '/management/frame/minimax-h3-i2v-generator/'
REACT_REVIEW_PATHS['minimax-h3-ref2va-generator'] = '/management/frame/minimax-h3-ref2va-generator/'
REACT_REVIEW_PATHS['minimax-h3-mannequin-generator'] = '/management/frame/minimax-h3-mannequin-generator/'
REACT_REVIEW_PATHS['minimax-h3-building-generator'] = '/management/frame/minimax-h3-building-generator/'
REACT_REVIEW_PATHS['minimax-h3-image-generator'] = '/management/frame/minimax-h3-image-generator/'
MINIMAX_PROFILE_PATHS = {f'minimax-h3-{name}-generator': f'/management/frame/minimax-h3-{name}-generator/' for name in MINIMAX_IMAGE_PROFILES}
REACT_REVIEW_PATHS.update(MINIMAX_PROFILE_PATHS)
NATIVE_MANAGEMENT_APPLICATIONS |= MINIMAX_PROFILE_PATHS.keys()
REACT_REVIEW_PATHS['story-editor'] = '/management/frame/story-editor/'
NATIVE_MANAGEMENT_APPLICATIONS |= {'story-editor'}
REACT_REVIEW_PATHS['battlefield-renderer'] = '/management/frame/battlefield-renderer/'
NATIVE_MANAGEMENT_APPLICATIONS |= {'battlefield-renderer'}
REACT_REVIEW_PATHS[MONITOR_ID] = MONITOR_PATH
DEFAULT_PAGE_RECORDS=(
    {'id': MONITOR_ID, 'label': '검수 모니터', 'path': MONITOR_PATH, 'category': 'game-ui',
     'uiMode': 'react', 'description': '검수 빌드 진행률·라벨 누락·마지막 게시 시각'},
    {'id':'battlefield-renderer','label':'전투필드 렌더러 테스트','path':REACT_REVIEW_PATHS['battlefield-renderer'],'category':'game-ui','uiMode':'react','description':'소형·중형·대형 몬스터 비교 · 대상 선택과 타깃 마커·발밑 링 검수'},
    {'id':'story-editor','label':'캐릭터 스토리 편집기','path':REACT_REVIEW_PATHS['story-editor'],'category':MAP_REVIEW_CATEGORY,'uiMode':'react','description':'스토리 DSL 대본 편집 · 단계 실행 · 분기와 중단점 검수'},
    *({'id': f'minimax-h3-{name}-generator', 'label': f'MiniMax H3 {label} 생성기', 'path': MINIMAX_PROFILE_PATHS[f'minimax-h3-{name}-generator'], 'category': 'image-generation', 'uiMode': 'react', 'description': f'{label} 프롬프트 · MiniMax 이미지 이력 공유'} for name, label in MINIMAX_IMAGE_PROFILES.items()),
    {'id':'model-management','label':'모델 다운로드·빌드 상태','path':REACT_REVIEW_PATHS['model-management'],'category':'model-management','uiMode':'react','description':'생성기 모델 다운로드와 GPU 빌드 상태'},
    {'id':'sprite-sheet-editor','label':'스프라이트 시트 편집기','path':REACT_REVIEW_PATHS['sprite-sheet-editor'],'category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'프레임 크롭 · 앵커 정렬 · 시트와 좌표맵 출력'},
    {'id':'sprite-palette-tool','label':'스프라이트 팔레트 · 배경 제거','path':REACT_REVIEW_PATHS['sprite-palette-tool'],'category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'CNN-S 선명화 · 색상 선택 · 투명 PNG와 마스크 저장'},
    {'id':'effect-editor','label':'발광 이펙트 좌표 검수','path':REACT_REVIEW_PATHS['effect-editor'],'category':MAP_REVIEW_CATEGORY,'uiMode':'react','description':'빌보드 연결 발광·프레임 정렬·DB 저장'},
    {'id':'building-editor','label':'건물 에셋 관리','path':'/management/frame/building-editor/','category':MAP_REVIEW_CATEGORY,'uiMode':'react','description':'건물 원본·사용 맵·공용 앵커 관리'},
    {'id':'asset-editor','label':'빌보드 에셋 관리','path':REACT_REVIEW_PATHS['asset-editor'],'category':MAP_REVIEW_CATEGORY,'uiMode':'react','description':'전체 에셋 속성·점유 타일·미리보기·일괄 편집'},
    {'id':'world-map','label':'월드맵 검수','path':REACT_REVIEW_PATHS['world-map'],'category':MAP_REVIEW_CATEGORY,'uiMode':'react','description':'전체 맵 썸네일·노드·연결·원본 해시 검증'},
    {'id': 'sfx-dasheng-audiogen', 'label': 'Dasheng-AudioGen 효과음 생성기', 'path': REACT_REVIEW_PATHS['sfx-dasheng-audiogen'], 'category': 'sound-management', 'uiMode': 'react', 'description': '로컬 ROCm · 길이 자동 예측 · 시드 · 16kHz WAV'},
    {'id': 'music-minimax', 'label': 'MiniMax Music 3 음악 생성기', 'path': REACT_REVIEW_PATHS['music-minimax'], 'category': 'sound-management', 'uiMode': 'react', 'description': '연주곡·가사 입력과 최소·최대 길이 설정'},
    {'id':'modeling-studio','label':'3D 모델링 스튜디오','path':REACT_REVIEW_PATHS['modeling-studio'],'category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'메시 · 리깅 · AnimationGPT · 무기 궤적과 IK · GLB 내보내기'},
    {'id':'animationgpt-generator','label':'AnimationGPT 모션 생성기','path':REACT_REVIEW_PATHS['animationgpt-generator'],'category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'CPU · 영어 전투 동작 설명 → 22관절 모션과 BODY18 영상'},
    {'id':'kimodo-generator','label':'Kimodo 모션 생성기','path':'/management/frame/kimodo-generator/','category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'ROCm · SOMA v1.2 · 텍스트→3D 모션 · 비양자화 BF16 인코더'},
    {'id':'minimax-h3-i2v-generator','label':'MiniMax H3 영상 생성기','path':'/management/frame/minimax-h3-i2v-generator/','category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'FL2VA 프레임 지정 · Ref2VA 고해상도 원화 참조'},
    {'id':'minimax-h3-ref2va-generator','label':'MiniMax H3 Ref2VA 영상 편집기','path':'/management/frame/minimax-h3-ref2va-generator/','category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'원본 영상 + 편집 프롬프트 · Turbo 8스텝'},
    {'id':'minimax-h3-mannequin-generator','label':'MiniMax H3 마네킨 생성기','path':'/management/frame/minimax-h3-mannequin-generator/','category':'image-generation','uiMode':'react','description':'마네킨 제작 단계 · MiniMax 이미지 이력 공유'},
    {'id':'minimax-h3-building-generator','label':'MiniMax H3 건물 생성기','path':'/management/frame/minimax-h3-building-generator/','category':'image-generation','uiMode':'react','description':'건물 배치 가이드 · MiniMax 이미지 이력 공유'},
    {'id':'minimax-h3-image-generator','label':'MiniMax H3 이미지 생성기','path':'/management/frame/minimax-h3-image-generator/','category':'image-generation','uiMode':'react','description':'INT8 · 텍스트 이미지 실험'},
    {'id':'dwpose-generator','label':'DWPose 이미지 추출','path':REACT_REVIEW_PATHS['dwpose-generator'],'category':ANIMATION_TOOL_CATEGORY,'uiMode':'react','description':'단일 PNG · 포즈와 좌표 추출 · ROCm 대기열'},
    {'id':'agent-hub','label':'Agent Hub 협업 메시지','path':REACT_REVIEW_PATHS['agent-hub'],'category':'writer-agent','uiMode':'react','description':'Codex·Antigravity 공유 보드 메시지'},
    {'id':'hermes-agent','label':'헤르메스','path':REACT_REVIEW_PATHS['hermes-agent'],'category':'writer-agent','uiMode':'react','description':'운영 대화 · 설계 문서 조회 · 변경 제안과 적용'},
    {'id':'prompt-translation','label':'프롬프트 번역','path':REACT_REVIEW_PATHS['prompt-translation'],'category':'writer-agent','uiMode':'react','description':'한국어 프롬프트 번역 · 작업 이력과 결과 검토'},
)


def _catalog_pages(pages: list[dict], include_animation: bool) -> list[dict]:
    """일반 메뉴는 맵을 첫 등록 항목으로 통합하고 상세 목록은 개별 맵과 앵커 도구를 유지한다."""
    visible = []
    maps = []
    for page in pages:
        animation = page['category'] == ANIMATION_CATEGORY or page.get('anchorEditor')
        if animation and not include_animation:
            continue
        if page['category'] in MAP_CATEGORIES:
            if not include_animation:
                maps.append(page)
                continue
            page = {
                **page,
                'category': MAP_REVIEW_CATEGORY,
                'label': page['label'].replace(' · 도시맵 검수', ' · 맵 검수'),
            }
        if animation:
            page = {**page, 'category': ANIMATION_TOOL_CATEGORY, 'registeredAnimation': True}
        visible.append(page)

    if maps:
        visible.append({
            **maps[0],
            'label': '맵 통합 검수',
            'category': MAP_REVIEW_CATEGORY,
            'description': '야외필드·도시맵·전투필드 · 선택 맵 리소스 로딩',
            'reviewAliases': [page['id'] for page in maps],
        })
    return visible


def load_manager_page_records(source_file_path, current_animation_catalog=False):
    source_record_values=json.loads(source_file_path.read_text())
    if not isinstance(source_record_values,dict):
        raise ValueError('관리 메뉴 원본은 객체여야 합니다.')
    page_record_values=source_record_values.get('pages',[])
    if not isinstance(page_record_values,list):raise ValueError('관리 메뉴 페이지 목록 형식 오류')
    page_identifier_values=set()
    validated_page_records=[]
    for current_page_record in [*page_record_values,*DEFAULT_PAGE_RECORDS]:
        if not isinstance(current_page_record,dict):
            raise ValueError('관리 메뉴 페이지 항목은 객체여야 합니다.')
        if current_page_record.get('id') in ('mock-progress-validation','mock-dwpose-validation','mock-animate-validation','three-reference-generator','image-generator','floor-tile-generator','seamless-tile-generator'):continue
        current_invalid_fields = [current_field_name for current_field_name in ('id','label','path','category','description') if not isinstance(current_page_record.get(current_field_name),str)]
        if current_invalid_fields:
            raise ValueError('관리 메뉴 페이지 필드는 문자열이어야 합니다: '+', '.join(current_invalid_fields))
        if any(current_page_record.get(current_field_name) is not None and not isinstance(current_page_record[current_field_name],str) for current_field_name in ('frameIdentifier','frameQuery')):raise ValueError('관리 메뉴 프레임 항목 형식 오류')
        if retired_design_review(current_page_record['id'], current_page_record['path']):
            continue
        if current_page_record['category'] in LEGACY_SOUND_CATEGORY_NAMES:
            current_page_record={**current_page_record,'category':'sound-management'}
        if current_page_record['id'].startswith(('wan21-', 'wan22-')) or current_page_record['id'] in ARCHIVED_IMAGE_PAGE_IDENTIFIERS: continue
        if current_page_record['id'] in ('tile-map-generator','sprite-editor-v2','character-review'):continue
        if current_page_record['id'] in ('wan22-animate-generator', 'anny-attribute-renderer', 'anny-attributes', 'anny-landmarks', 'pose-transfer-generator', 'animation-separation', 'outfit-transfer-generator', 'hy-motion-generator', 'character-animation', 'momask-generator', 'wan21-vace-generator', 'sfx-stable-audio'):continue
        if is_unregistered_music_service(current_page_record['id']):
            continue
        if current_page_record['id'].startswith(MAP_REVIEW_PREFIX):
            # 빌드된 메뉴의 분류를 사용한다. 공용 메뉴 표시에는 콘텐츠 API가 필요하지 않다.
            map_name = current_page_record['label'].split(' · ')[0]
            review = '도시맵 검수' if current_page_record['category'] == TOWN_MAP_CATEGORY else '맵 검수'
            current_page_record = {**current_page_record, 'label': f'{map_name} · {review}'}
        if current_page_record['id'] in page_identifier_values:continue
        if not current_page_record['path'].startswith('/'):current_page_record={**current_page_record,'path':'/'+current_page_record['path']}
        if current_page_record['id'] in REACT_REVIEW_PATHS:
            current_page_record = {**current_page_record, 'uiMode':'react', 'path':REACT_REVIEW_PATHS[current_page_record['id']]}
        page_identifier_values.add(current_page_record['id'])
        validated_page_records.append(current_page_record)
    validated_page_records = _catalog_pages(validated_page_records, current_animation_catalog)
    # 분류 접두어와 등록 순서 대신 도구 이름 오름차순을 모든 탐색에 공유한다.
    return sorted(validated_page_records,key=lambda current_page_record:(current_page_record['label'].casefold(),current_page_record['id']))

def game_review_document_path(page_path):
    """게시한 게임 UI 번들의 독립 검수 문서 경로를 반환한다."""
    import re
    path = '/' + page_path.lstrip('/')
    return path if re.fullmatch(r'/ui-[a-f0-9]{16}/review/battlefield-preview\.html', path) else None


def resolve_management_page_path(current_page_record):
    """공용 메뉴·직접 진입이 같은 도구 주소와 맵 매개변수를 사용한다."""
    if current_page_record['id'] in REACT_REVIEW_PATHS:
        return REACT_REVIEW_PATHS[current_page_record['id']]
    if current_page_record.get('uiMode') in ('static', 'gradio-static'):
        document = game_review_document_path(current_page_record['path'])
        if document:
            return document
        return f'{MANAGEMENT_FRAME_PATH_PREFIX}static-review/?review={quote(current_page_record["id"],safe="")}'
    if current_page_record.get('uiMode') in ('archive', 'react', 'gradio'):
        current_application_name=current_page_record.get('frameIdentifier') or MANAGEMENT_FRAME_IDENTIFIER_VALUES.get(current_page_record['id'],current_page_record['id'])
        if current_application_name in NATIVE_MANAGEMENT_APPLICATIONS:
            current_query_suffix=current_page_record.get('frameQuery')
            return f'{MANAGEMENT_FRAME_PATH_PREFIX}{current_application_name}/'+(f'?{current_query_suffix}' if current_query_suffix else '')
    return None
