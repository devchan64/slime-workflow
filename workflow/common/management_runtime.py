"""게이트웨이의 서비스 조립과 수명 관리. 명령 등록부는 공용 게이트웨이를 따른다."""
from contextlib import AbstractContextManager, ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import threading
from typing import Callable
from urllib.parse import urlsplit

from workflow.common import management_gateway as management_command_registry
from workflow.common import management_environment as management_runtime_environment
from workflow.common.management_gateway import LICENSE_ONLY_SERVICES, MANAGEMENT_SERVICE_ROUTES, ManagementCommandGateway
from workflow.common.record_folders import handle_record_folder_request
from workflow.common.history_summaries import handle_history_summaries_request, handle_history_tag_request


from workflow.domains.hermes_agent.readonly_mcp_bridge import READONLY_BRIDGE_SOCKET_NAME, ManagedBridgePending

BRIDGE_IDENTITY_FIELDS = frozenset({'device', 'inode', 'socket_device', 'socket_inode'})
INDEPENDENT_HERMES_DIRECTORY = '.local/hermes-independent'
HERMES_RUNTIME_DIRECTORY = '.local/hermes-agent-runtime'
BRIDGE_WAITING_STATE = 'waiting'
BRIDGE_CLOSED_STATE = 'closed'

# 모델 상태와 준비 명령은 게이트웨이가 직접 처리하고 기록 폴더는 노출하지 않는다.
MODEL_GATEWAY_SERVICES = (
    management_command_registry.HERMES_MODEL_SERVICE,
    management_command_registry.ANIMATIONGPT_MODEL_SERVICE,
    management_command_registry.MODEL_DOWNLOAD_SERVICE,
    management_command_registry.MINIMAX_ENCODER_SERVICE,
    management_command_registry.LIGHTX_RUNTIME_SERVICE,
)
STORY_EDITOR_STORAGE = management_runtime_environment.WORKFLOW_ROOT_DIRECTORY / '.local/story-editor'
AGENT_HUB_STORAGE = management_runtime_environment.WORKFLOW_ROOT_DIRECTORY / '.local/hermes-workflows'
GAME_ADMIN_STORAGE = management_runtime_environment.WORKFLOW_ROOT_DIRECTORY / '.local/game-admin'


@dataclass(frozen=True)
class ManagementServiceBinding:
    """한 서비스의 HTTP 처리와 기존 기록 저장소를 함께 연결한다."""

    request_handler_callback: Callable
    record_storage_root: Path
    record_path_resolver: Callable


@dataclass(frozen=True)
class ActiveReadonlyBridge:
    directory: Path
    gateway_port: int
    socket_path: Path
    context: AbstractContextManager


@dataclass(frozen=True)
class BridgeStopIdentity:
    """경로가 재사용돼도 다른 디렉터리나 소켓을 이전 종료 요청과 구분한다."""

    directory: Path
    gateway_port: int
    directory_identity: tuple[int, int]
    socket_identity: tuple[int, int]


def _valid_gateway_port(gateway_port: int) -> bool:
    return type(gateway_port) is int and 1 <= gateway_port <= 65535


def _parse_bridge_stop_identity(directory, gateway_port, expected) -> BridgeStopIdentity:
    bridge_directory_path = Path(directory)
    if (
        not bridge_directory_path.is_absolute() or not _valid_gateway_port(gateway_port)
        or not isinstance(expected, dict) or set(expected) != BRIDGE_IDENTITY_FIELDS
        or any(type(identity_field_value) is not int or identity_field_value < 0 for identity_field_value in expected.values())
    ):
        raise ValueError('조회 브리지 종료 신원 형식 오류')
    return BridgeStopIdentity(
        directory=bridge_directory_path,
        gateway_port=gateway_port,
        directory_identity=(expected['device'], expected['inode']),
        socket_identity=(expected['socket_device'], expected['socket_inode']),
    )


