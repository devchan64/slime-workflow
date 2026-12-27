"""앵커 좌표 저장 결과를 변경 불가능한 실행별 이력으로 보관한다."""
from .sheet_commands import (
    ASSETS_SOURCE,
    BASELINE_SOURCE,
    SHEET_IMAGE_COMMAND,
)
from workflow.common.gpu_job_contract import WORKER_COMPLETED_STATE, WORKER_STATUS_FILENAME
from workflow.domains.character_animation.anchor_contract import (
    ANCHOR_HISTORY_COMMANDS,
    ANCHOR_HISTORY_RESET_COMMAND,
    ANCHOR_LOAD_COMMAND,
    ANCHOR_MODE,
    ANCHOR_REQUEST_FILENAME,
    ANCHOR_RESULT_FILENAME,
    ANCHOR_SAVE_COMMAND,
    ANIMATION_ANCHOR_ARTIFACT,
    COORDINATES_FILENAME,
    POINTS_PER_MODE,
    HIDDEN_HISTORY_FILENAME,
    STANDING_ANCHOR_ARTIFACT,
)
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import math
import re
import uuid
from workflow.common.animation_revisions import verify_anchor_revision
from workflow.common.generation_records import write_record_atomically

ANCHOR_HISTORY_ROOT = Path(__file__).resolve().parents[3]/'.tmp/test/animation-anchor-edits'


def resolve_anchor_history_directory(history_identifier_value):
    if (
        not isinstance(history_identifier_value, str)
        or not re.fullmatch('\\d{4}-\\d{2}-\\d{2}_\\d{2}-\\d{2}-\\d{2}-[a-f0-9]{8}', history_identifier_value)
    ):
        raise ValueError('이력 ID 오류')
    history_directory_path = ANCHOR_HISTORY_ROOT / history_identifier_value[:19] / history_identifier_value
    if (
        history_directory_path.is_symlink()
        or history_directory_path.parent.is_symlink()
        or not history_directory_path.resolve().is_relative_to(ANCHOR_HISTORY_ROOT.resolve())
    ):
        raise ValueError('좌표 이력 경로 오류: 심볼릭 링크 또는 관리 루트 이탈')
    if any(current_history_path.is_symlink() for current_history_path in history_directory_path.rglob('*')):
        raise ValueError('좌표 이력 내부 심볼릭 링크는 지원하지 않습니다.')
    return history_directory_path

def validate_anchor_document(document_record_value):
    if (
        not isinstance(document_record_value, dict)
        or set(document_record_value) != {'schemaVersion', 'artifactType', 'description', 'coordinateMode', 'source', 'frames'}
    ):
        raise ValueError('좌표 문서 필드 오류')
    if (
        type(document_record_value['schemaVersion']) is not int
        or document_record_value['schemaVersion'] != 1
        or document_record_value['coordinateMode'] not in tuple(POINTS_PER_MODE)
    ):
        raise ValueError('좌표 문서 버전 또는 모드 오류')
    if (
        document_record_value['artifactType'] not in (ANIMATION_ANCHOR_ARTIFACT, STANDING_ANCHOR_ARTIFACT)
        or not isinstance(document_record_value['description'], str)
    ):
        raise ValueError('좌표 산출물 형식 오류')
    source_record_value=document_record_value['source']
    if not isinstance(source_record_value,dict) or set(source_record_value) not in ({'animationId','animationVersion','sheets'}, {'animationId','animationVersion','sheets','metadataPath','metadataSha256'}):raise ValueError('좌표 출처 필드 오류')
    if 'metadataPath' in source_record_value:
        if (not isinstance(source_record_value['metadataPath'], str)
                or not source_record_value['metadataPath'].endswith('.animation.json')
                or not isinstance(source_record_value['metadataSha256'], str)
                or not re.fullmatch('[0-9a-f]{64}', source_record_value['metadataSha256'])):
            raise ValueError('등록 좌표맵 경로 또는 해시 오류')
    for field_name_value in ('animationId','animationVersion'):
        if not isinstance(source_record_value[field_name_value],str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,160}',source_record_value[field_name_value]):raise ValueError('애니메이션 식별자 오류')
    sheets_record_values=source_record_value['sheets']
    if not isinstance(sheets_record_values,list) or not sheets_record_values:raise ValueError('시트 출처 필요')
    for sheet_record_value in sheets_record_values:
        if not isinstance(sheet_record_value,dict) or not {'image','sha256'} <= set(sheet_record_value) or set(sheet_record_value)-{'image','sha256','direction'}:raise ValueError('시트 출처 필드 오류')
        if 'direction' in sheet_record_value and sheet_record_value['direction'] not in ('down_left','down_right','up_left','up_right'):raise ValueError('시트 방향 오류')
        if not isinstance(sheet_record_value,dict) or not isinstance(sheet_record_value.get('image'),str) or not sheet_record_value['image'].strip() or not isinstance(sheet_record_value.get('sha256'),str) or not re.fullmatch(r'[a-f0-9]{64}',sheet_record_value['sha256']):raise ValueError('시트 해시 오류')
    frames_record_values=document_record_value['frames']
    if not isinstance(frames_record_values,list) or not 1<=len(frames_record_values)<=10000:raise ValueError('프레임 개수 오류')
    seen_frame_identifiers=set()
    for frame_record_value in frames_record_values:
        if not isinstance(frame_record_value,dict) or set(frame_record_value)!={'frameId','direction','image','rect','points','anchor'}:raise ValueError('프레임 필드 오류')
        frame_identifier_value=frame_record_value['frameId']
        if not isinstance(frame_identifier_value,str) or not frame_identifier_value.strip() or frame_identifier_value in seen_frame_identifiers:raise ValueError('프레임 ID 오류')
        seen_frame_identifiers.add(frame_identifier_value)
        if frame_record_value['direction'] not in ('down_left','down_right','up_left','up_right') or frame_record_value['image'] not in [s['image'] for s in sheets_record_values]:raise ValueError('프레임 출처 오류')
        rect_record_value=frame_record_value['rect']
        if not isinstance(rect_record_value,dict) or set(rect_record_value)!={'x','y','width','height'} or any(type(v)is not int or v<0 for v in rect_record_value.values()) or min(rect_record_value['width'],rect_record_value['height'])<1:raise ValueError('프레임 영역 오류')
        points_record_values=frame_record_value['points']
        expected_point_count=POINTS_PER_MODE[document_record_value['coordinateMode']]
        if not isinstance(points_record_values,list) or len(points_record_values)!=expected_point_count:raise ValueError('좌표 개수 오류')
        for point_record_value in [*points_record_values,frame_record_value['anchor']]:
            if not isinstance(point_record_value,dict) or set(point_record_value)!={'x','y'}:raise ValueError('좌표 필드 오류')
            for axis_name_value,size_name_value in [('x','width'),('y','height')]:
                number_value=point_record_value[axis_name_value]
                if type(number_value) not in (int,float) or not math.isfinite(number_value) or abs(number_value)>16777216:raise ValueError('허용 범위의 유한 좌표 필요')
                if document_record_value['coordinateMode'] != ANCHOR_MODE and point_record_value is not frame_record_value['anchor'] and not 0<=number_value<rect_record_value[size_name_value]:raise ValueError('셀 내부 유한 좌표 필요')
    return document_record_value

