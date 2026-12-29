"""추론 진행률과 분리한 H3 Image 작업별 준비 시간."""
import time
from enum import StrEnum


class ImagePreparationStage(StrEnum):
    INPUT = 'input'
    CHECKSUM = 'checksum'
    RUNTIME = 'runtime'
    ENCODER = 'encoder'
    TRANSFORMER = 'transformer'
    VAE = 'vae'
    PIPELINE = 'pipeline'


class ImagePreparationTimer:
    """완료한 단계만 기록한다. 실패한 단계는 마지막 시작 로그에서 확인한다."""

    def __init__(self):
        self.completed_stage_seconds = {}
        self.current_stage_name = None
        self.current_stage_start = None

    def begin_preparation_stage(self, next_stage_name):
        self.finish_preparation_stage()
        self.current_stage_name = next_stage_name
        self.current_stage_start = time.monotonic()
        print(f'H3 준비 시작 stage={next_stage_name}', flush=True)

    def finish_preparation_stage(self):
        if self.current_stage_name is None:
            return
        elapsed_stage_seconds = time.monotonic() - self.current_stage_start
        self.completed_stage_seconds[self.current_stage_name] = elapsed_stage_seconds
        print(f'H3 준비 완료 stage={self.current_stage_name} elapsed={elapsed_stage_seconds:.3f}s', flush=True)
        self.current_stage_name = None