def _matches_private_bridge_entry(entry_file_status, expected_file_identity) -> bool:
    return (
        entry_file_status.st_uid == os.geteuid()
        and (stat.S_IMODE(entry_file_status.st_mode) & 0o077) == 0
        and (entry_file_status.st_dev, entry_file_status.st_ino) == expected_file_identity
    )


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
        """기록 요청과 공용 명령이 처리하지 않은 경로만 소유 서비스에 넘긴다."""
        if self.runtime_closed_flag:
            raise RuntimeError('종료된 관리 서비스에는 요청할 수 없습니다.')
        if current_http_handler.command == 'POST':
            for record_request_handler in (
                handle_record_folder_request, handle_history_summaries_request, handle_history_tag_request,
            ):
                if record_request_handler(current_http_handler, self.record_folder_routes):
                    return True

        if self.management_command_gateway.handle(current_http_handler):
            return True

        request_route_path = urlsplit(current_http_handler.path).path
        for service_command_name, service_route_prefix in MANAGEMENT_SERVICE_ROUTES.items():
            if request_route_path == service_route_prefix or request_route_path.startswith(service_route_prefix + '/'):
                owning_service_binding = self.service_binding_records[service_command_name]
                return owning_service_binding.request_handler_callback(current_http_handler)

        # 기존 작가 API 중 등록된 서비스 경로 밖에 있는 요청도 유지한다.
        return self.legacy_request_handler(current_http_handler)

    def start_independent_readonly_bridge(self, directory, gateway_port, *, stale_expected=None):
        """명시적 요청 시 게이트웨이 소유의 읽기 전용 브리지를 연다.

        디렉터리 상위 경로와 실제 게이트웨이 포트는 호출자가 검증한다.
        서버 기동, 설정 활성화 및 사용자 작업 접수는 이 메서드가 수행하지 않는다.
        """
        from workflow.domains.hermes_agent.readonly_mcp_bridge import gateway_inprocess_readonly_dispatch, open_managed_readonly_bridge
        bridge_directory_path = Path(directory)
        if not bridge_directory_path.is_absolute() or not _valid_gateway_port(gateway_port):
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

            active_readonly_bridge = self._independent_bridge
            if active_readonly_bridge is not None:
                if active_readonly_bridge.directory != bridge_directory_path or active_readonly_bridge.gateway_port != gateway_port:
                    raise ValueError('이미 다른 조회 브리지가 실행 중입니다.')
                return active_readonly_bridge.socket_path

            readonly_request_dispatch = gateway_inprocess_readonly_dispatch(
                self.management_command_gateway.service_handler_values, gateway_port
            )
            readonly_bridge_context = open_managed_readonly_bridge(
                bridge_directory_path, readonly_request_dispatch, stale_expected=stale_expected
            )
            bridge_socket_path = readonly_bridge_context.__enter__()
            self._independent_bridge = ActiveReadonlyBridge(
                bridge_directory_path, gateway_port, bridge_socket_path, readonly_bridge_context
            )
            return bridge_socket_path

    def stop_independent_readonly_bridge(self, directory, gateway_port, expected):
        """진행 중인 요청이 있으면 waiting을 반환한다. 같은 신원으로 재호출해야 정리가 완료된다."""
        requested_bridge_identity = _parse_bridge_stop_identity(directory, gateway_port, expected)
        with self._independent_bridge_lock:
            if self.runtime_closed_flag or self._independent_bridge_failed:
                raise RuntimeError('조회 브리지 종료 상태를 확인할 수 없습니다.')

            bridge_directory_status = requested_bridge_identity.directory.lstat()
            if not stat.S_ISDIR(bridge_directory_status.st_mode) or not _matches_private_bridge_entry(
                bridge_directory_status, requested_bridge_identity.directory_identity
            ):
                raise ValueError('조회 브리지 디렉터리 신원이 다릅니다.')

            bridge_socket_path = requested_bridge_identity.directory / READONLY_BRIDGE_SOCKET_NAME
            if self._independent_bridge_pending is not None:
                pending_bridge_identity, pending_bridge_cleanup = self._independent_bridge_pending
                if pending_bridge_identity != requested_bridge_identity:
                    raise ValueError('조회 브리지 종료 대상이 다릅니다.')
                if not pending_bridge_cleanup.finish():
                    return {'state': BRIDGE_WAITING_STATE}
                self._independent_bridge_pending = None
            elif self._independent_bridge is None:
                if (
                    self._independent_bridge_last_closed != requested_bridge_identity
                    or bridge_socket_path.exists() or bridge_socket_path.is_symlink()
                ):
                    raise ValueError('종료한 조회 브리지 신원을 확인할 수 없습니다.')
                return {'state': BRIDGE_CLOSED_STATE, 'duplicate': True}
            elif not self._close_owned_bridge(requested_bridge_identity, bridge_socket_path):
                return {'state': BRIDGE_WAITING_STATE}

            self._independent_bridge_last_closed = requested_bridge_identity
            return {'state': BRIDGE_CLOSED_STATE, 'duplicate': False}

    def _close_owned_bridge(self, requested_bridge_identity: BridgeStopIdentity, bridge_socket_path: Path) -> bool:
        """잠금 안에서 호출한다. 신원 불일치 시 기존 연결을 유지하고 종료 중 예외가 나면 재기동을 막는다."""
        active_readonly_bridge = self._independent_bridge
        if (
            active_readonly_bridge.directory != requested_bridge_identity.directory
            or active_readonly_bridge.gateway_port != requested_bridge_identity.gateway_port
            or active_readonly_bridge.socket_path != bridge_socket_path
        ):
            raise ValueError('게이트웨이가 소유한 조회 브리지가 다릅니다.')
        bridge_socket_status = bridge_socket_path.lstat()
        if not stat.S_ISSOCK(bridge_socket_status.st_mode) or not _matches_private_bridge_entry(
            bridge_socket_status, requested_bridge_identity.socket_identity
        ):
            raise ValueError('조회 브리지 소켓 신원이 다릅니다.')

        try:
            active_readonly_bridge.context.__exit__(None, None, None)
            if bridge_socket_path.exists() or bridge_socket_path.is_symlink():
                raise ValueError('조회 브리지 소켓 정리를 확인할 수 없습니다.')
        except ManagedBridgePending as pending_bridge_request:
            self._independent_bridge_pending = (requested_bridge_identity, pending_bridge_request.cleanup)
            return False
        except BaseException:
            self._independent_bridge_failed = True
            raise
        finally:
            self._independent_bridge = None
        return True

    def independent_supervisor(self, gateway_port):
        """고정 작업공간의 감독기를 제공한다. 호출만으로 서버를 시작하지 않는다."""
        from workflow.domains.hermes_agent.independent_supervisor import IndependentRuntimeSupervisor
        if not _valid_gateway_port(gateway_port):
            raise ValueError('워크플로 게이트웨이 포트 오류')
        with self._independent_bridge_lock:
            if self.runtime_closed_flag:
                raise RuntimeError('종료된 게이트웨이는 Hermes를 감독할 수 없습니다.')
            if self._independent_supervisor is not None:
                if self._independent_supervisor.gateway_port != gateway_port:
                    raise ValueError('이미 다른 포트의 Hermes 감독기가 있습니다.')
                return self._independent_supervisor
            current_workspace_root = management_runtime_environment.WORKFLOW_ROOT_DIRECTORY
            self._independent_supervisor = IndependentRuntimeSupervisor(
                current_workspace_root / HERMES_RUNTIME_DIRECTORY,
                current_workspace_root / INDEPENDENT_HERMES_DIRECTORY,
                self,
                gateway_port,
            )
            return self._independent_supervisor

    def close_runtime_services(self):
        """잠금 안에서 종료 책임을 한 호출에 넘기고, 대기가 필요한 정리는 잠금 밖에서 실행한다."""
        with self._independent_bridge_lock:
            if self.runtime_closed_flag:
                return
            self.runtime_closed_flag = True
            active_readonly_bridge = self._independent_bridge
            active_runtime_supervisor = self._independent_supervisor
            self._independent_bridge = None
            self._independent_supervisor = None

        # 역순으로 실행하므로 감독기나 브리지 종료가 실패해도 서비스 정리가 이어진다.
        with ExitStack() as runtime_cleanup_stack:
            runtime_cleanup_stack.callback(self.runtime_cleanup_callback)
            if active_readonly_bridge is not None:
                runtime_cleanup_stack.callback(active_readonly_bridge.context.__exit__, None, None, None)
            if active_runtime_supervisor is not None:
                runtime_cleanup_stack.callback(active_runtime_supervisor.close_observation)


