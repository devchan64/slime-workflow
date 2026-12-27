"""Kimodo 원본 모션에서 사용자 선택 프레임을 독립 사본으로 보존한다."""
from workflow.common.gpu_job_contract import WORKER_COMPLETED_STATE, WORKER_STATUS_FILENAME
from workflow.domains.kimodo.motion_contract import (
    valid_motion_dtype,
    ATTEMPT_RESULT_FILENAME,
    FOOT_CONTACTS_ARRAY,
    IN_PLACE_MOTION_FILENAME,
    KIMODO_ATTEMPT_DIRECTORY,
    KIMODO_SKELETON,
    MOTION_FILENAME,
    SKELETON_FILENAME,
)
import hashlib
import json
import re
import shutil
import tempfile
import uuid
from pathlib import Path

import numpy as np

from generators.kimodo.contracts import KIMODO_JOB_STORAGE, KIMODO_WORKSPACE_ROOT

KIMODO_KEYFRAME_STORAGE = KIMODO_WORKSPACE_ROOT / '.tmp/manager-current/kimodo-keyframes'
KIMODO_JOB_IDENTIFIER_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}')
KIMODO_ATTEMPT_IDENTIFIER_PATTERN = re.compile(r'[a-f0-9]{32}')
KIMODO_FRAME_ARRAY_SHAPES = {'local_rot_mats': (77, 3, 3), 'global_rot_mats': (77, 3, 3), 'posed_joints': (77, 3), 'root_positions': (3,), 'smooth_root_pos': (3,), 'global_root_heading': (2,), FOOT_CONTACTS_ARRAY: (6,), 'posed_joints_norootpos': (30, 3)}
KIMODO_KEYFRAME_IDENTIFIER_PATTERN = re.compile(r'[a-f0-9]{32}')
KIMODO_KEYFRAME_LIMIT = 20
KIMODO_EXAMPLE_KEYFRAME_STORAGE = KIMODO_WORKSPACE_ROOT / 'generators/kimodo/keyframe-examples'
KIMODO_EXAMPLE_KEYFRAME_IDENTIFIERS = frozenset({'b0000000000000000000000000000001','b0000000000000000000000000000002','b0000000000000000000000000000003','b0000000000000000000000000000004'})


def resolve_kimodo_keyframe_storage(current_keyframe_storage, current_keyframe_identifier):
    """추적 중인 예제 키프레임과 사용자 키프레임의 소유 저장소를 구분한다."""
    return KIMODO_EXAMPLE_KEYFRAME_STORAGE if current_keyframe_identifier in KIMODO_EXAMPLE_KEYFRAME_IDENTIFIERS else current_keyframe_storage


def retire_kimodo_keyframe_records(current_keyframe_storage, current_keyframe_identifiers):
    """사용자 키프레임을 검증 후 목록에서 제외하고 독립 보관한다."""
    if (
        not isinstance(current_keyframe_identifiers, list)
        or not 1 <= len(current_keyframe_identifiers) <= KIMODO_KEYFRAME_LIMIT
        or any((not isinstance(current_identifier, str) or not KIMODO_KEYFRAME_IDENTIFIER_PATTERN.fullmatch(current_identifier) for current_identifier in current_keyframe_identifiers))
        or len(set(current_keyframe_identifiers)) != len(current_keyframe_identifiers)
    ):
        raise ValueError('폐기할 키프레임 ID는 중복 없이 1~20개가 필요합니다.')
    if any(current_identifier in KIMODO_EXAMPLE_KEYFRAME_IDENTIFIERS for current_identifier in current_keyframe_identifiers):
        raise ValueError('제작 기준 예제 키프레임은 폐기할 수 없습니다.')
    current_records=[load_kimodo_keyframe_snapshot(current_keyframe_storage,current_identifier)[0] for current_identifier in current_keyframe_identifiers]
    current_archive_root=current_keyframe_storage/'.retired'
    if current_archive_root.is_symlink():
        raise ValueError('폐기 보관 경로가 심볼릭 링크입니다.')
    current_archive_root.mkdir(exist_ok=True)
    for current_identifier in current_keyframe_identifiers:
        current_archive_path=current_archive_root/current_identifier
        if current_archive_path.exists() or current_archive_path.is_symlink():
            raise ValueError(f'이미 폐기 보관된 키프레임 ID: {current_identifier}')
    current_moved_identifiers=[]
    try:
        for current_identifier in current_keyframe_identifiers:
            (current_keyframe_storage/current_identifier).rename(current_archive_root/current_identifier)
            current_moved_identifiers.append(current_identifier)
    except OSError as current_move_error:
        current_rollback_errors=[]
        for current_identifier in reversed(current_moved_identifiers):
            try:
                (current_archive_root/current_identifier).rename(current_keyframe_storage/current_identifier)
            except OSError as current_rollback_error:
                current_rollback_errors.append(f'{current_identifier}: {current_rollback_error}')
        raise OSError(f'키프레임 폐기 실패: {current_move_error}; 복구 실패: {current_rollback_errors or "없음"}') from current_move_error
    return {'retired_count':len(current_records),'records':current_records}


