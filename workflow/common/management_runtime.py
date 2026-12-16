"""게이트웨이의 서비스 조립과 수명 관리. 명령 등록부는 공용 게이트웨이를 따른다."""
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import threading
from typing import Callable
from urllib.parse import urlsplit

from workflow.common.management_gateway import LICENSE_ONLY_SERVICES, MANAGEMENT_SERVICE_ROUTES, ManagementCommandGateway
from workflow.common.record_folders import handle_record_folder_request
from workflow.common.history_summaries import handle_history_summaries_request, handle_history_tag_request


@dataclass(frozen=True)
class ManagementServiceBinding:
    """한 서비스의 HTTP 처리와 기존 기록 저장소를 함께 연결한다."""

    request_handler_callback: Callable
    record_storage_root: Path
    record_path_resolver: Callable


class ManagementServiceRuntime:
    def __init__(self, service_binding_records, legacy_request_handler, runtime_cleanup_callback):
        expected_service_names = set(MANAGEMENT_SERVICE_ROUTES)
        actual_service_names = set(service_binding_records)
        if actual_service_names != expected_service_names:
            raise ValueError(f'관리 서비스 연결 불일치: missing={sorted(expected_service_names - actual_service_names)}, unknown={sorted(actual_service_names - expected_service_names)}')
        self.service_binding_records = dict(service_binding_records)
        self.legacy_request_handler = legacy_request_handler
        self.runtime_cleanup_callback = runtime_cleanup_callback
        self.runtime_closed_flag = False
        self._independent_bridge_lock = threading.Lock()
        self._independent_bridge = None
        self._independent_bridge_pending = None
        self._independent_bridge_failed = False
        self._independent_bridge_last_closed = None
        self._independent_supervisor = None
        self.management_command_gateway = ManagementCommandGateway({
            service_command_name: service_binding_record.request_handler_callback
            for service_command_name, service_binding_record in self.service_binding_records.items()
        })
        self.record_folder_routes = {
            MANAGEMENT_SERVICE_ROUTES[service_command_name]: (service_binding_record.record_storage_root, service_binding_record.record_path_resolver)
            for service_command_name, service_binding_record in self.service_binding_records.items()
        }

    def dispatch_runtime_request(self, current_http_handler):
        if self.runtime_closed_flag:
            raise RuntimeError('종료된 관리 서비스에는 요청할 수 없습니다.')
        if current_http_handler.command == 'POST' and handle_record_folder_request(current_http_handler, self.record_folder_routes):
            return True
        if current_http_handler.command == 'POST' and handle_history_summaries_request(current_http_handler, self.record_folder_routes):
            return True
        if current_http_handler.command == 'POST' and handle_history_tag_request(current_http_handler, self.record_folder_routes):
            return True
        if self.management_command_gateway.handle(current_http_handler):
            return True
        request_route_path = urlsplit(current_http_handler.path).path
        for service_command_name, service_route_prefix in MANAGEMENT_SERVICE_ROUTES.items():
            if request_route_path == service_route_prefix or request_route_path.startswith(service_route_prefix + '/'):
                return self.service_binding_records[service_command_name].request_handler_callback(current_http_handler)
        # 작가 에이전트는 기존 별도 HTTP 계약을 보존한다.
        return self.legacy_request_handler(current_http_handler)

    def start_independent_readonly_bridge(self, directory, gateway_port, *, stale_expected=None):
        """명시적 요청 시 게이트웨이 소유의 읽기 전용 브리지를 연다.

        디렉터리 상위 경로와 실제 게이트웨이 포트는 호출자가 검증한다.
        서버 기동, 설정 활성화 및 사용자 작업 접수는 이 메서드가 수행하지 않는다.
        """
        from workflow.domains.hermes_agent.readonly_mcp_bridge import gateway_inprocess_readonly_dispatch, open_managed_readonly_bridge
        directory = Path(directory)
        if not directory.is_absolute() or type(gateway_port) is not int or not 1 <= gateway_port <= 65535:
            raise ValueError('조회 브리지 경로 또는 포트 오류')
        with self._independent_bridge_lock:
            if self.runtime_closed_flag:
                raise RuntimeError('종료된 게이트웨이는 조회 브리지를 시작할 수 없습니다.')
            if self._independent_bridge_failed:
                raise RuntimeError('이전 조회 브리지의 정리 상태가 확인되지 않았습니다.')
            if self._independent_bridge_pending is not None:
                raise RuntimeError('이전 조회 브리지 요청이 아직 종료되지 않았습니다.')
            if self._independent_bridge_last_closed is not None:
                raise RuntimeError('종료한 조회 브리지의 다음 기동은 아직 허용되지 않았습니다.')
            if self._independent_bridge is not None:
                current_directory, current_port, path, _context = self._independent_bridge
                if (current_directory, current_port) != (directory, gateway_port):
                    raise ValueError('이미 다른 조회 브리지가 실행 중입니다.')
                return path
            dispatch = gateway_inprocess_readonly_dispatch(self.management_command_gateway.service_handler_values, gateway_port)
            context = open_managed_readonly_bridge(directory, dispatch, stale_expected=stale_expected)
            path = context.__enter__()
            self._independent_bridge = (directory, gateway_port, path, context)
            self._independent_bridge_last_closed = None
            return path

    def stop_independent_readonly_bridge(self, directory, gateway_port, expected):
        """같은 런타임 소유의 브리지만 닫고 진행 중 요청은 기다린다."""
        from workflow.domains.hermes_agent.readonly_mcp_bridge import ManagedBridgePending
        directory = Path(directory)
        if (not directory.is_absolute() or type(gateway_port) is not int or not 1 <= gateway_port <= 65535
                or not isinstance(expected, dict) or set(expected) != {'device', 'inode', 'socket_device', 'socket_inode'}
                or any(type(value) is not int or value < 0 for value in expected.values())):
            raise ValueError('조회 브리지 종료 신원 형식 오류')
        identity = (directory, gateway_port, tuple(expected[key] for key in ('device', 'inode', 'socket_device', 'socket_inode')))
        with self._independent_bridge_lock:
            if self.runtime_closed_flag or self._independent_bridge_failed:
                raise RuntimeError('조회 브리지 종료 상태를 확인할 수 없습니다.')
            info = directory.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) & 0o077
                    or (info.st_dev, info.st_ino) != identity[2][:2]):
                raise ValueError('조회 브리지 디렉터리 신원이 다릅니다.')
            path = directory / 'slime-readonly.sock'
            if self._independent_bridge_pending is not None:
                pending_identity, cleanup = self._independent_bridge_pending
                if pending_identity != identity:
                    raise ValueError('조회 브리지 종료 대상이 다릅니다.')
                if not cleanup.finish():
                    return {'state': 'waiting'}
                self._independent_bridge_pending = None
                self._independent_bridge_last_closed = identity
                return {'state': 'closed', 'duplicate': False}
            if self._independent_bridge is None:
                if self._independent_bridge_last_closed != identity or path.exists() or path.is_symlink():
                    raise ValueError('종료한 조회 브리지 신원을 확인할 수 없습니다.')
                return {'state': 'closed', 'duplicate': True}
            current_directory, current_port, current_path, context = self._independent_bridge
            if (current_directory, current_port, current_path) != (directory, gateway_port, path):
                raise ValueError('게이트웨이가 소유한 조회 브리지가 다릅니다.')
            sock = path.lstat()
            if (not stat.S_ISSOCK(sock.st_mode) or sock.st_uid != os.geteuid()
                    or stat.S_IMODE(sock.st_mode) & 0o077
                    or (sock.st_dev, sock.st_ino) != identity[2][2:]):
                raise ValueError('조회 브리지 소켓 신원이 다릅니다.')
            try:
                context.__exit__(None, None, None)
                self._independent_bridge = None
                if path.exists() or path.is_symlink():
                    raise ValueError('조회 브리지 소켓 정리를 확인할 수 없습니다.')
            except ManagedBridgePending as pending:
                self._independent_bridge = None
                self._independent_bridge_pending = (identity, pending.cleanup)
                return {'state': 'waiting'}
            except BaseException:
                self._independent_bridge = None
                self._independent_bridge_failed = True
                raise
            self._independent_bridge_last_closed = identity
            return {'state': 'closed', 'duplicate': False}

    def independent_supervisor(self, gateway_port):
        """고정 작업공간의 감독기를 제공한다. 호출만으로 서버를 시작하지 않는다."""
        from workflow.common.management_environment import WORKFLOW_ROOT_DIRECTORY
        from workflow.domains.hermes_agent.independent_supervisor import IndependentRuntimeSupervisor
        if type(gateway_port) is not int or not 1 <= gateway_port <= 65535:
            raise ValueError('관리 게이트웨이 포트 오류')
        with self._independent_bridge_lock:
            if self.runtime_closed_flag:
                raise RuntimeError('종료된 게이트웨이는 Hermes를 감독할 수 없습니다.')
            if self._independent_supervisor is not None:
                if self._independent_supervisor.gateway_port != gateway_port:
                    raise ValueError('이미 다른 포트의 Hermes 감독기가 있습니다.')
                return self._independent_supervisor
            root = WORKFLOW_ROOT_DIRECTORY / '.local/hermes-independent'
            runtime = WORKFLOW_ROOT_DIRECTORY / '.local/hermes-agent-runtime'
            self._independent_supervisor = IndependentRuntimeSupervisor(runtime, root, self, gateway_port)
            return self._independent_supervisor

    def close_runtime_services(self):
        with self._independent_bridge_lock:
            if self.runtime_closed_flag:
                return
            self.runtime_closed_flag = True
            bridge, self._independent_bridge = self._independent_bridge, None
            supervisor, self._independent_supervisor = self._independent_supervisor, None
        try:
            try:
                if supervisor is not None:
                    supervisor.close_observation()
            finally:
                if bridge is not None:
                    bridge[3].__exit__(None, None, None)
        finally:
            self.runtime_cleanup_callback()