def verify_editor_sheet(document, sheet):
    """편집기가 보낸 경로로 원본을 다시 조회한다. 요청에 포함된 해시만 신뢰하지 않는다."""
    from .sprite_sheet_editor import execute_sprite_asset_command
    if (not isinstance(sheet, dict) or set(sheet) != {'source', 'path', 'metadataSha256'}
            or sheet['source'] not in (BASELINE_SOURCE, ASSETS_SOURCE) or not isinstance(sheet['path'], str)
            or not isinstance(sheet['metadataSha256'], str) or not sheet['metadataSha256']):
        raise ValueError('확정본 main·v1의 등록 시트 또는 베이스라인 출처가 필요합니다.')
    current = execute_sprite_asset_command(SHEET_IMAGE_COMMAND, {'source':sheet['source'], 'path':sheet['path']})
    animation = current.get('animation')
    source = document['source']
    image = Path(current['path']).name
    if (not animation or animation.get('animationId') != source['animationId']
            or animation.get('version') != source['animationVersion'] or current['metadataSha256'] != sheet['metadataSha256']
            or source['sheets'] != [{'image':image, 'sha256':current['imageSha256']}]
            or len(animation['frames']) != len(document['frames'])):
        raise ValueError('확정본 시트 또는 좌표맵 불일치. 원본을 다시 불러오세요.')
    for original, frame in zip(animation['frames'], document['frames']):
        directions = {original['direction']} if original.get('direction') else {
            clip.get('direction') for clip in animation.get('clips', [])
            if any(item['frameId'] == original['frameId'] for item in clip['frames'])}
        if (frame['image'] != image or frame['frameId'] != original['frameId']
                or frame['rect'] != original['rect'] or directions != {frame['direction']}):
            raise ValueError('확정본 프레임 구성 불일치')


