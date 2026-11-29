"""폐기된 Wan 2.1 T2V 작업자의 이력 경로와 실행 차단."""
from pathlib import Path

JOB_STORAGE = Path(__file__).resolve().parents[2] / '.tmp/test/wan21-t2v'


def execute(job, attempt, request, metrics):
    raise RuntimeError('Wan 2.1 T2V 생성 기능은 폐기되었습니다.')


if __name__ == '__main__':
    raise SystemExit('Wan 2.1 T2V 작업자는 폐기되어 새 작업을 실행하지 않습니다.')
