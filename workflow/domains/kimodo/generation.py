"""공용 대기열·누적 이력·실제 파일 삭제 계약을 사용하는 Kimodo 서비스."""
from generators.kimodo.generation_contract import (
    POSE_COMPLETED,
    POSE_UNRECORDED,
    POSE_WARNING,
    REFERENCE_ANALYSIS_ACTION,
)
from generators.kimodo.face_contract import DEPTH_FILENAME
from workflow.domains.kimodo.motion_contract import KIMODO_ATTEMPT_DIRECTORY
from workflow.common.gpu_job_contract import (
    KIMODO_GENERATOR_SERVICE,
    WORKER_CANCELLED_STATE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_PAUSED_STATE,
    WORKER_QUEUED_STATE,
    WORKER_RUNNING_STATE,
)
from workflow.common.management_commands import (
    MODEL_PREPARATION_FAILED,
    MODEL_PREPARATION_RUNNING,
    PREPARATION_COMMAND_NAME,
)
from workflow.common.preparation_contract import (
    MODEL_PREPARATION_COMPLETED,
    MODEL_PREPARATION_IDLE,
    INACTIVE_PREPARATION_STATES,
    preparation_resume_availability,
    RESUME_INPUT_UNKNOWN,
)
from pathlib import Path
from workflow.common.model_prepare_process import inspect_registered_preparation, start_registered_preparation

from workflow.common.management_transport import send_management_json_response
from generators.kimodo.contracts import KIMODO_JOB_STORAGE,KIMODO_ENVIRONMENT_PYTHON,inspect_kimodo_assets,validate_kimodo_assets,validate_kimodo_request
from workflow.common.reference_video_generation import ReferenceVideoGenerationManager

KIMODO_ROUTE = '/' + KIMODO_GENERATOR_SERVICE
KIMODO_JOBS_PATH = KIMODO_ROUTE + '/jobs'


