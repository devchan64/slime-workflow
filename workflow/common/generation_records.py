"""도메인 공용 생성 기록의 원자적 저장."""
import json
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

MARKED_ONLY = "marked_only"
UNMARKED_ONLY = "unmarked_only"
HISTORY_OBSERVATION_LOCK_GUARD = threading.Lock()
HISTORY_OBSERVATION_STORAGE_LOCKS = {}


@contextmanager
def hold_history_observation_guard(current_storage_root):
    """같은 저장소의 중복 관측이 공유 이력 잠금 앞에 쌓이지 않게 한다."""
    current_storage_key=str(Path(current_storage_root).absolute())
    with HISTORY_OBSERVATION_LOCK_GUARD:
        current_storage_lock=HISTORY_OBSERVATION_STORAGE_LOCKS.setdefault(current_storage_key,threading.Lock())
    if not current_storage_lock.acquire(blocking=False):
        raise ValueError('이 작업 저장소의 이력 조회가 이미 진행 중입니다.')
    try:
        yield
    finally:
        current_storage_lock.release()


def validate_history_tag(history_tag_value):
    if not isinstance(history_tag_value,str):raise ValueError('생성 이력 태그는 문자열이어야 합니다.')
    normalized_tag_value=history_tag_value.strip()
    if len(normalized_tag_value)>80 or '\n' in normalized_tag_value or '\r' in normalized_tag_value:raise ValueError('생성 이력 태그는 줄바꿈 없이 80자 이하여야 합니다.')
    return normalized_tag_value

def write_record_atomically(record_file_path, record_payload_value):
    temporary_record_path = record_file_path.with_name(record_file_path.name+'.'+uuid.uuid4().hex+'.tmp')
    temporary_record_path.write_text(json.dumps(record_payload_value, ensure_ascii=False)+'\n')
    temporary_record_path.replace(record_file_path)