def replace_kimodo_keyframe_record(current_keyframe_storage, current_old_identifier, current_new_identifier):
    """새 항목을 검증한 뒤 이전 항목을 목록에서 제외하고 보존한다."""
    if current_old_identifier == current_new_identifier:
        raise ValueError('교체 전후 키프레임은 서로 달라야 합니다.')
    if current_old_identifier in KIMODO_EXAMPLE_KEYFRAME_IDENTIFIERS:
        raise ValueError('제작 기준 예제 키프레임은 교체할 수 없습니다.')
    current_old_record, _, _ = load_kimodo_keyframe_snapshot(current_keyframe_storage, current_old_identifier)
    current_new_record, _, _ = load_kimodo_keyframe_snapshot(resolve_kimodo_keyframe_storage(current_keyframe_storage,current_new_identifier), current_new_identifier)
    current_archive_root = current_keyframe_storage / '.replaced'
    if current_archive_root.is_symlink():
        raise ValueError('교체 이력 경로가 심볼릭 링크입니다.')
    current_archive_root.mkdir(exist_ok=True)
    current_archive_path = current_archive_root / current_old_identifier
    if current_archive_path.exists() or current_archive_path.is_symlink():
        raise ValueError('이미 보관된 키프레임 ID입니다.')
    (current_keyframe_storage / current_old_identifier).rename(current_archive_path)
    return {'replaced':current_old_record,'replacement':current_new_record}


def validate_kimodo_keyframe_placements(current_keyframe_placements, current_frame_count):
    """사용자 화면 기준 1부터 시작하는 출력 프레임 배치를 검증한다."""
    if not isinstance(current_keyframe_placements, list) or not 1 <= len(current_keyframe_placements) <= KIMODO_KEYFRAME_LIMIT:
        raise ValueError(f'키프레임은 1~{KIMODO_KEYFRAME_LIMIT}개를 지정하세요.')
    current_seen_frames = set()
    for current_placement_record in current_keyframe_placements:
        if not isinstance(current_placement_record, dict) or set(current_placement_record) != {'id', 'frame'}:
            raise ValueError('키프레임 배치에는 id와 frame이 필요합니다.')
        current_identifier_value = current_placement_record['id']
        current_frame_number = current_placement_record['frame']
        if not isinstance(current_identifier_value, str) or not KIMODO_KEYFRAME_IDENTIFIER_PATTERN.fullmatch(current_identifier_value):
            raise ValueError('키프레임 ID 형식 오류')
        if (
            type(current_frame_number) is not int
            or not 1 <= current_frame_number <= current_frame_count
            or current_frame_number in current_seen_frames
        ):
            raise ValueError('출력 프레임은 범위 내의 중복 없는 정수여야 합니다.')
        current_seen_frames.add(current_frame_number)
    return sorted((dict(current_placement_record) for current_placement_record in current_keyframe_placements), key=lambda current_placement_record: current_placement_record['frame'])


KIMODO_KEYFRAME_FILE_LIMITS={'record.json':65536,MOTION_FILENAME:16*1024*1024,SKELETON_FILENAME:1024*1024,'preview.png':12*1024*1024}


