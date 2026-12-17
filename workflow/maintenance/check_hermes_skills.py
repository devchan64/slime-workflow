"""Hermes 스킬 원본, 공식 참조본과 CLI·MCP 계약을 대조한다."""
import argparse
import ast
import re
from pathlib import Path

from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS, RETIRED_GENERATOR_SERVICES, inspect_management_policy_rejection
from workflow.domains.hermes_agent.workflow_skills import DEFAULT_WORKSPACE, SKILL_ROOT, load_skill_registry
from workflow.domains.hermes_agent.report_skills import REPORT_SERVICES
from workflow.domains.hermes_agent.capabilities import list_hermes_capability_catalog
from workflow.maintenance.check_hermes_mcp_coverage import inspect_hermes_mcp_command_coverage

RETIRED = re.compile(r'(?<![a-z0-9])(?:flux|wan(?:[ ._-]?2(?:[.]?[12])?)?|qwen[ ._-]?2[.\d]*|magenta|momask|anypose|hy-motion|vnccs|character-source-status|'
                     + '|'.join(map(re.escape, sorted(RETIRED_GENERATOR_SERVICES))) + r')(?![a-z0-9])|플럭스|캐릭터 생성기 이력', re.I)
TOOL = re.compile(r'\b(?:[a-z]+_hermes_\w+|(?:list|execute)_management_\w+)\b')
CLI = re.compile(r'manager\.py\s+(?:command|help)\s+([\w-]+)\s+([\w-]+)')
BRIDGE = re.compile(r'management-status\.py\s+([a-z][a-z0-9-]+)')


def check_text(text, tools, bridge):
    problems = []
    for i, line in enumerate(text.splitlines(), 1):
        if match := RETIRED.search(line):
            problems.append(f'{i} 폐기된 대상 {match[0]}')
        for name in TOOL.findall(line):
            if name not in tools:
                problems.append(f'{i} 미등록 MCP 도구 {name}')
        references = re.findall(r'`([a-z-]+(?:-source-status|-catalog)|source-history|minimax-forms|capture-map-check|capture-status|model-backup-history)`', line)
        for name in BRIDGE.findall(line) + references:
            if name not in bridge:
                problems.append(f'{i} 미등록 격리 명령 {name}')
        commands = CLI.findall(line)
        commands.extend(('model-downloads', cmd) for cmd in re.findall(r'`(backup-[a-z-]+)`', line))
        commands.extend(('hermes-agent', cmd) for cmd in re.findall(r'`(hermes-[a-z-]+)`', line))
        for service, cmd in commands:
            if cmd not in MANAGEMENT_SERVICE_COMMANDS.get(service, ()) or inspect_management_policy_rejection(service, cmd):
                problems.append(f'{i} 미지원 CLI 명령 {service} {cmd}')
        for name in re.findall(r'`(minimax-h3-[a-z0-9-]+)`', line):
            if name not in MANAGEMENT_SERVICE_COMMANDS:
                problems.append(f'{i} 미등록 생성기 {name}')
    return problems


def check_skills(workspace=DEFAULT_WORKSPACE, sync=False):
    root = Path(workspace) / SKILL_ROOT
    official = root.parent / 'official_skills'
    registry = dict(load_skill_registry(workspace))
    problems = []
    if {n for n in registry if n.startswith('report-')} != {'report-' + n for n in REPORT_SERVICES}:
        problems.append('자동 보고서 서비스와 등록 스킬 불일치')
    for directory, expected in [(root, set(registry)), (official, {'slime-workflow', 'slime-sprite-sheet-registration'} | {'slime-' + n for n in registry})]:
        actual = {p.parent.name for p in directory.glob('*/SKILL.md')}
        if actual != expected:
            problems.append(f'{directory} 스킬 목록 불일치 {sorted(actual ^ expected)}')
    for name in registry:
        original = root / name / 'SKILL.md'
        copy = official / ('slime-' + name) / 'references/legacy-skill.md'
        if copy.is_symlink() or not copy.resolve().is_relative_to(official.resolve()):
            raise ValueError(f'공식 참조 경로 오류 {copy}')
        if not copy.exists() or original.read_bytes() != copy.read_bytes():
            if sync:
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(original.read_bytes())
            else:
                problems.append(f'{name} 참조본 갱신 필요')
    source = (Path(workspace) / 'mcp/hermes_server.py').read_text()
    tools = {n.name for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and any(isinstance(d, ast.Call) and ast.unparse(d.func) == 'hermes_mcp_server.tool' for d in n.decorator_list)}
    coverage = inspect_hermes_mcp_command_coverage(source, list_hermes_capability_catalog()['records'])
    for key in ('missing', 'unadvertised', 'dynamic', 'unsafe_read_only'):
        if coverage[key]:
            problems.append(f'MCP {key} {coverage[key]}')
    client = ast.parse((root.parent / 'management_status_client.py').read_text())
    bridge = {n.value for n in ast.walk(client) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    server = ast.parse((root.parent / 'management_bridge.py').read_text())
    bridge &= {n.value.decode().strip() for n in ast.walk(server)
               if isinstance(n, ast.Constant) and isinstance(n.value, bytes) and n.value.isascii()}
    paths = [*root.rglob('*.md'), *official.rglob('*.md'), root/'registry.json', root.parent/'worker.py', root.parent/'workflow_skills.py']
    for path in paths:
        content = path.read_text()
        if path.suffix == '.py':
            content = '\n'.join(n.value for n in ast.walk(ast.parse(content))
                                if isinstance(n, ast.Constant) and isinstance(n.value, str))
        for problem in check_text(content, tools, bridge):
            problems.append(f'{path.relative_to(workspace)}:{problem}')
    return problems


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sync', action='store_true', help='격리 스킬에서 공식 참조본을 갱신한다.')
    errors = check_skills(sync=parser.parse_args().sync)
    if errors:
        raise SystemExit('\n'.join(errors))
    print('Hermes 스킬 등록·참조본·CLI·MCP 명령 대조 통과')