def bind_stored_management_service(request_handler_callback, record_storage_root):
    """저장 루트 바로 아래에 생성 ID를 두는 서비스의 경로 계약."""
    def resolve_stored_record(record_identifier_value):
        return record_storage_root / record_identifier_value
    return ManagementServiceBinding(request_handler_callback, record_storage_root, resolve_stored_record)


def _reject_writer_folder_access(current_record_identifier):
    raise ValueError('작가 기록은 writer-detail 명령으로 조회하세요.')


def _reject_model_download_folder(current_record_identifier):
    raise ValueError('모델 다운로드 기록은 상태 명령으로 조회하세요.')


def _decline_unregistered_route(current_http_handler):
    """게이트웨이 명령만 제공하는 서비스는 별도 HTTP 경로를 처리하지 않는다."""
    return False


def _bind_model_services():
    from workflow.common.model_download_records import MODEL_DOWNLOAD_RECORD_ROOT

    model_service_binding = ManagementServiceBinding(
        _decline_unregistered_route, MODEL_DOWNLOAD_RECORD_ROOT, _reject_model_download_folder
    )
    model_service_bindings = dict.fromkeys(MODEL_GATEWAY_SERVICES, model_service_binding)
    for license_service_name in LICENSE_ONLY_SERVICES:
        if license_service_name in MANAGEMENT_SERVICE_ROUTES:
            model_service_bindings[license_service_name] = model_service_binding
    return model_service_bindings


