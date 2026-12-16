"""Register the checkout's STDIO server and probe its effective Codex configuration."""
import argparse
import asyncio
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib

NAME = 'slime-hermes'
ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / '.local/hermes-mcp/bin/python'
SERVER = ROOT / 'mcp/hermes_server.py'


def codex_cli():
    candidates = [os.environ.get('CODEX_CLI_PATH'), shutil.which('codex'),
                  '/usr/lib/chatgpt/resources/codex', '/opt/ChatGPT/resources/codex']
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise ValueError('Codex CLI 실행 파일을 찾을 수 없습니다.')


def registration(cli):
    result = subprocess.run([cli, 'mcp', 'list', '--json'], capture_output=True, text=True, check=True)
    return next((row for row in json.loads(result.stdout) if row['name'] == NAME), None)


def same_paths(record):
    transport = record['transport']
    return (transport['type'] == 'stdio' and transport['command'] == str(PYTHON)
            and transport['args'] == [str(SERVER)])


def replace_paths(config, existing):
    # Codex mcp add replaces the whole named table, including tool filters.
    original = config.read_bytes()
    expected = tomllib.loads(original.decode())
    entry = expected.get('mcp_servers', {}).get(NAME)
    if not entry or entry.get('command') != existing['transport'].get('command') or entry.get('args', []) != existing['transport'].get('args'):
        raise ValueError('사용자 config.toml의 등록과 실제 적용된 등록이 다릅니다.')
    lines = original.decode().splitlines(keepends=True)
    header = re.compile(r"""^\s*\[\s*(?:mcp_servers|"mcp_servers"|'mcp_servers')\s*\.\s*(?:slime-hermes|"slime-hermes"|'slime-hermes')\s*\]\s*(?:#.*)?$""")
    index = next((i+1 for i,line in enumerate(lines) if header.fullmatch(line.rstrip())), None)
    if index is None:
        raise ValueError('사용자 설정에서 독립된 slime-hermes 테이블을 찾을 수 없습니다.')
    for key, value in [('command', str(PYTHON)), ('args', [str(SERVER)])]:
        expected['mcp_servers'][NAME][key] = value
        i = index
        while i < len(lines) and not lines[i].lstrip().startswith('['):
            if re.match(r'^\s*'+key+r'\s*=', lines[i]):
                end = i + 1
                while True:
                    try:
                        tomllib.loads(''.join(lines[i:end]))
                        break
                    except tomllib.TOMLDecodeError:
                        if end == len(lines):
                            raise
                        end += 1
                lines[i:end] = [key+' = '+json.dumps(value, ensure_ascii=False)+'\n']
                break
            i += 1
        else:
            lines.insert(index, key+' = '+json.dumps(value, ensure_ascii=False)+'\n')
    updated = ''.join(lines)
    if tomllib.loads(updated) != expected:
        raise ValueError('등록 경로 외의 설정 변경이 감지되었습니다.')
    with tempfile.NamedTemporaryFile(dir=config.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            os.fchmod(tmp.fileno(), stat.S_IMODE(config.stat().st_mode))
            tmp.write(updated.encode())
            tmp.flush()
            os.fsync(tmp.fileno())
            if config.read_bytes() != original:
                raise ValueError('검토 중 Codex 설정이 변경되었습니다. 다시 실행하세요.')
            os.replace(temp, config)
        finally:
            temp.unlink(missing_ok=True)


def register(cli, replace):
    config = (Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))/'config.toml').resolve()
    config.parent.mkdir(parents=True, exist_ok=True)
    with (config.parent/'slime-hermes-register.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        existing = registration(cli)
        if existing and same_paths(existing):
            print('slime-hermes 등록 경로 일치')
            return
        if existing:
            old = existing['transport']
            print('현재 실행 파일:', old.get('command', old['type']), '\n현재 서버:', (old.get('args') or [])[:1])
            print('새 실행 파일:', PYTHON, '\n새 서버:', SERVER)
            if not replace or old['type'] != 'stdio':
                raise ValueError('기존 STDIO 등록 경로 전환에는 --replace가 필요합니다.' if old['type']=='stdio' else '기존 등록은 STDIO 전송이 아닙니다.')
            replace_paths(config, existing)
        else:
            subprocess.run([cli,'mcp','add',NAME,'--',str(PYTHON),str(SERVER)],check=True)
        if not same_paths(registration(cli)):
            raise ValueError('등록 결과 경로가 일치하지 않습니다.')
        print('slime-hermes 등록 완료')


async def probe(record):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    t = record['transport']
    env = {key:os.environ[key] for key in t.get('env_vars',[]) if key in os.environ}
    env.update(t.get('env') or {})
    params = StdioServerParameters(command=t['command'],args=t['args'],cwd=t.get('cwd'),env=env)
    stage = 'MCP 서버 시작'
    try:
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            async with asyncio.timeout(record.get('startup_timeout_sec') or 30):
                await session.initialize()
            stage = 'MCP 도구 목록'
            async with asyncio.timeout(record.get('tool_timeout_sec') or 60):
                names = {tool.name for tool in (await session.list_tools()).tools}
                for name, args, field in [('list_management_gateway_commands', {'service':'hermes-agent'}, 'commands'),
                                          ('list_hermes_document_relations', {}, 'items')]:
                    if name not in names or name in (record.get('disabled_tools') or []) or (record.get('enabled_tools') is not None and name not in record['enabled_tools']):
                        raise ValueError('사용 가능한 도구 목록에서 누락: '+name)
                    stage = '게이트웨이 명령 목록' if field=='commands' else '게이트웨이 문서 관계 조회'
                    response = await session.call_tool(name,args)
                    if response.is_error:
                        raise ValueError(response.content[0].text)
                    data = json.loads(response.content[0].text)
                    if not isinstance(data.get(field),list) or (field=='commands' and 'hermes-relation-list' not in data[field]):
                        raise ValueError('응답 계약 오류')
                    print(stage, len(data[field]), flush=True)
                    stage = 'MCP 도구 목록'
    except Exception as error:
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        raise ValueError(f'{stage} 실패: {error}') from error


def run(arguments):
    parser = argparse.ArgumentParser(prog='workflow mcp', description='현재 체크아웃의 Codex MCP 등록과 연결을 관리합니다.')
    commands = parser.add_subparsers(dest='action',required=True)
    commands.add_parser('register', help='현재 체크아웃의 MCP 등록', description='현재 체크아웃의 MCP 서버를 Codex에 등록합니다.').add_argument('--replace',action='store_true',help='기존 등록을 현재 체크아웃의 경로로 교체')
    commands.add_parser('doctor', help='등록과 실제 STDIO·게이트웨이 연결 확인', description='등록 경로와 활성 상태, 실제 STDIO 및 게이트웨이 연결을 검사합니다.')
    opts = parser.parse_args(arguments)
    try:
        if not PYTHON.is_file() or not os.access(PYTHON,os.X_OK) or not SERVER.is_file():
            raise ValueError('MCP 실행 경로 오류: setup --scope hermes-mcp 및 서버 경로를 확인하세요.')
        cli = codex_cli()
        if opts.action=='register':
            register(cli,opts.replace)
        else:
            record = registration(cli)
            if not record or not same_paths(record) or not record.get('enabled'):
                raise ValueError('Codex 등록 경로 또는 활성 상태 오류: mcp register로 확인하세요.')
            return subprocess.run([str(PYTHON),str(Path(__file__).resolve())],input=json.dumps(record),text=True).returncode
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        print(error,file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    try:
        asyncio.run(probe(json.load(sys.stdin)))
    except (ImportError,ValueError) as error:
        sys.exit(str(error))