def inspect_kimodo_preparation_for_resume(current_workflow_root):
    """모델 준비 충돌을 확인하지 못하면 재개를 차단한다."""
    import fcntl
    import json
    import os
    from workflow.common.model_prepare_process import resolve_model_preparation_root
    current_preparation_root=resolve_model_preparation_root(current_workflow_root,KIMODO_GENERATOR_SERVICE)
    if current_preparation_root.is_symlink():raise ValueError('모델 준비 경로 오류')
    try:
        current_preparation_root.stat()
    except FileNotFoundError:
        return MODEL_PREPARATION_IDLE
    current_lock_path=current_preparation_root/'worker.lock'
    if current_lock_path.is_symlink():raise ValueError('모델 준비 잠금 경로 오류')
    try:
        current_lock_descriptor=os.open(current_lock_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o666)
        with os.fdopen(current_lock_descriptor,'a') as current_lock_stream:
            try:fcntl.flock(current_lock_stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return MODEL_PREPARATION_RUNNING
            current_status_path=current_preparation_root/'status.json'
            if current_status_path.is_symlink():raise ValueError('모델 준비 상태 경로 오류')
            try:current_status_record=json.loads(current_status_path.read_text(encoding='utf-8'))
            except FileNotFoundError:return MODEL_PREPARATION_IDLE
            if not isinstance(current_status_record,dict) or current_status_record.get('status') not in INACTIVE_PREPARATION_STATES:
                raise ValueError('모델 준비 상태를 확인할 수 없습니다.')
            return current_status_record['status']
    except (OSError,TypeError,json.JSONDecodeError) as current_preparation_error:
        raise ValueError('모델 준비 상태를 확인할 수 없습니다.') from current_preparation_error


class KimodoGenerationManager(ReferenceVideoGenerationManager):
    def __init__(self):
        super().__init__(KIMODO_ROUTE,KIMODO_JOB_STORAGE,'generators/kimodo/worker.py',validate_kimodo_request,validate_kimodo_assets,self.inspect_model_preparation)
        from workflow.domains.kimodo.keyframe_storage import KIMODO_KEYFRAME_STORAGE
        self.keyframe_storage_root = KIMODO_KEYFRAME_STORAGE

    def select_generation_python(self, saved_request_record=None):
        return KIMODO_ENVIRONMENT_PYTHON

    def inspect_model_preparation(self):
        from workflow.common.model_licenses import add_license_status
        with self.current_request_lock:
            current_asset_status = inspect_kimodo_assets()
            current_prepare_state = inspect_registered_preparation(Path(__file__).resolve().parents[3], KIMODO_GENERATOR_SERVICE)
            if current_prepare_state == MODEL_PREPARATION_RUNNING:
                current_asset_status.update(ready=False, message='모델 다운로드 및 무결성 확인 중입니다.')
            elif current_prepare_state == MODEL_PREPARATION_FAILED and not current_asset_status['ready']:
                current_asset_status['message'] = '모델 준비 실패. 상세 오류는 .local/model-preparation/kimodo/worker.log 및 .tmp/test/kimodo-prepare/ 로그를 확인하세요.'
            return add_license_status({**current_asset_status, 'preparation_status': current_prepare_state}, KIMODO_GENERATOR_SERVICE)

    def start_model_preparation(self):
        from workflow.common.model_licenses import license_preparation_needed
        with self.current_request_lock:
            current_workflow_root = Path(__file__).resolve().parents[3]
            if inspect_registered_preparation(current_workflow_root, KIMODO_GENERATOR_SERVICE) == MODEL_PREPARATION_RUNNING:
                return {'preparation_status': MODEL_PREPARATION_RUNNING}
            if inspect_kimodo_assets()['ready']:
                if license_preparation_needed(KIMODO_GENERATOR_SERVICE):
                    return start_registered_preparation(current_workflow_root, KIMODO_GENERATOR_SERVICE, licenses_only=True)
                return {'preparation_status': MODEL_PREPARATION_COMPLETED}
            license_preparation_needed(KIMODO_GENERATOR_SERVICE)
            try:
                return start_registered_preparation(current_workflow_root, KIMODO_GENERATOR_SERVICE)
            except OSError as current_start_error:
                raise ValueError('모델 다운로드를 시작할 수 없습니다.') from current_start_error

    def preview_generation_cleanup(self):
        from workflow.common.generation_cleanup import describe_cleanup_excluding_blocked, hold_cleanup_preview_guard
        from workflow.domains.image.image_generation import MANAGER_HISTORY_LOCK
        with hold_cleanup_preview_guard(self.job_storage_root):
            with self.current_request_lock:
                with MANAGER_HISTORY_LOCK:
                    current_cleanup_targets=self.list_cleanup_targets()
                return describe_cleanup_excluding_blocked(self.job_storage_root,current_cleanup_targets)

    def clear_image_generation_files(self,current_expected_jobs=None):
        """현재 실행·대기 및 검증 불가 작업은 건드리지 않고 확인된 종료 작업만 정리한다."""
        from workflow.common.generation_cleanup import describe_cleanup_excluding_blocked,delete_generation_job_files
        from workflow.domains.image.image_generation import MANAGER_HISTORY_LOCK
        with self.current_request_lock, MANAGER_HISTORY_LOCK:
            current_preview_record=describe_cleanup_excluding_blocked(self.job_storage_root,self.list_cleanup_targets())
            if current_expected_jobs is not None and current_expected_jobs!=current_preview_record['jobs']:
                raise ValueError('삭제 대상 또는 상태가 변경되었습니다. 삭제 대상을 다시 확인하세요.')
            if not current_preview_record['jobs']:
                raise ValueError('삭제 가능한 종료 작업이 없습니다.')
            current_job_targets=[self.job_storage_root/current_job_record['path'] for current_job_record in current_preview_record['jobs']]
            current_index_targets=[self.history_storage_path()/(current_job_record['path']+'.json') for current_job_record in current_preview_record['jobs']]
            current_cleanup_result=delete_generation_job_files(self.job_storage_root,current_job_targets,current_index_targets,current_preview_record['jobs'])
            if self.current_job_identifier in {current_job_record['path'] for current_job_record in current_preview_record['jobs']}:
                self.current_job_identifier=None
            return {**current_cleanup_result,'skipped_jobs':current_preview_record['blocked_jobs']}

    def read_kimodo_recorded_active_status(self):
        """상태 파일만 읽는다. 기록은 실제 프로세스 생존이나 종료를 보증하지 않는다."""
        import json
        import re
        current_active_identifiers=[]
        current_unknown_count=0
        if self.job_storage_root.is_symlink():
            raise ValueError('Kimodo 작업 저장소 심볼릭 링크는 허용하지 않습니다.')
        if self.job_storage_root.exists():
            for current_job_path in self.job_storage_root.iterdir():
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}',current_job_path.name):
                    continue
                try:
                    if current_job_path.is_symlink() or not current_job_path.is_dir():
                        raise ValueError('Kimodo 작업 경로 오류')
                    current_status_path=current_job_path/'status.json'
                    if current_status_path.is_symlink() or not current_status_path.is_file():
                        raise ValueError('Kimodo 작업 상태 누락')
                    current_status_record=json.loads(current_status_path.read_text(encoding='utf-8'))
                    if (
                        not isinstance(current_status_record, dict)
                        or current_status_record.get('status') not in (WORKER_QUEUED_STATE, WORKER_RUNNING_STATE, WORKER_COMPLETED_STATE, WORKER_FAILED_STATE, WORKER_CANCELLED_STATE, WORKER_PAUSED_STATE)
                    ):
                        raise ValueError('Kimodo 작업 상태 형식 오류')
                    if current_status_record['status'] in (WORKER_QUEUED_STATE,WORKER_RUNNING_STATE):
                        current_active_identifiers.append(current_job_path.name)
                except (OSError,ValueError,TypeError):
                    current_unknown_count+=1
        current_active_identifiers.sort(reverse=True)
        return {'running':bool(current_active_identifiers),'id':current_active_identifiers[0] if current_active_identifiers else None,'count':len(current_active_identifiers),'unknown_count':current_unknown_count,'note':'상태 파일 기록이며 확인 불가 기록과 실제 프로세스 생존·종료는 별도 확인이 필요합니다.'}

    def preview_kimodo_resume_records(self,current_job_identifier):
        """기존 기록과 키프레임의 검토 시점 상태만 확인하며 재개하지 않는다."""
        import re
        from workflow.common.gpu_job_queue import preview_gpu_resume_records
        from workflow.domains.image.image_generation import WORKFLOW_ROOT_PATH
        if (
            not isinstance(current_job_identifier, str)
            or not re.fullmatch('\\d{4}-\\d{2}-\\d{2}_\\d{2}-\\d{2}-\\d{2}-[a-f0-9]{8}', current_job_identifier)
        ):
            raise ValueError('Kimodo 작업 ID 형식 오류')
        current_job_directory=self.job_storage_root/current_job_identifier
        if current_job_directory.is_symlink() or not current_job_directory.is_dir():
            raise ValueError('Kimodo 작업을 확인할 수 없습니다.')
        current_expected_command=[str(self.select_generation_python()),str(WORKFLOW_ROOT_PATH/self.select_generation_runner()),'--job-dir',str(current_job_directory)]
        from workflow.domains.kimodo.keyframe_storage import fingerprint_kimodo_job_keyframes
        import json
        current_keyframe_fingerprints=[]
        def inspect_kimodo_resume_inputs(current_request_value):
            current_before_fingerprint=fingerprint_kimodo_job_keyframes(current_job_directory,current_request_value)
            self.validate_generation_resume(current_job_directory)
            current_after_fingerprint=fingerprint_kimodo_job_keyframes(current_job_directory,current_request_value)
            if current_before_fingerprint!=current_after_fingerprint:raise ValueError('검토 중 키프레임이 변경됐습니다.')
            current_keyframe_fingerprints.append(current_after_fingerprint)
        with self.current_request_lock:
            try:
                current_preparation_state=inspect_kimodo_preparation_for_resume(Path(__file__).resolve().parents[3])
                current_resume_availability = preparation_resume_availability(current_preparation_state)
            except (OSError,ValueError,TypeError):
                current_resume_availability=RESUME_INPUT_UNKNOWN
            current_preview_record=preview_gpu_resume_records(current_job_directory,self.select_generation_service(),current_expected_command,inspect_kimodo_resume_inputs)
            current_request_record=json.loads((current_job_directory/'request.json').read_text())
            if fingerprint_kimodo_job_keyframes(current_job_directory,current_request_record)!=current_keyframe_fingerprints[0]:raise ValueError('검토 중 키프레임이 변경됐습니다.')
        return {'id':current_job_identifier,'service':KIMODO_GENERATOR_SERVICE,**current_preview_record,'keyframe_fingerprint':current_keyframe_fingerprints[0],'resume_availability':current_resume_availability,'note':'작업 기록·키프레임과 모델 준비 충돌을 조회한 시점의 결과입니다. 접수 시 다시 확인하며 GPU 가용성은 별도입니다.'}

    def resume_kimodo_reviewed_records(self,current_job_identifier,current_expected_fingerprint,current_keyframe_fingerprint):
        """검토한 기록·키프레임을 공용 재개 잠금에서 다시 확인한다."""
        import json
        import re
        from workflow.common.gpu_job_queue import resume_gpu_generation
        from workflow.domains.image.image_generation import WORKFLOW_ROOT_PATH
        from workflow.domains.kimodo.keyframe_storage import fingerprint_kimodo_job_keyframes
        if not isinstance(current_job_identifier,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}',current_job_identifier):raise ValueError('Kimodo 작업 ID 형식 오류')
        if not isinstance(current_expected_fingerprint,str) or not re.fullmatch(r'[a-f0-9]{64}',current_expected_fingerprint):raise ValueError('재개 확인값 오류')
        if current_keyframe_fingerprint is not None and (not isinstance(current_keyframe_fingerprint,str) or not re.fullmatch(r'[a-f0-9]{64}',current_keyframe_fingerprint)):raise ValueError('키프레임 확인값 오류')
        current_job_directory=self.job_storage_root/current_job_identifier
        if current_job_directory.is_symlink() or not current_job_directory.is_dir():raise ValueError('Kimodo 작업을 확인할 수 없습니다.')
        current_expected_command=[str(self.select_generation_python()),str(WORKFLOW_ROOT_PATH/self.select_generation_runner()),'--job-dir',str(current_job_directory)]
        def validate_kimodo_resume_guard(current_checked_directory):
            current_preparation_state=inspect_kimodo_preparation_for_resume(Path(__file__).resolve().parents[3])
            if current_preparation_state not in INACTIVE_PREPARATION_STATES:
                raise ValueError('모델 준비가 진행 중이거나 상태를 확인할 수 없습니다.')
            current_request_record=json.loads((current_checked_directory/'request.json').read_text())
            if fingerprint_kimodo_job_keyframes(current_checked_directory,current_request_record)!=current_keyframe_fingerprint:raise ValueError('검토한 키프레임이 변경됐습니다.')
            self.validate_generation_resume(current_checked_directory)
            if fingerprint_kimodo_job_keyframes(current_checked_directory,current_request_record)!=current_keyframe_fingerprint:raise ValueError('검토 중 키프레임이 변경됐습니다.')
        with self.current_request_lock:
            return resume_gpu_generation(current_job_directory,expected_resume_fingerprint=current_expected_fingerprint,expected_resume_service=self.select_generation_service(),expected_resume_command=current_expected_command,resume_validation_callback=validate_kimodo_resume_guard)

    def handle_image_request(self, current_http_handler):
        """게이트웨이에서 검증한 모델 준비·키프레임 명령을 처리한다."""
        import json
        from urllib.parse import urlsplit
        current_request_path = urlsplit(current_http_handler.path).path
        current_command_payload = getattr(current_http_handler, 'management_command_payload', None)
        if current_request_path == '/kimodo/resume/reviewed':
            if (
                current_http_handler.command != 'POST'
                or not isinstance(current_command_payload, dict)
                or set(current_command_payload) != {'id', 'expected_resume_fingerprint', 'keyframe_fingerprint'}
            ):
                raise ValueError('Kimodo 재개에는 작업 ID와 검토한 두 확인값이 필요합니다.')
            current_result_value=self.resume_kimodo_reviewed_records(current_command_payload['id'],current_command_payload['expected_resume_fingerprint'],current_command_payload['keyframe_fingerprint'])
            send_management_json_response(current_http_handler,200,current_result_value)
            return True
        if current_request_path == '/kimodo/resume/preview':
            if current_http_handler.command!='POST' or not isinstance(current_command_payload,dict) or set(current_command_payload)!={'id'}:
                raise ValueError('Kimodo 재개 검토에는 작업 ID만 필요합니다.')
            send_management_json_response(current_http_handler,200,self.preview_kimodo_resume_records(current_command_payload['id']))
            return True
        if current_request_path == '/kimodo/active-observe':
            if current_http_handler.command != 'GET' or current_command_payload != {}:
                raise ValueError('Kimodo 기록 관측은 입력을 받지 않습니다.')
            send_management_json_response(current_http_handler,200,self.read_kimodo_recorded_active_status())
            return True
        if current_request_path == '/kimodo/migraphx-build-observe':
            if current_http_handler.command != 'GET' or current_command_payload != {}:
                raise ValueError('MIGraphX 기록 조회에는 입력을 전달할 수 없습니다.')
            from workflow.domains.kimodo.migraphx_build import inspect_recorded_pose_build_status
            send_management_json_response(current_http_handler,200,inspect_recorded_pose_build_status())
            return True
        if current_request_path in ('/kimodo/migraphx-build', '/kimodo/migraphx-build-status'):
            from workflow.domains.kimodo.migraphx_build import inspect_pose_build_status, start_pose_build_job
            current_expected_method = 'POST' if current_request_path.endswith('/migraphx-build') else 'GET'
            if current_http_handler.command != current_expected_method or current_command_payload != {}:
                raise ValueError('MIGraphX 빌드 명령 형식 오류')
            current_build_status = start_pose_build_job() if current_expected_method == 'POST' else inspect_pose_build_status()
            send_management_json_response(current_http_handler, 200, current_build_status)
            return True
        if (
            current_request_path == KIMODO_JOBS_PATH
            and current_http_handler.command == 'POST'
            and isinstance(current_command_payload, dict)
            and current_command_payload.get('action') == PREPARATION_COMMAND_NAME
        ):
            if set(current_command_payload) != {'action'}:
                raise ValueError('Kimodo 모델 준비는 추가 입력을 받지 않습니다.')
            send_management_json_response(current_http_handler, 200, self.start_model_preparation())
            return True
        if current_request_path not in ('/kimodo/keyframes/save', '/kimodo/keyframes/source-review', '/kimodo/keyframes/save-reviewed', '/kimodo/keyframes/list', '/kimodo/keyframes/preview', '/kimodo/keyframes/replace', '/kimodo/keyframes/retire'):
            return super().handle_image_request(current_http_handler)
        try:
            if current_http_handler.command != 'POST' or not hasattr(current_http_handler, 'management_command_payload'):
                raise ValueError('키프레임 명령은 공용 게이트웨이를 통해 요청해야 합니다.')
            current_request_record = current_http_handler.management_command_payload
            if not isinstance(current_request_record, dict):
                raise ValueError('키프레임 요청은 객체여야 합니다.')
            from workflow.domains.kimodo.keyframe_storage import list_kimodo_keyframe_records, save_kimodo_keyframe_record, load_kimodo_keyframe_snapshot, resolve_kimodo_keyframe_storage, KIMODO_EXAMPLE_KEYFRAME_STORAGE, KIMODO_EXAMPLE_KEYFRAME_IDENTIFIERS, KIMODO_KEYFRAME_STORAGE
            from workflow.domains.image.image_generation import MANAGER_HISTORY_LOCK
            if current_request_path.endswith('/source-review') or current_request_path.endswith('/save-reviewed'):
                current_expected_fields={'job_id','attempt_id','frame','tag'}
                if current_request_path.endswith('/save-reviewed'):current_expected_fields.add('review_sha256')
                if set(current_request_record)!=current_expected_fields:raise ValueError('키프레임 검토 또는 저장 필드 오류')
                from workflow.domains.hermes_agent.kimodo_frame_observer import prepare_reviewed_kimodo_keyframe_source
                from workflow.domains.kimodo.keyframe_storage import save_prepared_kimodo_keyframe_record
                with self.current_request_lock, MANAGER_HISTORY_LOCK:
                    current_review_record,current_prepared_value=prepare_reviewed_kimodo_keyframe_source(current_request_record['job_id'],current_request_record['attempt_id'],current_request_record['frame'],current_request_record['tag'],current_job_storage=self.job_storage_root)
                    if current_request_path.endswith('/source-review'):
                        current_response_record=current_review_record
                    else:
                        if not isinstance(current_request_record['review_sha256'],str) or current_request_record['review_sha256']!=current_review_record['review_sha256']:raise ValueError('키프레임 검토 결과가 변경됐습니다.')
                        current_response_record=save_prepared_kimodo_keyframe_record(current_request_record['job_id'],current_request_record['attempt_id'],current_request_record['frame'],current_request_record['tag'],current_prepared_value,current_keyframe_storage=self.keyframe_storage_root)
            elif current_request_path.endswith('/retire'):
                if set(current_request_record) != {'ids'}:
                    raise ValueError('키프레임 폐기에는 ids 배열이 필요합니다.')
                from workflow.domains.kimodo.keyframe_storage import retire_kimodo_keyframe_records
                with self.current_request_lock, MANAGER_HISTORY_LOCK:
                    current_response_record = retire_kimodo_keyframe_records(self.keyframe_storage_root,current_request_record['ids'])
            elif current_request_path.endswith('/replace'):
                if set(current_request_record) != {'old_id','new_id'}:
                    raise ValueError('키프레임 교체에는 old_id와 new_id가 필요합니다.')
                from workflow.domains.kimodo.keyframe_storage import replace_kimodo_keyframe_record
                with self.current_request_lock, MANAGER_HISTORY_LOCK:
                    current_response_record = replace_kimodo_keyframe_record(self.keyframe_storage_root,current_request_record['old_id'],current_request_record['new_id'])
            elif current_request_path.endswith('/list'):
                if current_request_record:
                    raise ValueError('키프레임 목록은 입력을 받지 않습니다.')
                current_records = list_kimodo_keyframe_records(self.keyframe_storage_root)
                if self.keyframe_storage_root == KIMODO_KEYFRAME_STORAGE:
                    current_records += [load_kimodo_keyframe_snapshot(KIMODO_EXAMPLE_KEYFRAME_STORAGE,current_identifier)[0] for current_identifier in sorted(KIMODO_EXAMPLE_KEYFRAME_IDENTIFIERS)]
                current_response_record = {'records': current_records}
            elif current_request_path.endswith('/preview'):
                if set(current_request_record) != {'id'}:
                    raise ValueError('키프레임 미리보기에는 ID가 필요합니다.')
                import base64
                current_source_storage = resolve_kimodo_keyframe_storage(self.keyframe_storage_root,current_request_record['id'])
                current_keyframe_record,_,current_skeleton_value = load_kimodo_keyframe_snapshot(current_source_storage,current_request_record['id'])
                from workflow.domains.kimodo.keyframe_storage import read_bounded_kimodo_keyframe_file,KIMODO_KEYFRAME_FILE_LIMITS
                current_preview_bytes=read_bounded_kimodo_keyframe_file(current_source_storage/current_keyframe_record['id']/'preview.png',KIMODO_KEYFRAME_FILE_LIMITS['preview.png'])
                import hashlib, json
                if hashlib.sha256(current_preview_bytes).hexdigest()!=current_keyframe_record['files']['preview.png']:raise ValueError('키프레임 미리보기가 변경됐습니다.')
                current_skeleton_signature=json.dumps([current_skeleton_value['joint_names'],current_skeleton_value['parents']],ensure_ascii=False,separators=(',',':')).encode()
                current_response_record={'record':current_keyframe_record,'image_base64':base64.b64encode(current_preview_bytes).decode('ascii'),'skeleton_signature_sha256':hashlib.sha256(current_skeleton_signature).hexdigest()}
            else:
                if set(current_request_record) != {'job_id', 'attempt_id', 'frame', 'tag'}:
                    raise ValueError('키프레임 저장 필드 오류')
                with self.current_request_lock, MANAGER_HISTORY_LOCK:
                    current_response_record = save_kimodo_keyframe_record(current_request_record['job_id'],current_request_record['attempt_id'],current_request_record['frame'],current_request_record['tag'],current_job_storage=self.job_storage_root,current_keyframe_storage=self.keyframe_storage_root)
            current_response_status = 200
        except (ValueError, OSError, KeyError, TypeError) as current_request_error:
            current_response_record = {'error': str(current_request_error)}
            current_response_status = 400
        current_response_bytes = json.dumps(current_response_record,ensure_ascii=False).encode()
        current_http_handler.send_response(current_response_status)
        current_http_handler.send_header('Content-Type','application/json; charset=utf-8')
        current_http_handler.send_header('Content-Length',str(len(current_response_bytes)))
        current_http_handler.end_headers()
        current_http_handler.wfile.write(current_response_bytes)
        return True

    def validate_generation_runtime(self,saved_request_record=None):
        super().validate_generation_runtime(saved_request_record)
        from generators.kimodo.dwpose_runtime import validate_pose_assets
        validate_pose_assets()
        if saved_request_record and (saved_request_record.get('images') or saved_request_record.get('references')):
            from generators.kimodo.reference_extraction import validate_reference_pose_runtime
            validate_reference_pose_runtime()

    def validate_generation_request(self, current_request_record):
        current_validated_request = super().validate_generation_request(current_request_record)
        if current_validated_request.get('keyframes'):
            from workflow.domains.kimodo.keyframe_storage import load_kimodo_keyframe_snapshot, resolve_kimodo_keyframe_storage
            for current_placement_record in current_validated_request['keyframes']:
                load_kimodo_keyframe_snapshot(resolve_kimodo_keyframe_storage(self.keyframe_storage_root,current_placement_record['id']),current_placement_record['id'])
        return current_validated_request

    def validate_generation_resume(self,selected_job_directory):
        import json
        current_saved_request=json.loads((selected_job_directory/'request.json').read_text())
        if current_saved_request.get('action')==REFERENCE_ANALYSIS_ACTION:
            raise ValueError('참조 추출 검증은 모션 생성 재개 대상이 아닙니다. 참조 입력을 불러와 새 작업을 생성하세요.')
        if current_saved_request.get('keyframes'):
            from workflow.domains.kimodo.keyframe_storage import validate_kimodo_job_keyframe_snapshots
            validate_kimodo_job_keyframe_snapshots(selected_job_directory,current_saved_request)
        self.validate_generation_runtime(current_saved_request)

    def save_generation_attachments(self, current_job_root, current_request_record):
        current_saved_record = super().save_generation_attachments(current_job_root, current_request_record)
        if current_saved_record.get('keyframes'):
            from workflow.domains.kimodo.keyframe_storage import snapshot_kimodo_keyframes
            current_snapshot_records = snapshot_kimodo_keyframes(current_job_root,current_saved_record['keyframes'],current_keyframe_storage=self.keyframe_storage_root,current_expected_hashes=current_saved_record.get('keyframe_source_hashes'))
            current_saved_record = {**current_saved_record,'keyframe_snapshots':current_snapshot_records}
        return current_saved_record

    def read_generation_status_record(self,current_job_root,fallback_status_record=None,include_log_value=False):
        current_status_record = super().read_generation_status_record(current_job_root,fallback_status_record,include_log_value)
        if current_status_record.get('video'):
            import json
            current_result_record = json.loads((current_job_root/'result.json').read_text())
            current_status_record['attempt']=current_result_record['attempt']
            current_frame_count=current_result_record.get('frames')
            if type(current_frame_count) is int and current_frame_count > 0:
                current_status_record['source_frame_count']=current_frame_count
            current_status_record['dwpose_status']=current_result_record.get('dwpose_status',POSE_COMPLETED if current_result_record.get('dwpose_videos') else POSE_UNRECORDED)
            current_status_record['direct_pose_status']=POSE_COMPLETED if current_result_record.get('direct_pose_videos') else POSE_UNRECORDED
            current_status_record['quality_warnings']=current_result_record.get('quality_warnings',[])
            current_error_path=current_job_root/KIMODO_ATTEMPT_DIRECTORY/current_result_record['attempt']/'dwpose-error.json'
            if current_error_path.is_file():
                current_status_record['dwpose_error']=json.loads(current_error_path.read_text())['error']
            elif current_status_record['dwpose_status']==POSE_WARNING:
                # 구조화 오류가 없던 과거 기록에서 명시된 검출 오류만 읽는다.
                import re
                current_log_path=current_job_root/'worker.log'
                if current_log_path.is_file():
                    with current_log_path.open('rb') as current_log_stream:
                        current_log_stream.seek(max(0,current_log_path.stat().st_size-32768))
                        current_log_tail=current_log_stream.read().decode(errors='replace')
                    current_error_matches=re.findall(r'^ValueError: (단일 인체 검출 필요: \d+프레임)$',current_log_tail,re.MULTILINE)
                    if current_error_matches:
                        current_status_record['dwpose_error']=current_error_matches[-1]
            if current_result_record.get('soma_render_videos'):
                current_status_record['preprocess_videos'] = {f'SOMA 렌더 · {current_direction_name}': current_status_record['video'].rsplit('/', 1)[0]+'/'+current_video_name for current_direction_name, current_video_name in current_result_record['soma_render_videos'].items()}
            if current_result_record.get('direct_pose_videos'):
                current_status_record.setdefault('preprocess_videos',{}).update({f'직접 포즈 · {current_direction_name}':current_status_record['video'].rsplit('/',1)[0]+'/'+current_video_name for current_direction_name,current_video_name in current_result_record['direct_pose_videos'].items()})
            if current_result_record.get('dwpose_videos'):
                current_status_record.setdefault('preprocess_videos',{}).update({f'DWPose 포즈 · {current_direction_name}':current_status_record['video'].rsplit('/',1)[0]+'/'+current_video_name for current_direction_name,current_video_name in current_result_record['dwpose_videos'].items()})
            current_status_record['reference_analysis_only']=current_result_record.get('reference_analysis_only',False)
            current_status_record['openpose_scale_percent'] = current_result_record.get('openpose_scale_percent',100.0)
            current_status_record['reference_proportions'] = current_result_record.get('reference_proportions',False)
            current_reference_record_path=current_job_root/KIMODO_ATTEMPT_DIRECTORY/current_result_record['attempt']/'reference-proportions.json'
            if current_reference_record_path.is_file():
                current_reference_record=json.loads(current_reference_record_path.read_text())
                current_status_record['reference_observation_count']=current_reference_record.get('observation_count',current_reference_record.get('image_count',0))
            if current_result_record.get('face_anchor_depth'):
                from workflow.domains.kimodo.face_anchor_depth import read_face_anchor_depth_summary
                current_depth_path = current_job_root / KIMODO_ATTEMPT_DIRECTORY / current_result_record['attempt'] / DEPTH_FILENAME
                try:
                    if (
                        current_result_record['face_anchor_depth'] != DEPTH_FILENAME
                        or current_depth_path.is_symlink()
                        or not current_depth_path.resolve().is_relative_to(current_job_root.resolve())
                        or not current_depth_path.is_file()
                    ):
                        raise ValueError('얼굴 앵커 깊이 파일 누락 또는 경로 오류')
                    current_depth_stat=current_depth_path.stat()
                    current_status_record['face_anchor_depth_summary']=read_face_anchor_depth_summary(str(current_depth_path.resolve()),current_depth_stat.st_mtime_ns,current_depth_stat.st_size,current_frame_count,tuple(current_result_record.get('soma_render_videos',{})))
                except (ValueError,OSError,KeyError,TypeError) as current_depth_error:
                    current_status_record['face_anchor_depth_summary']={'status':'invalid','message':'깊이 기록을 확인할 수 없습니다: '+str(current_depth_error)}
            current_status_record['remove_horizontal_motion'] = current_result_record.get('remove_horizontal_motion',False)
            current_comparison_path = current_job_root/KIMODO_ATTEMPT_DIRECTORY/current_result_record['attempt']/'comparison.mp4'
            if current_comparison_path.is_file() and current_comparison_path.resolve().is_relative_to(current_job_root.resolve()):
                current_pose_record_path = current_comparison_path.parent/'soma-pose.json'
                if current_pose_record_path.is_file():
                    current_status_record['pose_schema'] = json.loads(current_pose_record_path.read_text())['schema_version']
                current_status_record['pose_source'] = 'soma' if (current_comparison_path.parent/'soma-pose.json').is_file() else 'anny'
                current_status_record['comparison_video'] = current_status_record['video'].removesuffix('preview.mp4')+'comparison.mp4'
        return current_status_record