def load_generation_history_records(history_directory_path, generation_jobs_directory):
    """색인과 작업 원본을 합쳐 조회한다. 명시적으로 숨긴 과거 기록은 복구하지 않는다."""
    import re
    from datetime import datetime
    from zoneinfo import ZoneInfo

    generation_identifier_pattern = r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}"
    history_reset_path = history_directory_path / '.reset-marker'
    history_reset_timestamp = history_reset_path.stat().st_mtime if history_reset_path.is_file() else 0
    history_records_by_identifier = {}
    for history_record_path in sorted(history_directory_path.glob('*.json')):
        current_history_record = json.loads(history_record_path.read_text())
        generation_job_identifier = current_history_record.get('id')
        if not isinstance(generation_job_identifier, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', generation_job_identifier):
            raise ValueError(f'생성 이력 ID가 올바르지 않습니다: {history_record_path}')
        history_records_by_identifier[generation_job_identifier] = current_history_record
    if generation_jobs_directory.is_dir():
        for generation_job_path in generation_jobs_directory.iterdir():
            if not re.fullmatch(generation_identifier_pattern, generation_job_path.name):
                continue
            if generation_job_path.is_symlink():
                raise ValueError(f'생성 작업 경로는 심볼릭 링크일 수 없습니다: {generation_job_path}')
            generation_request_path = generation_job_path / 'request.json'
            generation_status_path = generation_job_path / 'status.json'
            if not generation_request_path.is_file() or not generation_status_path.is_file():
                continue
            if generation_request_path.stat().st_mtime <= history_reset_timestamp:
                continue
            generation_job_identifier = generation_job_path.name
            if generation_job_identifier not in history_records_by_identifier:
                history_records_by_identifier[generation_job_identifier] = {
                    'id': generation_job_identifier,
                    'created_at': datetime.strptime(generation_job_identifier[:19], '%Y-%m-%d_%H-%M-%S').replace(tzinfo=ZoneInfo('Asia/Seoul')).isoformat(),
                    'request': json.loads(generation_request_path.read_text()),
                    'status': json.loads(generation_status_path.read_text()),
                    'job_path': str(generation_job_path),
                }
    for generation_job_identifier in list(history_records_by_identifier):
        if (generation_jobs_directory / generation_job_identifier / '.history-deleted').exists() or (history_directory_path / 'deleted' / generation_job_identifier).exists():
            del history_records_by_identifier[generation_job_identifier]
    return sorted(history_records_by_identifier.values(), key=lambda current_history_record: current_history_record.get('created_at', current_history_record['id']), reverse=True)



def observe_generation_history_records(history_directory_path, generation_jobs_directory, current_page_request, nested_index_only=False):
    """숨김 이력 정책을 유지하고 복구·로그 없이 작업 ID와 기록 상태만 페이지로 읽는다."""
    import hashlib
    import re
    if not isinstance(current_page_request,dict) or set(current_page_request)-{'offset','limit','snapshot','query',MARKED_ONLY,UNMARKED_ONLY}:
        raise ValueError('이력 관측 필드 오류')
    marked_only = current_page_request.get(MARKED_ONLY, False)
    unmarked_only = current_page_request.get(UNMARKED_ONLY, False)
    if type(marked_only) is not bool or type(unmarked_only) is not bool:
        raise ValueError('마커 필터는 참 또는 거짓이어야 합니다.')
    if marked_only and unmarked_only:
        raise ValueError('마커 설정과 미설정 조건을 동시에 선택할 수 없습니다.')
    filter_by_marker = marked_only or unmarked_only
    current_offset_value=current_page_request.get('offset',0)
    current_limit_value=current_page_request.get('limit',10)
    current_snapshot_value=current_page_request.get('snapshot')
    current_query_text=current_page_request.get('query','')
    if not isinstance(current_query_text,str) or len(current_query_text)>80 or any(ord(character)<32 or ord(character)==127 for character in current_query_text):
        raise ValueError('이력 검색어 오류')
    current_query_text=current_query_text.strip().casefold()
    if type(current_offset_value) is not int or current_offset_value<0 or type(current_limit_value) is not int or not 1<=current_limit_value<=30:
        raise ValueError('이력 관측 페이지 오류')
    if current_snapshot_value is not None and (not isinstance(current_snapshot_value,str) or not re.fullmatch(r'[a-f0-9]{64}',current_snapshot_value)):
        raise ValueError('이력 관측 스냅샷 오류')
    if current_offset_value and current_snapshot_value is None:
        raise ValueError('후속 페이지에는 스냅샷이 필요합니다.')
    from datetime import datetime
    from zoneinfo import ZoneInfo
    current_identifier_pattern=r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}'
    current_directory_pattern=current_identifier_pattern
    current_reset_path=history_directory_path/'.reset-marker' if history_directory_path is not None else None
    current_reset_timestamp=current_reset_path.stat().st_mtime if current_reset_path is not None and current_reset_path.is_file() else 0
    current_history_order={}
    current_index_statuses={}
    current_duplicate_identifiers=set()
    current_unavailable_count=0
    for current_history_path in sorted(history_directory_path.glob('*.json')) if history_directory_path is not None else ():
        try:
            if current_history_path.is_symlink():
                raise ValueError('이력 색인 경로 오류')
            current_history_record=json.loads(current_history_path.read_text())
            current_job_identifier=current_history_record.get('id')
            current_created_value=current_history_record.get('created_at',current_job_identifier)
            if not isinstance(current_job_identifier,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',current_job_identifier) or not isinstance(current_created_value,str):
                raise ValueError('이력 색인 필드 오류')
            if nested_index_only and (not re.fullmatch(current_identifier_pattern,current_job_identifier) or current_history_path.name!=current_job_identifier+'.json'):
                raise ValueError('중첩 이력 ID 또는 색인 경로 오류')
            if current_job_identifier in current_duplicate_identifiers:
                continue
            if current_job_identifier in current_history_order:
                current_duplicate_identifiers.add(current_job_identifier)
                current_history_order.pop(current_job_identifier,None)
                current_index_statuses.pop(current_job_identifier,None)
                current_unavailable_count+=1
                continue
            current_history_order[current_job_identifier]=current_created_value
            current_index_statuses.pop(current_job_identifier,None)
            current_index_status=current_history_record.get('status')
            if isinstance(current_index_status,dict) and ('id' not in current_index_status or current_index_status['id']==current_job_identifier) and current_index_status.get('status') in ('queued','running','completed','failed','cancelled','canceled','paused'):
                current_index_statuses[current_job_identifier]=current_index_status['status']
        except (OSError,ValueError,TypeError,AttributeError):
            current_unavailable_count+=1
    if not nested_index_only and generation_jobs_directory.is_dir():
        for current_job_path in generation_jobs_directory.iterdir():
            current_job_identifier=current_job_path.name
            if current_job_identifier in current_duplicate_identifiers:
                continue
            if not re.fullmatch(current_directory_pattern,current_job_identifier):
                continue
            if current_job_path.is_symlink():
                raise ValueError('생성 작업 경로는 심볼릭 링크일 수 없습니다.')
            current_request_path=current_job_path/'request.json'
            current_status_path=current_job_path/'status.json'
            if not current_request_path.is_file() or not current_status_path.is_file() or current_request_path.stat().st_mtime<=current_reset_timestamp:
                continue
            if current_job_identifier not in current_history_order:
                try:
                    current_created_time=datetime.strptime(current_job_identifier[:19],'%Y-%m-%d_%H-%M-%S').replace(tzinfo=ZoneInfo('Asia/Seoul')).isoformat()
                except ValueError:
                    current_unavailable_count+=1
                    continue
                current_history_order[current_job_identifier]=current_created_time
    def resolve_observed_job_directory(current_job_identifier):
        return generation_jobs_directory/current_job_identifier[:19]/current_job_identifier if nested_index_only else generation_jobs_directory/current_job_identifier
    current_identifiers=sorted((current_job_identifier for current_job_identifier in current_history_order if not (resolve_observed_job_directory(current_job_identifier)/'.history-deleted').exists() and not (history_directory_path is not None and (history_directory_path/'deleted'/current_job_identifier).exists())),key=lambda current_job_identifier:(current_history_order[current_job_identifier],current_job_identifier),reverse=True)
    if current_query_text or filter_by_marker:
        from workflow.common.history_summaries import read_history_summary
        def matches_history_search(current_identifier):
            matches_id = current_query_text in current_identifier.casefold()
            if matches_id and not filter_by_marker:
                return True
            current_directory=resolve_observed_job_directory(current_identifier)
            try:
                if current_directory.is_symlink() or (nested_index_only and current_directory.parent.is_symlink()): return False
                current_summary=read_history_summary(current_directory)
                if filter_by_marker and (current_summary.get('marked') is True) != marked_only:
                    return False
                return matches_id or any(current_query_text in current_summary.get(field, '').casefold()
                           for field in ('history_tag', 'tag'))
            except (OSError,ValueError,TypeError):
                return False
        current_identifiers=[current_identifier for current_identifier in current_identifiers if matches_history_search(current_identifier)]
    current_snapshot_payload={'ids':current_identifiers,'unavailable_count':current_unavailable_count}
    if unmarked_only:
        current_snapshot_payload[UNMARKED_ONLY] = True
    if marked_only:
        current_snapshot_payload[MARKED_ONLY] = True
    if current_query_text:current_snapshot_payload['query']=current_query_text
    current_snapshot_hash=hashlib.sha256(json.dumps(current_snapshot_payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if current_snapshot_value is not None and current_snapshot_value!=current_snapshot_hash:
        raise ValueError('이력이 변경되었습니다. 첫 페이지부터 다시 조회하세요.')
    current_output_records=[]
    for current_job_identifier in current_identifiers[current_offset_value:current_offset_value+current_limit_value]:
        current_status_path=resolve_observed_job_directory(current_job_identifier)/'status.json'
        try:
            if current_status_path.is_symlink() or current_status_path.parent.is_symlink() or (nested_index_only and current_status_path.parent.parent.is_symlink()):
                raise ValueError('이력 상태 경로 오류')
            current_status_record=json.loads(current_status_path.read_text())
            if not isinstance(current_status_record,dict) or ('id' in current_status_record and current_status_record['id']!=current_job_identifier):
                raise ValueError('이력 상태 ID 불일치')
            current_status_value=current_status_record['status']
            current_status_source='job'
            if current_status_value not in ('queued','running','completed','failed','cancelled','canceled','paused'):
                current_status_value='unknown'
        except FileNotFoundError:
            current_status_value=current_index_statuses.get(current_job_identifier,'unknown')
            current_status_source='index' if current_job_identifier in current_index_statuses else 'unavailable'
        except (OSError,ValueError,TypeError,KeyError):
            current_status_value='unknown'
            current_status_source='unavailable'
        current_output_records.append({'id':current_job_identifier,'recorded_status':current_status_value,'status_source':current_status_source})
    current_next_offset=current_offset_value+len(current_output_records)
    return {'records':current_output_records,'total':len(current_identifiers),'offset':current_offset_value,
            'next_offset':current_next_offset if current_next_offset<len(current_identifiers) else None,'snapshot':current_snapshot_hash,'unavailable_count':current_unavailable_count,
            'note':'기록된 상태이며 실제 프로세스 생존·결과 품질은 확인하지 않습니다.'}