def verify_save_source(document, payload):
    source = document['source']
    apply_registered = payload.get('apply_registered', False)
    if source['animationVersion'] not in ('main', 'v1'):
        if apply_registered or 'metadataPath' in source or 'sheet' in payload:
            raise ValueError('등록 앵커는 확정본 main·v1만 저장할 수 있습니다.')
        verify_anchor_revision(document)
        return
    if document['artifactType'] != ANIMATION_ANCHOR_ARTIFACT or document['coordinateMode'] != ANCHOR_MODE:
        raise ValueError('확정본은 애니메이션 앵커 형식만 허용합니다.')
    if 'sheet' in payload and ('metadataPath' in source or apply_registered):
        raise ValueError('등록 좌표맵과 편집기 시트 출처를 함께 지정할 수 없습니다.')
    if apply_registered:
        if 'metadataPath' not in source:
            raise ValueError('등록 좌표맵 출처가 필요합니다.')
        # 직접 적용은 원본 변경 잠금 안에서 출처를 대조한다.
        return
    if 'metadataPath' in source:
        from .anchor_assets import apply_registered_anchor_document
        apply_registered_anchor_document(document, None, verify_only=True)
    else:
        verify_editor_sheet(document, payload.get('sheet'))


def execute_anchor_history_command(operation_command_name,command_payload_value):
    if operation_command_name==ANCHOR_SAVE_COMMAND:
        if set(command_payload_value) not in ({'document'},{'document','apply_registered'},{'document','sheet'}) or ('apply_registered' in command_payload_value and type(command_payload_value['apply_registered']) is not bool):raise ValueError('저장 필드 오류')
        document_record_value=validate_anchor_document(command_payload_value['document'])
        verify_save_source(document_record_value, command_payload_value)
        created_time_value=datetime.now(ZoneInfo('Asia/Seoul'))
        time_directory_name=created_time_value.strftime('%Y-%m-%d_%H-%M-%S')
        history_identifier_value=time_directory_name+'-'+uuid.uuid4().hex[:8]
        if command_payload_value.get('apply_registered'):
            from .anchor_assets import apply_registered_anchor_document, publish_registered_anchor_review
            current_transaction_root=ANCHOR_HISTORY_ROOT.parent/'animation-anchor-transactions'/time_directory_name/history_identifier_value
            current_transaction_root.mkdir(parents=True,exist_ok=False)
            current_asset_result=apply_registered_anchor_document(document_record_value,current_transaction_root)
            current_apply_result={'assetUpdate':current_asset_result,'status':WORKER_COMPLETED_STATE}
            try:
                publish_registered_anchor_review()
            except Exception as current_publish_error:
                current_apply_result['publicationError']=str(current_publish_error)
            return current_apply_result
        history_directory_path=resolve_anchor_history_directory(history_identifier_value)
        history_directory_path.mkdir(parents=True,exist_ok=False)
        write_record_atomically(history_directory_path/ANCHOR_REQUEST_FILENAME,command_payload_value)
        history_record_value={'id':history_identifier_value,'created_at':created_time_value.isoformat(),'status':WORKER_COMPLETED_STATE,'source':document_record_value['source'],'frames':len(document_record_value['frames'])}
        write_record_atomically(history_directory_path/COORDINATES_FILENAME,document_record_value)
        write_record_atomically(history_directory_path/ANCHOR_RESULT_FILENAME,history_record_value)
        write_record_atomically(history_directory_path/WORKER_STATUS_FILENAME,{'status':WORKER_COMPLETED_STATE})
        return history_record_value
    if operation_command_name in ANCHOR_HISTORY_COMMANDS:
        if set(command_payload_value)!={'animation_id','animation_version'}:raise ValueError('이력 조회 필드 오류')
        history_record_values=[]
        for result_record_path in ANCHOR_HISTORY_ROOT.glob(f'*/*/{ANCHOR_RESULT_FILENAME}'):
            history_directory_path = resolve_anchor_history_directory(result_record_path.parent.name)
            if history_directory_path != result_record_path.parent:
                raise ValueError('좌표 이력 날짜 경로와 ID가 일치하지 않습니다.')
            if (result_record_path.parent/HIDDEN_HISTORY_FILENAME).exists():continue
            history_record_value=json.loads(result_record_path.read_text())
            if history_record_value['id'] != result_record_path.parent.name:
                raise ValueError('좌표 이력 기록 ID와 경로가 일치하지 않습니다.')
            if history_record_value['source']['animationId']==command_payload_value['animation_id'] and history_record_value['source']['animationVersion']==command_payload_value['animation_version']:history_record_values.append(history_record_value)
        if operation_command_name==ANCHOR_HISTORY_RESET_COMMAND:
            for history_record_value in history_record_values:
                history_identifier_value=history_record_value['id']
                write_record_atomically(resolve_anchor_history_directory(history_identifier_value)/HIDDEN_HISTORY_FILENAME,{'hidden':True})
            return {'cleared':len(history_record_values)}
        return {'items':sorted(history_record_values,key=lambda r:r['id'],reverse=True)}
    if operation_command_name==ANCHOR_LOAD_COMMAND:
        if set(command_payload_value)!={'id'}:raise ValueError('이력 ID 오류')
        history_identifier_value=command_payload_value['id']
        return {'document':validate_anchor_document(json.loads((resolve_anchor_history_directory(history_identifier_value)/COORDINATES_FILENAME).read_text()))}
    raise ValueError('지원하지 않는 앵커 명령')