def _bind_generation_services(hermes_document_service):
    """등록부의 서비스 이름에 요청 처리기와 해당 서비스의 실제 기록 경로를 연결한다."""
    from workflow.common.generation_storage import resolve_generation_paths
    from workflow.generators.sam2 import contract as sam2_service_contract
    from workflow.domains.minimax_h3_image.generation import MiniMaxH3ImageManager
    from workflow.domains.character_animation.character_animation import CharacterAnimationManager
    from workflow.domains.character_animation.anchor_history import ANCHOR_HISTORY_ROOT, resolve_anchor_history_directory
    from workflow.domains.map_assets.resize import handle_map_resize_request, RESIZE_STORAGE_DIRECTORY
    from workflow.domains.map_review.capture import handle_map_capture_request
    from workflow.domains.map_review.renderer import CAPTURE_STORAGE_DIRECTORY
    from workflow.domains.dwpose.generation import DwposeGenerationManager
    from workflow.domains.kimodo.generation import KimodoGenerationManager
    from workflow.domains.minimax_h3.generation import MiniMaxH3GenerationManager
    from workflow.domains.minimax_h3_ref2va.generation import MiniMaxH3Ref2VAManager
    from workflow.domains.translation.service import TranslationServiceManager

    image_generation_services = {
        'dwpose': DwposeGenerationManager(),
        'kimodo': KimodoGenerationManager(),
        'minimax-h3-i2v': MiniMaxH3GenerationManager(),
        'minimax-h3-ref2va': MiniMaxH3Ref2VAManager(),
        management_command_registry.MINIMAX_IMAGE_SERVICE: MiniMaxH3ImageManager(),
    }
    character_animation_service = CharacterAnimationManager()
    service_binding_records = _bind_model_services()
    # SAM 2 명령은 공용 게이트웨이가 직접 처리하고, 기록 조회는 생성기와 같은 경로를 사용한다.
    sam2_job_directory, _ = resolve_generation_paths(sam2_service_contract.ROOT, sam2_service_contract.SERVICE)
    service_binding_records[sam2_service_contract.SERVICE] = bind_stored_management_service(
        _decline_unregistered_route, sam2_job_directory
    )
    from workflow.domains.modeling_studio import contract as modeling_studio_contract
    service_binding_records[modeling_studio_contract.STUDIO_SERVICE_NAME] = ManagementServiceBinding(
        _decline_unregistered_route, modeling_studio_contract.STUDIO_PROJECT_ROOT, _reject_model_download_folder
    )
    motion_service = management_command_registry.ANIMATIONGPT_MODEL_SERVICE
    motion_jobs, _ = resolve_generation_paths(management_runtime_environment.WORKFLOW_ROOT_DIRECTORY, motion_service)
    service_binding_records[motion_service] = bind_stored_management_service(_decline_unregistered_route, motion_jobs)
    service_binding_records[management_command_registry.WRITER_AGENT_SERVICE] = ManagementServiceBinding(
        hermes_document_service.handle_writer_request,
        hermes_document_service.workspace_config_path.parent,
        _reject_writer_folder_access,
    )
    for generation_service_name, image_generation_service in image_generation_services.items():
        service_binding_records[generation_service_name] = bind_stored_management_service(
            image_generation_service.handle_image_request, image_generation_service.job_storage_root
        )
    service_binding_records[management_command_registry.MAP_ASSET_SERVICE] = bind_stored_management_service(
        handle_map_resize_request, RESIZE_STORAGE_DIRECTORY
    )
    service_binding_records['map-review'] = bind_stored_management_service(
        handle_map_capture_request, CAPTURE_STORAGE_DIRECTORY
    )
    service_binding_records[management_command_registry.CHARACTER_ANIMATION_SERVICE] = ManagementServiceBinding(
        character_animation_service.handle, ANCHOR_HISTORY_ROOT, resolve_anchor_history_directory
    )
    current_translation_service = TranslationServiceManager()
    service_binding_records[management_command_registry.PROMPT_TRANSLATION_SERVICE] = bind_stored_management_service(
        current_translation_service.handle_translation_request, current_translation_service.job_storage_root
    )
    return service_binding_records


