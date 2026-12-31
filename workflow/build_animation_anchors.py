"""생성 시트의 레이아웃에 따라 프레임별 수동 앵커 검수 페이지를 만든다."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gui.ui_assets import read_review_shared_styles, read_animation_anchor_template
from contextlib import nullcontext
from tempfile import NamedTemporaryFile
from workflow.common.animation_revisions import (
    AUTO_REVISION, ADOPTED_VERSIONS, ANCHOR_ENTRY_PAGE,
    allocate_animation_revision, bind_anchor_revision, validate_animation_identifier, CANDIDATE_VERSION_PATTERN,
)
from workflow.domains.character_animation.anchor_contract import ANCHOR_MODE, ANIMATION_ANCHOR_ARTIFACT
from datetime import datetime
import argparse
import hashlib
import json
import traceback
import re
from PIL import Image

WORKFLOW_REPO_ROOT=Path(__file__).resolve().parents[1]
DIRECTION_NAME_VALUES={'down_left','down_right','up_left','up_right'}

def reject_duplicate_fields(object_field_pairs):
    parsed_object_record={}
    for current_field_name,current_field_value in object_field_pairs:
        if current_field_name in parsed_object_record: raise ValueError(f'중복 필드: {current_field_name}')
        parsed_object_record[current_field_name]=current_field_value
    return parsed_object_record

def publish_anchor_page(review_output_path, rendered_page_text):
    """회차별 사본을 남기고 기존에 직접 작성된 anchors.html은 덮어쓰지 않는다."""
    if review_output_path.is_symlink():
        raise ValueError('검수 페이지 링크 오류')
    if review_output_path.exists():
        if review_output_path.read_text() != rendered_page_text:
            raise ValueError('기존 검수 페이지와 내용이 다릅니다. 새 테스트 회차를 사용하세요.')
    else:
        with review_output_path.open('x', encoding='utf-8') as review_output_stream:
            review_output_stream.write(rendered_page_text)
    # 걷기 비교 화면은 anchors.html을 연다. 자동 복사한 페이지와 달라졌다면 기존 파일을 보존한다.
    review_entry_path = review_output_path.with_name(ANCHOR_ENTRY_PAGE)
    if review_entry_path.is_symlink():
        return
    if review_entry_path.exists():
        previous_entry_text = review_entry_path.read_text()
        previous_page_match = re.match(rf'<!-- anchor-entry (anchors-(?:main|v1|{CANDIDATE_VERSION_PATTERN.pattern})\.html) -->\n', previous_entry_text)
        if not previous_page_match:
            return
        previous_page_path = review_entry_path.with_name(previous_page_match[1])
        if (previous_page_path.is_symlink() or not previous_page_path.is_file()
                or previous_page_path.read_text() != previous_entry_text[previous_page_match.end():]):
            return
    with NamedTemporaryFile('w', dir=review_entry_path.parent, encoding='utf-8', delete=False) as entry_output_stream:
        entry_output_stream.write(f'<!-- anchor-entry {review_output_path.name} -->\n' + rendered_page_text)
    Path(entry_output_stream.name).replace(review_entry_path)


def build_animation_anchors(parsed_argument_values):
    review_run_directory=parsed_argument_values.root.resolve()
    if not review_run_directory.is_relative_to(WORKFLOW_REPO_ROOT/'.tmp'): raise ValueError('워크플로 .tmp 실행 폴더를 지정하세요.')
    validate_animation_identifier(parsed_argument_values.animation_id)
    requested_version_label = parsed_argument_values.animation_version
    if requested_version_label not in (AUTO_REVISION, *ADOPTED_VERSIONS) and not CANDIDATE_VERSION_PATTERN.fullmatch(requested_version_label):
        raise ValueError('앵커 검수 버전은 test, 다음 rYY.N 또는 확정본 main·v1을 지정하세요.')
    revision_context_manager = (nullcontext(requested_version_label) if requested_version_label in ADOPTED_VERSIONS else
        allocate_animation_revision(parsed_argument_values.animation_id, requested_version_label,
                                    output_history_root=review_run_directory,
                                    imported_coordinate_path=parsed_argument_values.coordinates if requested_version_label == AUTO_REVISION else None))
    with revision_context_manager as animation_version_label:
        return write_animation_review(parsed_argument_values, review_run_directory, animation_version_label)


def write_animation_review(parsed_argument_values, review_run_directory, animation_version_label):
    execution_log_path=review_run_directory/'build-anchors.log'
    def emit_anchor_trace(trace_stage_name,trace_message_text):
        trace_output_line=f'{datetime.now().isoformat()}/animation-anchors/{trace_stage_name} {trace_message_text}'
        print(trace_output_line,flush=True)
        with execution_log_path.open('a') as execution_log_stream: execution_log_stream.write(trace_output_line+'\n')
    try:
        emit_anchor_trace('start',str(review_run_directory))
        result_manifest_data=json.loads((review_run_directory/'result.json').read_text(),object_pairs_hook=reject_duplicate_fields)
        sheet_column_count,sheet_row_count=result_manifest_data['layout']
        if any(type(current_size_value)is not int or current_size_value<1 for current_size_value in (sheet_column_count,sheet_row_count)): raise ValueError('양의 정수 열·행이 필요합니다.')
        frame_duration_value=result_manifest_data['frame_duration_ms']
        if type(frame_duration_value)is not int or frame_duration_value<1: raise ValueError('양의 정수 프레임 시간이 필요합니다.')
        source_output_records=result_manifest_data['outputs']
        if len(source_output_records)!=4 or {current_output_record['direction'] for current_output_record in source_output_records}!=DIRECTION_NAME_VALUES: raise ValueError('고유한 4방향 시트가 필요합니다.')
        review_frame_records=[]
        source_sheet_records=[]
        for current_output_record in source_output_records:
            source_image_name=current_output_record['image']
            if Path(source_image_name).name!=source_image_name: raise ValueError('시트는 실행 폴더의 파일명이어야 합니다.')
            source_sheet_path=review_run_directory/source_image_name
            with Image.open(source_sheet_path) as current_sheet_image:
                actual_sheet_width,actual_sheet_height=current_sheet_image.size
            if [actual_sheet_width,actual_sheet_height]!=current_output_record['size']: raise ValueError('기록과 이미지 크기가 다릅니다.')
            if actual_sheet_width<sheet_column_count or actual_sheet_height<sheet_row_count: raise ValueError('셀보다 작은 시트입니다.')
            current_direction_name=current_output_record['direction']
            source_sheet_records.append({'direction':current_direction_name,'image':source_image_name,'sha256':hashlib.sha256(source_sheet_path.read_bytes()).hexdigest()})
            for frame_sequence_index in range(sheet_column_count*sheet_row_count):
                cell_column_index=frame_sequence_index%sheet_column_count
                cell_row_index=frame_sequence_index//sheet_column_count
                cell_left_position=cell_column_index*actual_sheet_width//sheet_column_count
                cell_top_position=cell_row_index*actual_sheet_height//sheet_row_count
                cell_width_value=(cell_column_index+1)*actual_sheet_width//sheet_column_count-cell_left_position
                cell_height_value=(cell_row_index+1)*actual_sheet_height//sheet_row_count-cell_top_position
                initial_anchor_point={'x':cell_width_value//2,'y':cell_height_value-1}
                review_frame_records.append({'frameId':f'{current_direction_name}.{frame_sequence_index}','direction':current_direction_name,'image':source_image_name,'rect':{'x':cell_left_position,'y':cell_top_position,'width':cell_width_value,'height':cell_height_value},'contacts':[dict(initial_anchor_point),dict(initial_anchor_point)],'endpoints':[],'anchor':initial_anchor_point})
        source_identity_record={'animationId':parsed_argument_values.animation_id,'animationVersion':animation_version_label,'sheets':source_sheet_records}
        if parsed_argument_values.coordinates:
            imported_artifact_data=json.loads(parsed_argument_values.coordinates.read_text(),object_pairs_hook=reject_duplicate_fields)
            # 좌표 재검수는 새 회차로 복사하되 기존 ID·시트·프레임 검증은 유지한다.
            expected_source_record = dict(source_identity_record)
            if parsed_argument_values.animation_version == AUTO_REVISION:
                previous_version_label = imported_artifact_data['source']['animationVersion']
                if not isinstance(previous_version_label, str) or not (
                        CANDIDATE_VERSION_PATTERN.fullmatch(previous_version_label)
                        or re.fullmatch(r'main|v1|[1-9][0-9]*|candidate(?:-[0-9]{4}-[0-9]{2}-[0-9]{2})?', previous_version_label)):
                    raise ValueError('가져올 좌표 버전 오류')
                expected_source_record['animationVersion'] = previous_version_label
            if (
                set(imported_artifact_data) != {'schemaVersion', 'artifactType', 'description', 'coordinateMode', 'source', 'frames'}
                or type(imported_artifact_data['schemaVersion']) is not int
                or imported_artifact_data['schemaVersion'] != 1
                or imported_artifact_data['artifactType'] != ANIMATION_ANCHOR_ARTIFACT
                or imported_artifact_data['coordinateMode'] != ANCHOR_MODE
                or imported_artifact_data['source'] != expected_source_record
                or not isinstance(imported_artifact_data['description'], str)
                or not imported_artifact_data['description'].strip()
            ):
                raise ValueError('좌표 스키마·대상 애니메이션·시트 해시 불일치')
            imported_frame_records=imported_artifact_data['frames']
            if not isinstance(imported_frame_records,list) or len(imported_frame_records)!=len(review_frame_records): raise ValueError('좌표 프레임 수 불일치')
            imported_frame_lookup={current_frame_record['frameId']:current_frame_record for current_frame_record in imported_frame_records}
            if len(imported_frame_lookup)!=len(review_frame_records): raise ValueError('중복 프레임')
            for current_frame_record in review_frame_records:
                imported_frame_record=imported_frame_lookup[current_frame_record['frameId']]
                if set(imported_frame_record)!={'frameId','direction','image','rect','points','anchor'} or any(imported_frame_record[current_field_name]!=current_frame_record[current_field_name] for current_field_name in ('direction','image','rect')): raise ValueError('프레임 셀·방향 불일치')
                imported_anchor_point=imported_frame_record['anchor']
                if not isinstance(imported_anchor_point,dict) or set(imported_anchor_point)!={'x','y'} or any(type(current_coordinate_value)is not int for current_coordinate_value in imported_anchor_point.values()) or not 0<=imported_anchor_point['x']<current_frame_record['rect']['width'] or not 0<=imported_anchor_point['y']<current_frame_record['rect']['height'] or imported_frame_record['points']!=[imported_anchor_point]: raise ValueError('셀 내부 정수 앵커가 필요합니다.')
                current_frame_record.update(anchor=imported_anchor_point,contacts=[dict(imported_anchor_point),dict(imported_anchor_point)])
        review_source_metadata={'coordinateMode':ANCHOR_MODE,'animationId':parsed_argument_values.animation_id,'animationVersion':animation_version_label,'artifactType':ANIMATION_ANCHOR_ARTIFACT,'exportFilename':f'{ANIMATION_ANCHOR_ARTIFACT}-{animation_version_label}.json','frameDurationMs':frame_duration_value,'sheets':source_sheet_records,'description':f"{parsed_argument_values.animation_id} / {animation_version_label}의 프레임별 수동 지면 앵커. 셀 좌상 원점, x 오른쪽·y 아래, 원본 정수 픽셀. points는 anchor 한 점. 떠 있는 발의 중심과 다르며 초기 셀 하단 중앙은 편집 시작점일 뿐 검수 완료 좌표가 아니다."}
        template_source_text=read_animation_anchor_template()
        template_source_text=template_source_text.replace('</style>', '</style><style>'+read_review_shared_styles()+'</style>',1)
        rendered_page_text=template_source_text.replace('__FRAME_RECORDS__',json.dumps(review_frame_records).replace('<','\\u003c')).replace('__SOURCE_METADATA__',json.dumps(review_source_metadata,ensure_ascii=False).replace('<','\\u003c'))
        review_output_path = review_run_directory / f'anchors-{animation_version_label}.html'
        if animation_version_label not in ADOPTED_VERSIONS:
            bind_anchor_revision(source_identity_record, review_frame_records, review_run_directory,
                                 review_source_metadata['artifactType'], review_source_metadata['coordinateMode'])
        publish_anchor_page(review_output_path, rendered_page_text)
        emit_anchor_trace('complete',f'{len(review_frame_records)}프레임: {review_output_path}')
        return review_output_path
    except Exception:
        emit_anchor_trace('failure',traceback.format_exc())
        print('\n'.join(execution_log_path.read_text().splitlines()[-20:]),flush=True)
        raise

if __name__=='__main__':
    argument_value_parser=argparse.ArgumentParser(description=__doc__)
    argument_value_parser.add_argument('--root',type=Path,required=True)
    argument_value_parser.add_argument('--animation-id',required=True)
    argument_value_parser.add_argument('--animation-version',default=AUTO_REVISION,help='test(다음 rYY.N 자동 배정), 다음 rYY.N 또는 확정본 main·v1')
    argument_value_parser.add_argument('--coordinates',type=Path)
    build_animation_anchors(argument_value_parser.parse_args())
