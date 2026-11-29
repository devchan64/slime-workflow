"""폐기된 바닥 타일 생성 파이프라인 실행 차단."""


def execute_floor_pipeline(current_job_root, current_request_record):
    raise ValueError('폐기된 바닥 타일 생성 파이프라인은 실행할 수 없습니다.')
