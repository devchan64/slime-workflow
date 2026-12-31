"""걷기 비교·걷기 및 스탠딩 앵커 검수를 단일 메뉴 화면으로 묶는다."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow.common.animation_review_payload import read_animation_review_payload
from workflow.common.animation_revisions import (
    ADOPTED_VERSIONS, ANCHOR_ENTRY_PAGE, CANDIDATE_VERSION_PATTERN, MAIN_VERSION, revision_sort_key,
)
from gui.ui_assets import resolve_review_ui_asset, read_review_shared_styles, read_animation_anchor_template
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import json
import shutil
import traceback

WORKFLOW_REPO_ROOT=Path(__file__).resolve().parents[1]
WALKING_SOURCE = 'walking'
STANDING_SOURCE = 'standing'
WALK_ANCHORS_PAGE = 'walk-anchors'
MANAGER_PAGE_SPECS = (
    ('walk-review', '걷기 비교', WALKING_SOURCE, 'preview.html', False),
    (WALK_ANCHORS_PAGE, '걷기 앵커', WALKING_SOURCE, ANCHOR_ENTRY_PAGE, True),
    ('standing-anchors', '스탠딩 앵커', STANDING_SOURCE, 'preview.html', True),
)


def select_walking_anchor_page(walking_review_directory):
    # 시험 회차가 여러 개면 숫자로 비교한다. 구형 실행 폴더에는 anchors.html만 존재한다.
    versioned_anchor_pages = {}
    for anchor_page_path in walking_review_directory.glob('anchors-*.html'):
        if anchor_page_path.is_symlink() or not anchor_page_path.is_file():
            continue
        anchor_version_label = anchor_page_path.stem.removeprefix('anchors-')
        version_label_match = CANDIDATE_VERSION_PATTERN.fullmatch(anchor_version_label)
        if version_label_match:
            versioned_anchor_pages[revision_sort_key(version_label_match)] = anchor_page_path
        elif anchor_version_label in ADOPTED_VERSIONS:
            versioned_anchor_pages[(-1, 0 if anchor_version_label == MAIN_VERSION else -1)] = anchor_page_path
    if versioned_anchor_pages:
        return versioned_anchor_pages[max(versioned_anchor_pages)]
    return walking_review_directory/ANCHOR_ENTRY_PAGE


def build_frame_manager(parsed_argument_values):
    selected_source_directories={WALKING_SOURCE:parsed_argument_values.walking.resolve(),STANDING_SOURCE:parsed_argument_values.standing.resolve()}
    for source_kind_name,source_directory_path in selected_source_directories.items():
        if not source_directory_path.is_relative_to(WORKFLOW_REPO_ROOT/'.tmp') or not source_directory_path.is_dir():raise ValueError(f'{source_kind_name}: 워크플로 .tmp 실행 폴더가 필요합니다.')
    walking_anchor_page = select_walking_anchor_page(selected_source_directories[WALKING_SOURCE])
    for page_identifier_text,page_label_text,source_kind_name,page_filename_text,anchor_editor_enabled in MANAGER_PAGE_SPECS:
        if page_identifier_text==WALK_ANCHORS_PAGE and walking_anchor_page.is_file():
            continue
        if not (selected_source_directories[source_kind_name]/page_filename_text).is_file():raise ValueError(f'검수 페이지 누락: {source_kind_name}/{page_filename_text}')
    output_manager_directory=WORKFLOW_REPO_ROOT/'.tmp'/datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')
    output_manager_directory.mkdir(exist_ok=False)
    execution_log_path=output_manager_directory/'frame-manager.log'
    def emit_manager_trace(trace_stage_name,trace_message_text):
        trace_output_line=f'{datetime.now().isoformat()}/frame-manager/{trace_stage_name} {trace_message_text}'
        print(trace_output_line,flush=True)
        with execution_log_path.open('a') as execution_log_stream:execution_log_stream.write(trace_output_line+'\n')
    try:
        emit_manager_trace('start',str(output_manager_directory))
        manager_page_records=[]
        shared_review_styles=read_review_shared_styles()
        for source_kind_name,source_directory_path in selected_source_directories.items():
            destination_asset_directory=output_manager_directory/source_kind_name
            destination_asset_directory.mkdir()
            permitted_page_names={page_filename_text for _,_,current_source_kind,page_filename_text,_ in MANAGER_PAGE_SPECS if current_source_kind==source_kind_name}
            for source_file_path in source_directory_path.iterdir():
                if source_file_path.is_file() and (source_file_path.suffix.lower() in ('.png','.jpg','.webp','.gif') or source_file_path.name in permitted_page_names):
                    shutil.copy2(source_file_path,destination_asset_directory/source_file_path.name)
            if source_kind_name == WALKING_SOURCE and walking_anchor_page.name != ANCHOR_ENTRY_PAGE:
                shutil.copy2(walking_anchor_page, destination_asset_directory/ANCHOR_ENTRY_PAGE)
            emit_manager_trace('copy',source_kind_name)
        for page_identifier_text,page_label_text,source_kind_name,page_filename_text,anchor_editor_enabled in MANAGER_PAGE_SPECS:
            copied_review_path=output_manager_directory/source_kind_name/page_filename_text
            copied_review_html=copied_review_path.read_text()
            current_template_html=read_animation_anchor_template() if anchor_editor_enabled else resolve_review_ui_asset('walk-sheet.html').read_text()
            # 새 계약은 JSON 블록을 사용한다. 기존 실행 산출물의 두 상수 형식은 명시적인 이전 입력 계약이다.
            if anchor_editor_enabled and 'id="anchor-review-data"' in copied_review_html:
                current_payload_record=read_animation_review_payload(copied_review_html)
                for current_marker_text,current_field_name in (('__FRAME_RECORDS__','frames'),('__SOURCE_METADATA__','sourceMetadata')):
                    current_template_html=current_template_html.replace(current_marker_text,json.dumps(current_payload_record[current_field_name],ensure_ascii=False).replace('<','\\u003c'))
                embedded_constant_names=()
            else:
                embedded_constant_names=(('reviewFrameRecords','__FRAME_RECORDS__'),('reviewSourceMetadata','__SOURCE_METADATA__')) if anchor_editor_enabled else (('reviewAssetRecords','__ASSET_RECORDS__'),)
            for embedded_constant_name,template_marker_text in embedded_constant_names:
                embedded_marker_text=f'const {embedded_constant_name}='
                if copied_review_html.count(embedded_marker_text)!=1:
                    raise ValueError(f'지원하지 않는 검수 페이지 데이터: {copied_review_path} / {embedded_constant_name}')
                embedded_json_value,_=json.JSONDecoder().raw_decode(copied_review_html.split(embedded_marker_text,1)[1].lstrip())
                current_template_html=current_template_html.replace(template_marker_text,json.dumps(embedded_json_value,ensure_ascii=False).replace('<','\\u003c'))
            copied_review_path.write_text(current_template_html.replace('</style>','</style><style>'+shared_review_styles+'</style>',1))
            current_interface_label = 'React' if anchor_editor_enabled else '독립 HTML'
            manager_page_records.append({'id':page_identifier_text,'label':page_label_text,'path':f'{source_kind_name}/{page_filename_text}','category':'animation','anchorEditor':anchor_editor_enabled,'uiMode':'static' if anchor_editor_enabled else 'html','description':f'{current_interface_label} · {page_label_text} · 원본 실행 {selected_source_directories[source_kind_name].name}'})
        manager_template_text=resolve_review_ui_asset('frame-manager.html').read_text()
        manager_template_text=manager_template_text.replace('</style>', '</style><style>'+read_review_shared_styles()+'</style>',1)
        (output_manager_directory/'preview.html').write_text(manager_template_text.replace('__MANAGER_PAGES__',json.dumps(manager_page_records,ensure_ascii=False).replace('<','\\u003c')))
        (output_manager_directory/'manager-source.json').write_text(json.dumps({'description':'워크프레임 통합 검수 실행 스냅샷','sources':{source_kind_name:str(source_directory_path) for source_kind_name,source_directory_path in selected_source_directories.items()},'pages':manager_page_records},ensure_ascii=False,indent=2))
        emit_manager_trace('complete',str(output_manager_directory/'preview.html'))
        return output_manager_directory
    except Exception:
        emit_manager_trace('failure',traceback.format_exc())
        print('\n'.join(execution_log_path.read_text().splitlines()[-20:]),flush=True)
        raise

if __name__=='__main__':
    manager_argument_parser=argparse.ArgumentParser(description=__doc__)
    manager_argument_parser.add_argument('--walking',type=Path,required=True)
    manager_argument_parser.add_argument('--standing',type=Path,required=True)
    build_frame_manager(manager_argument_parser.parse_args())
