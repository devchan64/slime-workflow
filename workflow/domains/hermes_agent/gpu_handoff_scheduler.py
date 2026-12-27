"""승인된 GPU 양도를 서비스 재시작 뒤에도 단계별로 이어간다."""
from workflow.common.gpu_job_contract import (
    KIMODO_GENERATOR_SERVICE,
    MINIMAX_IMAGE_SERVICE,
    TRELLIS_EXPERIMENT_SERVICE,
    WRITER_AGENT_SERVICE,
)
import logging
import subprocess
from threading import Event, Thread

from workflow.domains.hermes_agent.gpu_handoff_controller import advance_gpu_handoff
from workflow.domains.hermes_agent.gpu_handoff_kimodo import KimodoHandoffAdapter
from workflow.domains.hermes_agent.gpu_handoff_video import VideoHandoffAdapter
from workflow.domains.hermes_agent.gpu_handoff_audio import AudioHandoffAdapter
from workflow.domains.hermes_agent.gpu_handoff_writer import WriterHandoffAdapter
from workflow.domains.hermes_agent.gpu_handoff_store import GpuHandoffStore
from workflow.domains.hermes_agent.gpu_handoff_trellis2 import Trellis2HandoffAdapter


class HandoffServiceAdapter:
    """저장된 서비스에 맞는 기존 생성기 어댑터만 선택한다."""
    def __init__(self):
        self.kimodo = KimodoHandoffAdapter()
        from .gpu_handoff_minimax_image import MiniMaxImageHandoff
        self.minimax_image = MiniMaxImageHandoff()
        self.video = VideoHandoffAdapter()
        self.audio = AudioHandoffAdapter()
        self.writer = WriterHandoffAdapter()
        self.trellis2 = Trellis2HandoffAdapter()

    def __getattr__(self, name):
        if name not in ('ensure_release_requested','inspect_release','submit_target','lookup_target','seal_unsubmitted_target','inspect_target','submit_reload','inspect_reload','inspect_failed_reload_cleanup','cancel_target'):
            raise AttributeError(name)
        def dispatch(record):
            if record['service'] == TRELLIS_EXPERIMENT_SERVICE:
                adapter = self.trellis2
            elif record['service'] == MINIMAX_IMAGE_SERVICE:
                adapter = self.minimax_image
            elif record['service'] == KIMODO_GENERATOR_SERVICE:
                adapter = self.kimodo
            elif record['service'] == WRITER_AGENT_SERVICE:
                adapter = self.writer
            else:
                from workflow.domains.hermes_agent.video_operations import HERMES_VIDEO_SERVICES
                from workflow.domains.hermes_agent.audio_operations import HERMES_AUDIO_SERVICES
                if record['service'] in HERMES_VIDEO_SERVICES:
                    adapter = self.video
                elif record['service'] in HERMES_AUDIO_SERVICES:
                    adapter = self.audio
                else:
                    raise ValueError('지원하지 않는 GPU 양도 서비스입니다.')
            return getattr(adapter, name)(record)
        return dispatch


def run_gpu_handoff_scheduler(store, adapter, stop_event, interval_seconds=5, hermes_service_manager=None):
    if interval_seconds <= 0:
        raise ValueError('GPU 양도 조회 간격은 양수여야 합니다.')
    logger = logging.getLogger(__name__)
    while not stop_event.is_set():
        try:
            identifiers = store.list_active_ids()
        except (OSError, ValueError) as error:
            logger.warning('GPU 양도 기록 조회 실패: %s', type(error).__name__)
            stop_event.wait(interval_seconds)
            continue
        for request_id in identifiers:
            if stop_event.is_set():
                return
            try:
                advance_gpu_handoff(store, request_id, adapter)
            except (OSError, ValueError, RuntimeError) as error:
                logger.warning('GPU 양도 진행 확인 필요 (%s, %s)', request_id, type(error).__name__)
        if not identifiers and hermes_service_manager is not None:
            try:
                from workflow.domains.hermes_agent.resident_auto_release import release_resident_with_chat_guard
                release_resident_with_chat_guard(hermes_service_manager)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
                logger.warning('상주 모델 자동 반환 확인 필요: %s', type(error).__name__)
        stop_event.wait(interval_seconds)


def start_gpu_handoff_scheduler(hermes_service_manager=None):
    stop_event = Event()
    thread = Thread(target=run_gpu_handoff_scheduler, name='hermes-gpu-handoff-scheduler',
                    args=(GpuHandoffStore(), HandoffServiceAdapter(), stop_event),
                    kwargs={'hermes_service_manager':hermes_service_manager}, daemon=True)
    thread.start()
    return stop_event