def bind_stored_management_service(request_handler_callback, record_storage_root):
    """저장 루트 바로 아래에 생성 ID를 두는 서비스의 경로 계약."""
    def resolve_stored_record(record_identifier_value):
        return record_storage_root / record_identifier_value
    return ManagementServiceBinding(request_handler_callback, record_storage_root, resolve_stored_record)


def build_building_compatibility_handler(billboard_generation_service):
    """기존 건물 URL을 동일한 빌보드 작업 서비스로 연결한다."""
    def handle_building_compatibility_request(current_http_handler):
        original_request_path = current_http_handler.path
        current_http_handler.path = '/billboard-generator' + original_request_path[len('/building-generator'):]
        try:
            return billboard_generation_service.handle_image_request(current_http_handler)
        finally:
            current_http_handler.path = original_request_path
    return handle_building_compatibility_request


def create_management_runtime(writer_workspace_config=None):
    from workflow.domains.minimax_h3_image.generation import MiniMaxH3ImageManager
    from workflow.domains.image.image_generation import ImageGenerationManager
    from workflow.domains.image.seamless_generation import SeamlessGenerationManager
    from workflow.domains.image.qwen_circular_generation import QwenCircularGenerationManager
    from workflow.domains.image.qwen_21_generation import QwenPlainGenerationManager
    from workflow.domains.image.billboard_generation import BillboardGuideGenerationManager
    from workflow.domains.image.prop_generation import PropGenerationManager
    from workflow.domains.image.vegetation_generation import VegetationGenerationManager
    from workflow.domains.image.mannequin_generation import MannequinGenerationManager
    from workflow.domains.image.expression_generation import ExpressionGenerationManager
    from workflow.domains.image.flux_expression_generation import FluxExpressionGenerationManager
    from workflow.domains.image.flux_image_generation import FluxImageGenerationManager, FLUX_IMAGE_PROFILE_RECORDS
    from workflow.domains.hermes_agent.documents.management import HermesDocumentManager
    from workflow.domains.hermes_agent.documents.documents import DEFAULT_WORKSPACE_CONFIG
    from workflow.domains.tile.floor_generation import FloorGenerationManager
    from workflow.common.retired_momask import RetiredMoMaskHandler, reject_retired_record_access
    from workflow.domains.character_animation.character_animation import CharacterAnimationManager
    from workflow.domains.character_animation.character_animation_jobs import GENERATION_ROOT_DIRECTORY, resolve_generation_directory

    from workflow.domains.map_assets.resize import handle_map_resize_request, RESIZE_STORAGE_DIRECTORY
    from workflow.domains.map_review.capture import handle_map_capture_request
    from workflow.domains.character_review.capture import handle_character_capture_request, CAPTURE_STORAGE_DIRECTORY

    from workflow.domains.wan_animate2.generation import AnimateTwoGenerationManager
    from workflow.generators.qwen_image_layered.service import LayeredManager
    from workflow.domains.dwpose.generation import DwposeGenerationManager
    from workflow.domains.wan_fun.generation import FunControlGenerationManager
    from workflow.domains.kimodo.generation import KimodoGenerationManager
    from workflow.domains.wan_vace.generation import VaceVideoGenerationManager
    from workflow.domains.minimax_h3.generation import MiniMaxH3GenerationManager
    from workflow.domains.minimax_h3_ref2va.generation import MiniMaxH3Ref2VAManager
    from workflow.domains.wan_i2v.generation import I2VGenerationManager
    from workflow.domains.wan21_t2v.generation import Wan21T2VGenerationManager
    from workflow.domains.wan21_i2v.generation import Wan21I2VGenerationManager
    from generators.music.contracts import AUDIO_SERVICE_NAMES
    from workflow.domains.music.generation import MusicGenerationManager
    from workflow.domains.translation.service import TranslationServiceManager
    from workflow.domains.hermes_agent.service import HermesServiceManager
    from workflow.common.model_download_records import MODEL_DOWNLOAD_RECORD_ROOT
    hermes_document_service = HermesDocumentManager(writer_workspace_config or DEFAULT_WORKSPACE_CONFIG)
    current_chat_dispatcher_stop = None
    current_handoff_scheduler_stop = None
    try:
        animate_two_service = AnimateTwoGenerationManager()
        layered_service = LayeredManager()
        dwpose_generation_service = DwposeGenerationManager()
        fun_generation_service = FunControlGenerationManager()
        kimodo_generation_service = KimodoGenerationManager()
        vace_generation_service = VaceVideoGenerationManager()
        minimax_h3_generation_service = MiniMaxH3GenerationManager()
        minimax_h3_ref2va_service = MiniMaxH3Ref2VAManager()
        minimax_h3_image_service = MiniMaxH3ImageManager()
        i2v_generation_service = I2VGenerationManager()
        wan21_t2v_generation_service = Wan21T2VGenerationManager()
        wan21_i2v_generation_service = Wan21I2VGenerationManager()
        seamless_generation_service = SeamlessGenerationManager()
        qwen_circular_service = QwenCircularGenerationManager()
        qwen_plain_service = QwenPlainGenerationManager()
        billboard_generation_service = BillboardGuideGenerationManager()
        prop_generation_service = PropGenerationManager()
        vegetation_generation_service = VegetationGenerationManager()
        mannequin_generation_service = MannequinGenerationManager()
        expression_generation_service = ExpressionGenerationManager()
        flux_expression_service = FluxExpressionGenerationManager()
        three_reference_service = ImageGenerationManager(three_reference_mode=True)
        floor_generation_service = FloorGenerationManager()
        momask_generation_service = RetiredMoMaskHandler()
        character_animation_service = CharacterAnimationManager()
        handle_building_compatibility_request = build_building_compatibility_handler(billboard_generation_service)
        def reject_writer_folder_access(current_record_identifier):
            raise ValueError('작가 기록은 writer-detail 명령으로 조회하세요.')
        def reject_model_download_folder(current_record_identifier):
            raise ValueError('모델 다운로드 기록은 상태 명령으로 조회하세요.')
        def handle_model_download_request(current_http_handler):
            return False
        service_binding_records = {
            'hermes-model': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'animationgpt': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'model-downloads': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'minimax-h3-int8-encoder': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'expression-lora': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan22-vace-q8': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'lightx2v-runtime': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'lightx2v-qwen-layered': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan22-fighting-lora': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan22-vace-lightning': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan22-animate2-lightx2v': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan22-i2v-assets': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan21-t2v-assets': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan21-i2v-assets': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'wan21-i2v-attack-lora': ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder),
            'writer-agent': ManagementServiceBinding(hermes_document_service.handle_writer_request,hermes_document_service.workspace_config_path.parent,reject_writer_folder_access),
            'wan22-animate2': bind_stored_management_service(animate_two_service.handle_image_request,animate_two_service.job_storage_root),
            'qwen-image-layered': bind_stored_management_service(layered_service.handle_image_request, layered_service.job_storage_root),
            'dwpose': bind_stored_management_service(dwpose_generation_service.handle_image_request,dwpose_generation_service.job_storage_root),
            'wan22-fun-control': bind_stored_management_service(fun_generation_service.handle_image_request,fun_generation_service.job_storage_root),
            'kimodo': bind_stored_management_service(kimodo_generation_service.handle_image_request,kimodo_generation_service.job_storage_root),
            'wan22-vace': bind_stored_management_service(vace_generation_service.handle_image_request,vace_generation_service.job_storage_root),
            'wan22-i2v': bind_stored_management_service(i2v_generation_service.handle_image_request,i2v_generation_service.job_storage_root),
            'minimax-h3-i2v': bind_stored_management_service(minimax_h3_generation_service.handle_image_request,minimax_h3_generation_service.job_storage_root),
            'minimax-h3-ref2va': bind_stored_management_service(minimax_h3_ref2va_service.handle_image_request,minimax_h3_ref2va_service.job_storage_root),
            'minimax-h3-image': bind_stored_management_service(minimax_h3_image_service.handle_image_request,minimax_h3_image_service.job_storage_root),
            'wan21-t2v': bind_stored_management_service(wan21_t2v_generation_service.handle_image_request,wan21_t2v_generation_service.job_storage_root),
            'wan21-i2v': bind_stored_management_service(wan21_i2v_generation_service.handle_image_request,wan21_i2v_generation_service.job_storage_root),
            'map-assets': bind_stored_management_service(handle_map_resize_request,RESIZE_STORAGE_DIRECTORY),
            'map-review': bind_stored_management_service(handle_map_capture_request,CAPTURE_STORAGE_DIRECTORY),
            'character-review': bind_stored_management_service(handle_character_capture_request,CAPTURE_STORAGE_DIRECTORY),
            'qwen-21-circular': bind_stored_management_service(qwen_circular_service.handle_image_request, qwen_circular_service.job_storage_root),
            'billboard-generator': bind_stored_management_service(billboard_generation_service.handle_image_request, billboard_generation_service.job_storage_root),
            'prop-generator': bind_stored_management_service(prop_generation_service.handle_image_request, prop_generation_service.job_storage_root),
            'mannequin-generator': bind_stored_management_service(mannequin_generation_service.handle_image_request, mannequin_generation_service.job_storage_root),
            'vegetation-generator': bind_stored_management_service(vegetation_generation_service.handle_image_request, vegetation_generation_service.job_storage_root),
            'building-generator': bind_stored_management_service(handle_building_compatibility_request, billboard_generation_service.job_storage_root),
            'qwen-21': bind_stored_management_service(qwen_plain_service.handle_image_request, qwen_plain_service.job_storage_root),
            'seamless-tile': bind_stored_management_service(seamless_generation_service.handle_image_request, seamless_generation_service.job_storage_root),
            'expression': bind_stored_management_service(expression_generation_service.handle_image_request, expression_generation_service.job_storage_root),
            'flux-expression': bind_stored_management_service(flux_expression_service.handle_image_request, flux_expression_service.job_storage_root),
            'floor-tile': bind_stored_management_service(floor_generation_service.handle_image_request, floor_generation_service.job_storage_root),
            'qwen-2511': bind_stored_management_service(three_reference_service.handle_image_request, three_reference_service.job_storage_root),
            'momask': ManagementServiceBinding(momask_generation_service.handle, Path(__file__).resolve().parents[2]/'.tmp/momask-generator/jobs', reject_retired_record_access),
            'character-animation': ManagementServiceBinding(character_animation_service.handle, GENERATION_ROOT_DIRECTORY, resolve_generation_directory),
        }
        for service_name in LICENSE_ONLY_SERVICES:
            if service_name in MANAGEMENT_SERVICE_ROUTES:
                service_binding_records[service_name] = ManagementServiceBinding(handle_model_download_request, MODEL_DOWNLOAD_RECORD_ROOT, reject_model_download_folder)
        current_translation_service = TranslationServiceManager()
        service_binding_records['prompt-translation'] = bind_stored_management_service(current_translation_service.handle_translation_request, current_translation_service.job_storage_root)
        current_hermes_service = HermesServiceManager(document_service=hermes_document_service)
        current_chat_dispatcher_stop = current_hermes_service.start_chat_queue_dispatcher()
        service_binding_records['hermes-agent'] = bind_stored_management_service(current_hermes_service.handle_hermes_request, current_hermes_service.hermes_storage_root)
        service_binding_records['agent-hub'] = ManagementServiceBinding(handle_model_download_request, Path(__file__).resolve().parents[2] / '.local/hermes-workflows', reject_model_download_folder)
        for current_flux_profile in FLUX_IMAGE_PROFILE_RECORDS:
            current_flux_manager = FluxImageGenerationManager(current_flux_profile)
            service_binding_records[current_flux_profile] = bind_stored_management_service(current_flux_manager.handle_image_request, current_flux_manager.job_storage_root)
        for current_service_name in AUDIO_SERVICE_NAMES:
            current_music_manager = MusicGenerationManager(current_service_name)
            service_binding_records[current_service_name] = bind_stored_management_service(current_music_manager.handle_music_request,current_music_manager.job_storage_root)
        def close_services():
            current_chat_dispatcher_stop.set()
            current_hermes_service.chat_queue_wakeup.set()
            if current_handoff_scheduler_stop is not None:
                current_handoff_scheduler_stop.set()
            hermes_document_service.close_writer_worker()
        current_runtime = ManagementServiceRuntime(service_binding_records, hermes_document_service.handle_writer_request, close_services)
        from workflow.domains.hermes_agent.gpu_handoff_scheduler import start_gpu_handoff_scheduler
        current_handoff_scheduler_stop = start_gpu_handoff_scheduler(current_hermes_service)
        return current_runtime
    except BaseException:
        if current_chat_dispatcher_stop is not None:
            current_chat_dispatcher_stop.set()
            current_hermes_service.chat_queue_wakeup.set()
        if current_handoff_scheduler_stop is not None:
            current_handoff_scheduler_stop.set()
        hermes_document_service.close_writer_worker()
        raise