def _bind_runtime_services(service_binding_records, current_hermes_service):
    from workflow.common.story_preview import handle_dialogue_workspace, reject_dialogue_folder
    from workflow.domains.game_admin.service import handle_request as handle_game_admin
    from generators.music.contracts import AUDIO_SERVICE_NAMES
    from workflow.domains.music.generation import MusicGenerationManager

    service_binding_records['hermes-agent'] = bind_stored_management_service(
        current_hermes_service.handle_hermes_request, current_hermes_service.hermes_storage_root
    )
    service_binding_records['story-editor'] = ManagementServiceBinding(
        handle_dialogue_workspace, STORY_EDITOR_STORAGE, reject_dialogue_folder
    )
    service_binding_records[management_command_registry.AGENT_HUB_SERVICE] = ManagementServiceBinding(
        _decline_unregistered_route, AGENT_HUB_STORAGE, _reject_model_download_folder
    )
    service_binding_records[management_command_registry.GAME_ADMIN_SERVICE] = ManagementServiceBinding(
        handle_game_admin, GAME_ADMIN_STORAGE, _reject_model_download_folder
    )
    for current_service_name in AUDIO_SERVICE_NAMES:
        current_music_manager = MusicGenerationManager(current_service_name)
        service_binding_records[current_service_name] = bind_stored_management_service(
            current_music_manager.handle_music_request, current_music_manager.job_storage_root
        )


def create_management_runtime(writer_workspace_config=None):
    """모든 서비스 연결을 확인한 뒤 GPU 인계 스케줄러를 시작한다. 실패하면 시작한 자원만 정리한다."""
    from workflow.domains.hermes_agent.documents.management import HermesDocumentManager
    from workflow.domains.hermes_agent.documents.documents import DEFAULT_WORKSPACE_CONFIG
    from workflow.domains.hermes_agent.service import HermesServiceManager
    from workflow.domains.hermes_agent.gpu_handoff_scheduler import start_gpu_handoff_scheduler

    hermes_document_service = HermesDocumentManager(writer_workspace_config or DEFAULT_WORKSPACE_CONFIG)
    current_chat_dispatcher_stop = None
    current_handoff_scheduler_stop = None

    def close_runtime_workers():
        # 대기 중인 디스패처가 종료 신호를 즉시 읽도록 깨운다.
        with ExitStack() as worker_cleanup_stack:
            worker_cleanup_stack.callback(hermes_document_service.close_writer_worker)
            if current_handoff_scheduler_stop is not None:
                worker_cleanup_stack.callback(current_handoff_scheduler_stop.set)
            if current_chat_dispatcher_stop is not None:
                worker_cleanup_stack.callback(current_hermes_service.chat_queue_wakeup.set)
                worker_cleanup_stack.callback(current_chat_dispatcher_stop.set)

    try:
        service_binding_records = _bind_generation_services(hermes_document_service)
        current_hermes_service = HermesServiceManager(document_service=hermes_document_service)
        current_chat_dispatcher_stop = current_hermes_service.start_chat_queue_dispatcher()
        _bind_runtime_services(service_binding_records, current_hermes_service)
        current_runtime_manager = ManagementServiceRuntime(
            service_binding_records, hermes_document_service.handle_writer_request, close_runtime_workers
        )
        current_handoff_scheduler_stop = start_gpu_handoff_scheduler(current_hermes_service)
        return current_runtime_manager
    except BaseException:
        close_runtime_workers()
        raise