def read_bounded_kimodo_keyframe_file(current_file_path,current_maximum_bytes):
    """일반 파일을 제한된 크기로 읽고 조회 중 교체·변경을 거부한다."""
    import os
    import stat
    try:
        current_file_descriptor=os.open(current_file_path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(current_file_descriptor,'rb') as current_file_stream:
            current_before_stat=os.fstat(current_file_stream.fileno())
            if not stat.S_ISREG(current_before_stat.st_mode) or current_before_stat.st_size>current_maximum_bytes:raise ValueError('키프레임 파일 크기 또는 형식 오류')
            current_file_bytes=current_file_stream.read(current_maximum_bytes+1)
            current_after_stat=os.fstat(current_file_stream.fileno())
            current_path_stat=os.stat(current_file_path,follow_symlinks=False)
        def current_stat_signature(current_stat_value):
            return (current_stat_value.st_dev,current_stat_value.st_ino,current_stat_value.st_size,current_stat_value.st_mtime_ns,current_stat_value.st_ctime_ns)
        if len(current_file_bytes)>current_maximum_bytes or current_stat_signature(current_before_stat)!=current_stat_signature(current_after_stat) or current_stat_signature(current_after_stat)!=current_stat_signature(current_path_stat):raise ValueError('키프레임 파일이 조회 중 변경됐습니다.')
        return current_file_bytes
    except OSError as current_file_error:
        raise ValueError('키프레임 파일을 확인할 수 없습니다.') from current_file_error


def validate_kimodo_keyframe_archive(current_motion_bytes):
    """배열 할당 전에 한 프레임의 NPZ 구성과 헤더 크기를 확인한다."""
    import io
    import math
    import zipfile
    import zlib
    try:
        with zipfile.ZipFile(io.BytesIO(current_motion_bytes)) as current_motion_zip:
            current_zip_items=current_motion_zip.infolist()
            current_expected_names={current_name+'.npy' for current_name in KIMODO_FRAME_ARRAY_SHAPES}
            if len(current_zip_items)!=len(current_expected_names) or {current_item.filename for current_item in current_zip_items}!=current_expected_names or sum(current_item.file_size for current_item in current_zip_items)>32*1024*1024:raise ValueError('키프레임 모션 압축 구성 오류')
            for current_zip_item in current_zip_items:
                current_array_name=current_zip_item.filename[:-4]
                with current_motion_zip.open(current_zip_item) as current_array_stream:
                    current_version_value=np.lib.format.read_magic(current_array_stream)
                    if current_version_value not in ((1,0),(2,0)):raise ValueError('키프레임 모션 배열 버전 오류')
                    current_header_reader=np.lib.format.read_array_header_1_0 if current_version_value==(1,0) else np.lib.format.read_array_header_2_0
                    current_shape_value,current_fortran_value,current_dtype_value=current_header_reader(current_array_stream,max_header_size=10000)
                    current_valid_dtype = valid_motion_dtype(current_array_name, current_dtype_value)
                    current_array_size=math.prod(current_shape_value)*current_dtype_value.itemsize
                    if current_shape_value!=(1,*KIMODO_FRAME_ARRAY_SHAPES[current_array_name]) or not current_valid_dtype or current_array_size>32*1024*1024 or current_array_size!=current_zip_item.file_size-current_array_stream.tell():raise ValueError('키프레임 모션 배열 헤더 오류')
    except (zipfile.BadZipFile,zlib.error,EOFError,OverflowError,MemoryError,OSError) as current_archive_error:
        raise ValueError('키프레임 모션을 확인할 수 없습니다.') from current_archive_error


def load_kimodo_keyframe_snapshot(current_keyframe_root, current_keyframe_identifier):
    """저장된 키프레임의 메타데이터·해시·배열을 검증한다."""
    if not isinstance(current_keyframe_identifier, str) or not KIMODO_KEYFRAME_IDENTIFIER_PATTERN.fullmatch(current_keyframe_identifier):
        raise ValueError('키프레임 ID 형식 오류')
    current_snapshot_root = current_keyframe_root / current_keyframe_identifier
    if (
        current_snapshot_root.is_symlink()
        or not current_snapshot_root.resolve().is_relative_to(current_keyframe_root.resolve())
        or not current_snapshot_root.is_dir()
    ):
        raise ValueError(f'키프레임 경로 오류: {current_keyframe_identifier}')
    current_record_bytes=read_bounded_kimodo_keyframe_file(current_snapshot_root/'record.json',KIMODO_KEYFRAME_FILE_LIMITS['record.json'])
    current_record_value=json.loads(current_record_bytes)
    if (
        not isinstance(current_record_value, dict)
        or set(current_record_value) != {'id', 'tag', 'source_job', 'source_attempt', 'source_frame', 'source_fps', 'source_motion', 'files'}
        or current_record_value['id'] != current_keyframe_identifier
        or current_record_value['source_fps'] != 30
        or current_record_value['source_motion'] not in (MOTION_FILENAME, IN_PLACE_MOTION_FILENAME)
    ):
        raise ValueError('키프레임 기록 형식 오류')
    if (
        not isinstance(current_record_value['files'], dict)
        or set(current_record_value['files']) != {MOTION_FILENAME, SKELETON_FILENAME, 'preview.png'}
    ):
        raise ValueError('키프레임 파일 목록 오류')
    current_file_values={}
    for current_file_name,current_expected_digest in current_record_value['files'].items():
        current_file_bytes=read_bounded_kimodo_keyframe_file(current_snapshot_root/current_file_name,KIMODO_KEYFRAME_FILE_LIMITS[current_file_name])
        if not isinstance(current_expected_digest,str) or hashlib.sha256(current_file_bytes).hexdigest()!=current_expected_digest:raise ValueError('키프레임 파일 해시 불일치: '+current_file_name)
        current_file_values[current_file_name]=current_file_bytes
    current_skeleton_record=json.loads(current_file_values[SKELETON_FILENAME])
    if (
        not isinstance(current_skeleton_record, dict)
        or current_skeleton_record.get('skeleton') != KIMODO_SKELETON
        or current_skeleton_record.get('fps') != 30
        or len(current_skeleton_record.get('joint_names', [])) != 77
        or len(current_skeleton_record.get('parents', [])) != 77
    ):
        raise ValueError('키프레임 골격 계약 오류')
    import io
    import zipfile
    import zlib
    validate_kimodo_keyframe_archive(current_file_values[MOTION_FILENAME])
    try:
        with np.load(io.BytesIO(current_file_values[MOTION_FILENAME]), allow_pickle=False) as current_motion_archive:
            if set(current_motion_archive.files) != set(KIMODO_FRAME_ARRAY_SHAPES):
                raise ValueError('키프레임 모션 필드 오류')
            current_motion_arrays = {}
            for current_array_name, current_array_shape in KIMODO_FRAME_ARRAY_SHAPES.items():
                current_array_value = current_motion_archive[current_array_name]
                current_valid_dtype = valid_motion_dtype(current_array_name, current_array_value.dtype)
                if (
                    current_array_value.shape != (1, *current_array_shape)
                    or not current_valid_dtype
                    or not np.isfinite(current_array_value).all()
                ):
                    raise ValueError(f'키프레임 배열 오류: {current_array_name}')
                current_motion_arrays[current_array_name] = current_array_value.copy()
    except (zipfile.BadZipFile,zlib.error,EOFError,OverflowError,MemoryError,OSError) as current_archive_error:
        raise ValueError('키프레임 모션을 확인할 수 없습니다.') from current_archive_error
    return current_record_value, current_motion_arrays, current_skeleton_record


def hash_kimodo_keyframe_source(current_file_hashes):
    """검증된 모션·골격·이미지 파일 해시를 하나의 확인값으로 결합한다."""
    if not isinstance(current_file_hashes,dict) or set(current_file_hashes)!={MOTION_FILENAME,SKELETON_FILENAME,'preview.png'} or any(not isinstance(current_hash_value,str) or not re.fullmatch(r'[a-f0-9]{64}',current_hash_value) for current_hash_value in current_file_hashes.values()):raise ValueError('키프레임 원본 파일 해시 오류')
    return hashlib.sha256(''.join(current_name+':'+current_file_hashes[current_name]+'\n' for current_name in sorted(current_file_hashes)).encode('ascii')).hexdigest()


def snapshot_kimodo_keyframes(current_job_root, current_keyframe_placements, *, current_keyframe_storage=KIMODO_KEYFRAME_STORAGE, current_expected_hashes=None):
    """검증된 키프레임을 새 작업의 입력 사본으로 보관한다."""
    current_snapshot_root = current_job_root / 'keyframes'
    current_snapshot_root.mkdir(exist_ok=False)
    current_snapshot_records = []
    for current_placement_record in current_keyframe_placements:
        current_keyframe_identifier = current_placement_record['id']
        current_source_storage = resolve_kimodo_keyframe_storage(current_keyframe_storage,current_keyframe_identifier)
        current_record_value, _, _ = load_kimodo_keyframe_snapshot(current_source_storage, current_keyframe_identifier)
        current_target_root = current_snapshot_root / current_keyframe_identifier
        if not current_target_root.exists():
            current_target_root.mkdir()
            for current_file_name in ('record.json',MOTION_FILENAME,SKELETON_FILENAME,'preview.png'):
                current_copy_bytes=read_bounded_kimodo_keyframe_file(current_source_storage/current_keyframe_identifier/current_file_name,KIMODO_KEYFRAME_FILE_LIMITS[current_file_name])
                (current_target_root/current_file_name).write_bytes(current_copy_bytes)
            current_copied_record,_,_=load_kimodo_keyframe_snapshot(current_snapshot_root, current_keyframe_identifier)
            if current_copied_record!=current_record_value:raise ValueError('키프레임 원본이 사본 생성 중 변경됐습니다.')
        if current_expected_hashes is not None and hash_kimodo_keyframe_source(current_record_value['files'])!=current_expected_hashes[current_keyframe_identifier]:raise ValueError('검토한 키프레임 원본이 변경됐습니다.')
        current_snapshot_records.append({'id':current_keyframe_identifier,'frame':current_placement_record['frame'],'source':current_record_value})
    return current_snapshot_records


def fingerprint_kimodo_job_keyframes(current_job_root,current_request_record):
    """작업의 키프레임을 링크 추종 없이 열어 내용과 식별자를 해시한다."""
    import os
    import stat
    from contextlib import ExitStack
    if not isinstance(current_request_record,dict):raise ValueError('키프레임 요청 형식 오류')
    current_placement_values=current_request_record.get('keyframes')
    if current_placement_values is None:return None
    current_valid_placements=validate_kimodo_keyframe_placements(current_placement_values,current_request_record.get('frames'))
    current_hash_value=hashlib.sha256()
    current_directory_flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    try:
        with ExitStack() as current_open_resources:
            current_job_descriptor=os.open(current_job_root,current_directory_flags)
            current_open_resources.callback(os.close,current_job_descriptor)
            current_root_descriptor=os.open('keyframes',current_directory_flags,dir_fd=current_job_descriptor)
            current_open_resources.callback(os.close,current_root_descriptor)
            for current_keyframe_identifier in sorted({current_item['id'] for current_item in current_valid_placements}):
                with ExitStack() as current_keyframe_resources:
                    current_keyframe_descriptor=os.open(current_keyframe_identifier,current_directory_flags,dir_fd=current_root_descriptor)
                    current_keyframe_resources.callback(os.close,current_keyframe_descriptor)
                    for current_file_name in ('record.json',MOTION_FILENAME,SKELETON_FILENAME,'preview.png'):
                        current_file_descriptor=os.open(current_file_name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=current_keyframe_descriptor)
                        with os.fdopen(current_file_descriptor,'rb') as current_file_stream:
                            current_before_stat=os.fstat(current_file_stream.fileno())
                            if not stat.S_ISREG(current_before_stat.st_mode):raise ValueError('작업 키프레임 파일 오류')
                            current_file_hash=hashlib.sha256()
                            for current_file_chunk in iter(lambda:current_file_stream.read(1048576),b''):
                                current_file_hash.update(current_file_chunk)
                            current_after_stat=os.fstat(current_file_stream.fileno())
                            current_path_stat=os.stat(current_file_name,dir_fd=current_keyframe_descriptor,follow_symlinks=False)
                            current_stat_fields=lambda current_stat_value:(current_stat_value.st_dev,current_stat_value.st_ino,current_stat_value.st_size,current_stat_value.st_mtime_ns,current_stat_value.st_ctime_ns)
                            if (
                                current_stat_fields(current_before_stat) != current_stat_fields(current_after_stat)
                                or current_stat_fields(current_after_stat) != current_stat_fields(current_path_stat)
                            ):
                                raise ValueError('검토 중 키프레임 파일이 변경됐습니다.')
                        current_hash_value.update((current_keyframe_identifier+'/'+current_file_name+'\0').encode('ascii'))
                        current_hash_value.update(current_file_hash.digest())
    except OSError as current_file_error:
        raise ValueError('작업 키프레임 파일을 확인할 수 없습니다.') from current_file_error
    return current_hash_value.hexdigest()


def validate_kimodo_job_keyframe_snapshots(current_job_root, current_request_record):
    """재개와 추론 전에 작업별 입력 사본과 출처를 확인한다."""
    current_placements = validate_kimodo_keyframe_placements(current_request_record['keyframes'], current_request_record['frames'])
    current_expected_hashes=current_request_record.get('keyframe_source_hashes')
    if 'keyframe_source_hashes' in current_request_record and (not isinstance(current_expected_hashes,dict) or set(current_expected_hashes)!={current_placement['id'] for current_placement in current_placements} or any(not isinstance(current_hash_value,str) or not re.fullmatch(r'[a-f0-9]{64}',current_hash_value) for current_hash_value in current_expected_hashes.values())):raise ValueError('작업 키프레임 원본 확인값 오류')
    current_saved_records = current_request_record.get('keyframe_snapshots')
    if not isinstance(current_saved_records, list) or len(current_saved_records) != len(current_placements):
        raise ValueError('작업의 키프레임 스냅샷 기록이 없습니다.')
    current_snapshots = []
    current_skeleton_signature = None
    for current_placement_record, current_saved_record in zip(current_placements,current_saved_records):
        if (
            not isinstance(current_saved_record, dict)
            or set(current_saved_record) != {'id', 'frame', 'source'}
            or current_saved_record['id'] != current_placement_record['id']
            or current_saved_record['frame'] != current_placement_record['frame']
        ):
            raise ValueError('키프레임 배치와 스냅샷이 일치하지 않습니다.')
        current_source_record,current_motion_arrays,current_skeleton_record = load_kimodo_keyframe_snapshot(current_job_root/'keyframes',current_placement_record['id'])
        if current_source_record != current_saved_record['source']:
            raise ValueError('키프레임 출처 기록이 변경되었습니다.')
        if (
            current_expected_hashes is not None
            and hash_kimodo_keyframe_source(current_source_record['files']) != current_expected_hashes[current_placement_record['id']]
        ):
            raise ValueError('검토한 키프레임 사본이 변경되었습니다.')
        current_signature_value = (current_skeleton_record['joint_names'],current_skeleton_record['parents'])
        if current_skeleton_signature is not None and current_signature_value != current_skeleton_signature:
            raise ValueError('키프레임 골격 구조가 서로 다릅니다.')
        current_skeleton_signature = current_signature_value
        current_snapshots.append(current_motion_arrays)
    return current_placements, current_snapshots


def build_kimodo_keyframe_constraints(current_job_root, current_request_record):
    """작업별 스냅샷을 공식 전신 키프레임 제약으로 변환한다."""
    from scipy.spatial.transform import Rotation
    current_placements, current_snapshots = validate_kimodo_job_keyframe_snapshots(current_job_root, current_request_record)
    current_origin_position = current_snapshots[0]['smooth_root_pos'][0,[0,2]].copy()
    current_constraint_record = {'type':'fullbody','frame_indices':[],'root_positions':[],'smooth_root_2d':[],'local_joints_rot':[]}
    for current_placement_record,current_motion_arrays in zip(current_placements,current_snapshots):
        current_root_position = current_motion_arrays['root_positions'][0].copy()
        current_root_position[[0,2]] -= current_origin_position
        current_smooth_position = current_motion_arrays['smooth_root_pos'][0,[0,2]] - current_origin_position
        current_constraint_record['frame_indices'].append(current_placement_record['frame']-1)
        current_constraint_record['root_positions'].append(current_root_position.tolist())
        current_constraint_record['smooth_root_2d'].append(current_smooth_position.tolist())
        current_constraint_record['local_joints_rot'].append(Rotation.from_matrix(current_motion_arrays['local_rot_mats'][0]).as_rotvec().tolist())
    return [current_constraint_record]


def list_kimodo_keyframe_records(current_keyframe_storage=KIMODO_KEYFRAME_STORAGE):
    """독립 보관된 키프레임 목록을 읽는다."""
    if not current_keyframe_storage.exists():
        return []
    current_keyframe_records = []
    for current_keyframe_root in sorted(current_keyframe_storage.iterdir()):
        if not re.fullmatch(r'[a-f0-9]{32}', current_keyframe_root.name):
            continue
        if current_keyframe_root.is_symlink() or not current_keyframe_root.is_dir():
            raise ValueError(f'키프레임 경로 오류: {current_keyframe_root.name}')
        current_record_path = current_keyframe_root / 'record.json'
        if current_record_path.is_symlink() or not current_record_path.is_file():
            raise ValueError(f'키프레임 기록 누락: {current_keyframe_root.name}')
        current_record_value = json.loads(current_record_path.read_text(encoding='utf-8'))
        if current_record_value.get('id') != current_keyframe_root.name:
            raise ValueError(f'키프레임 ID 불일치: {current_keyframe_root.name}')
        current_keyframe_records.append(current_record_value)
    return current_keyframe_records


def prepare_kimodo_keyframe_source(current_job_identifier, current_attempt_identifier, current_frame_number, current_tag_text, *, current_job_storage=KIMODO_JOB_STORAGE, current_source_snapshot=None):
    """저장 없이 기존 원본·프레임·골격·모션 계약을 검증한다."""
    if not isinstance(current_job_identifier, str) or not KIMODO_JOB_IDENTIFIER_PATTERN.fullmatch(current_job_identifier):
        raise ValueError('생성 ID 형식 오류')
    if not isinstance(current_attempt_identifier, str) or not KIMODO_ATTEMPT_IDENTIFIER_PATTERN.fullmatch(current_attempt_identifier):
        raise ValueError('시도 ID 형식 오류')
    if type(current_frame_number) is not int or current_frame_number < 1:
        raise ValueError('프레임 번호는 1 이상의 정수여야 합니다.')
    if not isinstance(current_tag_text, str) or not current_tag_text.strip() or len(current_tag_text.strip()) > 80:
        raise ValueError('태그는 1~80자의 문자열이어야 합니다.')
    current_attempt_root = current_job_storage / current_job_identifier / KIMODO_ATTEMPT_DIRECTORY / current_attempt_identifier
    if (
        not current_attempt_root.resolve().is_relative_to(current_job_storage.resolve())
        or any((current_path.is_symlink() for current_path in (current_job_storage / current_job_identifier, current_attempt_root.parent, current_attempt_root)))
    ):
        raise ValueError('원본 작업 경로 오류')
    current_result_path = current_attempt_root / ATTEMPT_RESULT_FILENAME
    current_skeleton_path = current_attempt_root / SKELETON_FILENAME
    current_status_path = current_job_storage / current_job_identifier / WORKER_STATUS_FILENAME
    for current_file_path in (current_status_path, current_result_path, current_skeleton_path):
        if current_file_path.is_symlink() or not current_file_path.is_file():
            raise ValueError(f'원본 결과 파일 누락: {current_file_path.name}')
    current_status_record = json.loads(current_status_path.read_text()) if current_source_snapshot is None else current_source_snapshot['status']
    if current_status_record.get('status') != WORKER_COMPLETED_STATE:
        raise ValueError('완료된 작업의 프레임만 저장할 수 있습니다.')
    current_result_record = json.loads(current_result_path.read_text()) if current_source_snapshot is None else current_source_snapshot['result']
    current_skeleton_bytes = current_skeleton_path.read_bytes() if current_source_snapshot is None else current_source_snapshot['skeleton']
    current_skeleton_record = json.loads(current_skeleton_bytes)
    if (
        current_result_record.get('attempt') != current_attempt_identifier
        or current_result_record.get('fps') != 30
        or current_skeleton_record.get('skeleton') != KIMODO_SKELETON
        or current_skeleton_record.get('fps') != 30
        or len(current_skeleton_record.get('joint_names', [])) != 77
        or len(current_skeleton_record.get('parents', [])) != 77
    ):
        raise ValueError('원본 시도 또는 SOMA 골격 계약 오류')
    current_frame_count = current_result_record.get('frames')
    if type(current_frame_count) is not int or not 1 <= current_frame_number <= current_frame_count:
        raise ValueError('원본 프레임 범위를 벗어났습니다.')
    current_horizontal_removed = current_result_record.get('remove_horizontal_motion', False)
    if type(current_horizontal_removed) is not bool:
        raise ValueError('원본 수평 이동 제거 기록 오류')
    current_motion_name = IN_PLACE_MOTION_FILENAME if current_horizontal_removed else MOTION_FILENAME
    current_motion_path = current_attempt_root / current_motion_name
    if current_motion_path.is_symlink() or not current_motion_path.is_file():
        raise ValueError(f'표시된 원본 모션 파일 누락: {current_motion_name}')
    current_preview_path = current_attempt_root / f'output-{current_frame_number-1:03d}.png'
    current_frame_hashes = current_result_record.get('frame_sha256')
    if (
        current_preview_path.is_symlink()
        or not current_preview_path.is_file()
        or not isinstance(current_frame_hashes, list)
        or len(current_frame_hashes) != current_frame_count
    ):
        raise ValueError('원본 프레임 미리보기 또는 해시 기록이 없습니다.')
    current_preview_bytes = current_preview_path.read_bytes() if current_source_snapshot is None else current_source_snapshot['preview']
    if (
        not isinstance(current_frame_hashes[current_frame_number - 1], str)
        or hashlib.sha256(current_preview_bytes).hexdigest() != current_frame_hashes[current_frame_number - 1]
    ):
        raise ValueError('원본 프레임 미리보기 해시가 일치하지 않습니다.')
    import io
    current_motion_input = current_motion_path if current_source_snapshot is None else io.BytesIO(current_source_snapshot['motion'])
    with np.load(current_motion_input, allow_pickle=False) as current_motion_archive:
        if set(current_motion_archive.files) != set(KIMODO_FRAME_ARRAY_SHAPES):
            raise ValueError('원본 모션 필드 오류')
        current_frame_arrays = {}
        for current_array_name, current_array_shape in KIMODO_FRAME_ARRAY_SHAPES.items():
            current_array_value = current_motion_archive[current_array_name]
            current_valid_dtype = valid_motion_dtype(current_array_name, current_array_value.dtype)
            if (
                current_array_value.shape != (current_frame_count, *current_array_shape)
                or not current_valid_dtype
                or not np.isfinite(current_array_value).all()
            ):
                raise ValueError(f'원본 모션 배열 오류: {current_array_name}')
            current_frame_arrays[current_array_name] = current_array_value[current_frame_number-1:current_frame_number].copy()
    current_review_hash = hashlib.sha256()
    current_review_metadata = {'job_id':current_job_identifier,'attempt_id':current_attempt_identifier,'frame':current_frame_number,'tag':current_tag_text.strip(),'fps':30,'frame_count':current_frame_count,'source_motion':current_motion_name,'image_sha256':current_frame_hashes[current_frame_number-1]}
    current_review_hash.update(json.dumps(current_review_metadata,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
    for current_review_bytes in (current_skeleton_bytes,current_preview_bytes):
        current_review_hash.update(len(current_review_bytes).to_bytes(8,'big'))
        current_review_hash.update(current_review_bytes)
    for current_array_name in sorted(current_frame_arrays):
        current_frame_array=current_frame_arrays[current_array_name]
        current_array_metadata=json.dumps([current_array_name,current_frame_array.dtype.str,list(current_frame_array.shape)],separators=(',',':')).encode()
        current_array_bytes=current_frame_array.tobytes(order='C')
        current_review_hash.update(len(current_array_metadata).to_bytes(8,'big'))
        current_review_hash.update(current_array_metadata)
        current_review_hash.update(len(current_array_bytes).to_bytes(8,'big'))
        current_review_hash.update(current_array_bytes)
    return {'frame_arrays':current_frame_arrays,'skeleton_bytes':current_skeleton_bytes,'preview_bytes':current_preview_bytes,'source_motion':current_motion_name,'frame_count':current_frame_count,'review_sha256':current_review_hash.hexdigest()}


def save_kimodo_keyframe_record(current_job_identifier, current_attempt_identifier, current_frame_number, current_tag_text, *, current_job_storage=KIMODO_JOB_STORAGE, current_keyframe_storage=KIMODO_KEYFRAME_STORAGE, expected_review_sha256=None):
    """공통 원본 검증 결과를 사용해 프레임을 원본과 독립 보관한다."""
    if (
        expected_review_sha256 is not None
        and (not isinstance(expected_review_sha256, str) or not re.fullmatch('[a-f0-9]{64}', expected_review_sha256))
    ):
        raise ValueError('키프레임 검토 해시 형식 오류')
    current_prepared_value=prepare_kimodo_keyframe_source(current_job_identifier,current_attempt_identifier,current_frame_number,current_tag_text,current_job_storage=current_job_storage)
    if expected_review_sha256 is not None and current_prepared_value['review_sha256']!=expected_review_sha256:
        raise ValueError('키프레임 원본 또는 검토 입력이 변경됐습니다.')
    return save_prepared_kimodo_keyframe_record(current_job_identifier,current_attempt_identifier,current_frame_number,current_tag_text,current_prepared_value,current_keyframe_storage=current_keyframe_storage)


def save_prepared_kimodo_keyframe_record(current_job_identifier,current_attempt_identifier,current_frame_number,current_tag_text,current_prepared_value,*,current_keyframe_storage=KIMODO_KEYFRAME_STORAGE):
    """검증된 동일 메모리 사본을 새 키프레임으로 기록한다."""
    current_frame_arrays=current_prepared_value['frame_arrays']
    current_skeleton_bytes=current_prepared_value['skeleton_bytes']
    current_preview_bytes=current_prepared_value['preview_bytes']
    current_motion_name=current_prepared_value['source_motion']
    current_keyframe_storage.mkdir(parents=True, exist_ok=True)
    current_keyframe_identifier = uuid.uuid4().hex
    current_temporary_root = Path(tempfile.mkdtemp(prefix='.keyframe-', dir=current_keyframe_storage))
    try:
        np.savez_compressed(current_temporary_root / MOTION_FILENAME, **current_frame_arrays)
        (current_temporary_root / SKELETON_FILENAME).write_bytes(current_skeleton_bytes)
        (current_temporary_root / 'preview.png').write_bytes(current_preview_bytes)
        current_file_hashes = {current_file_name: hashlib.sha256((current_temporary_root / current_file_name).read_bytes()).hexdigest() for current_file_name in (MOTION_FILENAME, SKELETON_FILENAME,'preview.png')}
        current_keyframe_record = {'id': current_keyframe_identifier, 'tag': current_tag_text.strip(), 'source_job': current_job_identifier, 'source_attempt': current_attempt_identifier, 'source_frame': current_frame_number, 'source_fps': 30, 'source_motion':current_motion_name, 'files': current_file_hashes}
        (current_temporary_root / 'record.json').write_text(json.dumps(current_keyframe_record, ensure_ascii=False), encoding='utf-8')
        current_temporary_root.rename(current_keyframe_storage / current_keyframe_identifier)
        return current_keyframe_record
    except BaseException:
        shutil.rmtree(current_temporary_root, ignore_errors=True)
        raise
