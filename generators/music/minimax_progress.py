"""현재 MiniMax 시도에서만 프레임과 노이즈 제거 스텝을 관측한다."""
from contextlib import contextmanager
from datetime import datetime
import re

from workflow.common.generation_telemetry import GenerationTelemetryRecorder
from workflow.common.gpu_job_contract import WORKER_RUNNING_STATE

DENOISE = 'denoise'
DECODING = 'decoding'
SEMANTIC = 'music_frames'
SECTION = re.compile(r'\[([^\]\n]+)\]')
PROGRESS_METHOD = 'progress_bar'


def arrangement_key(lyrics: str):
    """가사의 단어가 달라도 구간 순서와 가사 입력 여부가 같으면 비교한다."""
    return tuple(SECTION.findall(lyrics)), bool(SECTION.sub('', lyrics).strip())


class MiniMaxTelemetryRecorder(GenerationTelemetryRecorder):
    estimate_basis = '같은 모델·GPU·길이 설정·구간 구성·가사 유무·MR 설정의 성공 실행 시간'
    estimate_scope = 'GPU 대기 제외 · 모델 준비부터 저장 및 요청한 MR 분리까지'
    trace = None
    bar = None

    @contextmanager
    def observe_pipeline(self, pipeline, trace):
        """재사용 모델의 진행 표시기를 시도 종료나 예외 시 원래대로 돌려놓는다."""
        try:
            block = pipeline.blocks.sub_blocks[DENOISE].sub_blocks[DENOISE]
            original = block.progress_bar
        except (AttributeError, KeyError):
            # 다른 버전의 파이프라인에서 진행 표시기를 찾지 못해도 생성은 계속한다.
            yield
            return
        overridden = PROGRESS_METHOD in vars(block)

        def observe_bar(*args, **kwargs):
            bar = original(*args, **kwargs)
            with self.current_state_lock:
                self.bar = bar
                self.current_run_state['stage'] = DENOISE
                self.save_generation_metrics()
            return bar

        block.progress_bar = observe_bar
        try:
            with self.current_state_lock:
                self.trace = trace
                self.save_generation_metrics()
            yield
        finally:
            if overridden:
                block.progress_bar = original
            else:
                del block.progress_bar
            with self.current_state_lock:
                self.trace = self.bar = None

    def save_generation_metrics(self):
        with self.current_state_lock:
            state = self.current_run_state
            self.current_step_total = 1
            state.update(step=0, step_total=1)
            state.pop('worker_progress', None)
            state.pop('generated_audio_seconds', None)
            if state['status'] == WORKER_RUNNING_STATE:
                if self.bar is not None:
                    done, total = self.bar.n, self.bar.total
                    if done < total:
                        self.current_step_total = total
                        state.update(step=done, step_total=total)
                        state['worker_progress'] = dict(
                            stage=DENOISE, step=done, total=total,
                            updated_at=datetime.now().astimezone().isoformat(),
                            scope='노이즈 제거 단계만 · 디코딩·저장·MR 분리 제외',
                        )
                    else:
                        state['stage'] = DECODING
                elif self.trace is not None:
                    state['stage'] = SEMANTIC
                    # 종료 토큰이 일찍 나올 수 있어 최대 프레임을 분모로 쓰지 않는다.
                    state['generated_audio_seconds'] = round(
                        self.trace['sampled_audio_frames'] / self.trace['frame_rate'], 1
                    )
            super().save_generation_metrics()


# 구형 작업자는 노이즈 제거 중에도 추론 heartbeat와 tqdm을 같은 줄에 남긴다.
LEGACY_HEARTBEAT = re.compile(r'(\d{4}-\d\d-\d\dT[\d:.+\-]+)/generation/inference step=0/1 ')
LEGACY_STEPS = re.compile(r'\d{1,3}%\|[^\r\n|]*\|\s*(\d{1,9})/(\d{1,9}) \[')


def legacy_denoise_progress(log: str, started_at: str):
    """현재 시도의 heartbeat 사이에 완전히 기록된 마지막 단계만 반환한다."""
    try:
        start = datetime.fromisoformat(started_at)
        previous = None
        progress = None
        for event in LEGACY_HEARTBEAT.finditer(log):
            if datetime.fromisoformat(event[1]) < start:
                continue
            if previous is not None:
                steps = LEGACY_STEPS.findall(log, previous, event.start())
                if steps:
                    done, total = map(int, steps[-1])
                    progress = dict(stage=DENOISE, step=done, total=total, updated_at=event[1],
                                    scope='작업 로그 기준 · 노이즈 제거 단계만') if done < total else None
            previous = event.end()
        return progress
    except (ValueError, TypeError):
        return None
