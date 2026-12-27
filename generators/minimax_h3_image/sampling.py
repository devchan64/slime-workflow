"""MiniMax 이미지 생성 요청과 저장된 결과의 샘플러 규격."""

EULER_SAMPLER = 'euler'
LCM_SAMPLER = 'lcm'
RESULT_IMAGE_FILENAME = 'result.png'

SAMPLERS = (EULER_SAMPLER, LCM_SAMPLER)
DEFAULT_SAMPLER = LCM_SAMPLER


def saved_sampler(request):
    '''샘플러를 기록하기 전의 작업은 Euler로 실행했으므로 새 요청의 기본값을 적용하지 않는다.'''
    return request.get('sampler', EULER_SAMPLER)
