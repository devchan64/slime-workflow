"""공급 원문은 그대로 두고 역할별 검수 회차와 채택 이력을 관리한다."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import yaml

from workflow.common.strict_yaml import UniqueConfigLoader

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class PromptSource:
    role: str
    supplier_version: str
    digest: str
    issued_year: int | None = None

    @property
    def source(self):
        return f'prompts/common/{self.role}-v{self.supplier_version}.yaml'

    @property
    def identifier(self):
        return 'slime_common_' + self.role.replace('-', '_')

    @property
    def revision(self):
        # 조회한 해가 바뀌어도 저장 요청의 회차는 등록 당시 값으로 유지한다.
        history = REVISIONS[self.role]
        position = history.index(self)
        if self.issued_year is None:
            if self not in LEGACY_SOURCES:
                raise ValueError('신규 공통 프롬프트의 발급 연도가 필요합니다.')
            return f'r{position + 1}'
        if not 2000 <= self.issued_year <= 2099:
            raise ValueError('발급 연도는 네 자리 연도로 기록하세요.')
        number = 1 + sum(source.issued_year == self.issued_year for source in history[:position])
        return f'r{self.issued_year % 100:02d}.{number}'

    @property
    def version(self):
        history = ADOPTIONS.get(self.role, ())
        return 'main' if history and history[-1] == self else self.revision

    def read(self):
        path = ROOT / self.source
        if path.resolve() != path:
            raise ValueError('공통 프롬프트 원본 경로 오류')
        data = yaml.load(path.read_bytes(), Loader=UniqueConfigLoader)
        if (not isinstance(data, dict) or data.get('prompt_id') != self.identifier
                or data.get('version') != self.supplier_version or data.get('sha256') != self.digest
                or not isinstance(data.get('prompt'), str) or not data['prompt'].strip()
                or sha256(data['prompt'].encode()).hexdigest() != self.digest
                or len(data['prompt'].split()) != data.get('word_count')):
            raise ValueError(f'공통 프롬프트 원문 무결성 오류 {self.source}')
        return data


STYLE = PromptSource('art-style', '1.5.0', 'ca366d541fda72a98d6746a0cbf8d01c008398b15f8dcc0226a49cc3231000c7')
GLOSSARY_APPEARANCE = PromptSource('character-appearance', '1.2.0',
                                   'eef2426e5020238961c301f51ac839170c97875837c5a6ec085aa6354ef5bd49')
APPEARANCE = PromptSource('character-appearance', '1.3.0',
                          'c7c7a0ef0e4b5f5c3ac1eff40c26f8e15747f853c0fe5ce2f80c24c9a0c26818')
LEGACY_SOURCES = (STYLE, GLOSSARY_APPEARANCE, APPEARANCE)
# 역할별로 끝에만 추가한다. 새 검수본이 기존 생성 입력을 자동으로 바꾸지 않는다.
REVISIONS = {STYLE.role: (STYLE,), APPEARANCE.role: (GLOSSARY_APPEARANCE, APPEARANCE)}
ADOPTIONS = {}
GLOSSARY_SOURCES = {'slime-workflow/' + item.source: item for item in (STYLE, GLOSSARY_APPEARANCE)}


def matches_style_snapshot(style):
    fields = {'id', 'version', 'source', 'prompt', 'sha256', 'already_present', 'user_prompt'}
    if not isinstance(style, dict):
        return False
    for item in REVISIONS['art-style']:
        if (style.get('source'), style.get('id'), style.get('sha256')) != (item.source, item.identifier, item.digest):
            continue
        if set(style) == fields:
            # 이전 요청은 version 하나에 공급 버전을 기록했다.
            return item.supplier_version == '1.5.0' and style['version'] == item.supplier_version
        return (set(style) == fields | {'supplier_version'} and style['supplier_version'] == item.supplier_version
                and (style['version'] == item.revision
                     or (item.issued_year is None and style['version'] == 'v1-' + item.revision)
                     or (style['version'] in ('main', 'v1') and item in ADOPTIONS.get(item.role, ()))))
    return False
