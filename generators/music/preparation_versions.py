"""가중치 다운로드·로딩 규약이 같은 것으로 검증한 런타임만 기존 준비 기록을 공유한다."""

PREPARED_FILENAME = 'prepared.json'
# 110bf6a8과 26337fb0은 상수 추출 전후다. 상주 재사용은 준비 파일과 최초 적재 방식을 유지한다.
# 새 런타임이 추가되면 자동 승계하지 않는다. 기본 동작은 여전히 전체 파일 해시 일치다.
REVIEWED_RUNTIME = '289aab6ffaf5da1c2a4ac0f8d281678b443a9a03dc961fc98ebfe29e71fc4ef9'
COMPATIBLE_PREPARATIONS = frozenset({
    'd8b546543ff762e46f7efbe09590b4ce19f6c2c5b471d66b45088e7ad6531c11',
    'c1d3a10a35beb3c37d38ce6bcf49a0b61a63f5299b95b2074c13349173db04c4',
    '50e254c6ddaf578959801e0c8c56fd0f79477bd239c8896570d253db79a3f179',
})


def compatible_preparation(prepared: str | None, runtime: str) -> bool:
    if not isinstance(prepared, str):
        return False
    return prepared == runtime or (runtime == REVIEWED_RUNTIME and prepared in COMPATIBLE_PREPARATIONS)
