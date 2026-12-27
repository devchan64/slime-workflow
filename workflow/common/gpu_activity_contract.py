"""GPU 관측 결과와 프로세스 목록의 일관성 검사."""

GPU_STATUS_IDLE = 'idle'
GPU_STATUS_BUSY = 'busy'
GPU_STATUS_UNAVAILABLE = 'unavailable'

GPU_ACTIVITY_STATES = (GPU_STATUS_IDLE, GPU_STATUS_BUSY)
GPU_OBSERVATION_STATES = (*GPU_ACTIVITY_STATES, GPU_STATUS_UNAVAILABLE)


def activity_matches_processes(status: str, processes: list) -> bool:
    """관측 불가 상태에서는 빈 목록으로 유휴 여부를 추론하지 않는다."""
    return status not in GPU_ACTIVITY_STATES or (status == GPU_STATUS_BUSY) == bool(processes)
