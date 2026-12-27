"""Partition registered tests once, then verify actual execution against that inventory."""
from pathlib import Path
from collections import Counter
import json
import os
from contextlib import ExitStack
from workflow.tests.audit_timing import stage, write_rankings
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

from workflow.tests.audit_assets import CASES
from workflow.tests.audit_options import host_selections

HOST = tuple('workflow.tests.test_hermes_worker.HermesWorkerTests.test_' + name for name in (
    'audio_source_status_from_real_isolated_client', 'capability_search_from_real_isolated_client',
    'image_source_status_from_real_isolated_client', 'kimodo_source_status_from_real_isolated_client',
    'real_isolated_network_cannot_reach_host_loopback', 'video_source_status_from_real_isolated_client',
))
# These modules exercise the installed runtimes, process ownership or real namespaces.
HOST_MODULES = tuple('workflow.tests.test_hermes_' + name for name in (
    'configure', 'context_budget_sandbox', 'context_file_limit', 'context_sandbox',
    'file_tool_isolation_contract', 'independent_config_snapshot', 'independent_fd_handoff',
    'independent_prepare', 'independent_process_registry', 'independent_rpc',
    'independent_sandbox_launch', 'independent_secrets', 'independent_supervisor',
    'installed_rpc_contract', 'model_backup_observer', 'official_context_snapshot',
    'official_model_routes', 'official_qwen_listener', 'official_session_protocol',
    'official_skills', 'readonly_mcp', 'runtime_home',
))
COUNTS = ('passed', 'failed', 'errors', 'skipped')


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


# Whole modules keep class fixtures local. Only isolated suites run beside base.
SHARDS = {
    'maps': ('workflow.tests.test_map_asset_sources',),
    'render': ('workflow.tests.test_map_render_profiles', 'workflow.tests.test_map_source_alignment_review'),
    'mcp': ('workflow.tests.test_hermes_mcp_transport_registry',),
    'story': ('generators.writer_agent.tests.test_scene_membership',),
}


def group_for(name):
    if (name in HOST or name.rsplit('.', 2)[0] in HOST_MODULES
            or any(name.startswith(target + '.') for target in host_selections())):
        return 'host-hermes'
    for group, (_, case) in CASES.items():
        if name.startswith(case + '.'):
            return group
    for group, modules in SHARDS.items():
        if name.rsplit('.', 2)[0] in modules:
            return group
    return 'base'


def validate_inventory(inventory):
    duplicates = [name for name, count in Counter(inventory).items() if count > 1]
    missing = set(HOST) - set(inventory)
    if duplicates or missing:
        raise ValueError(f'등록 검사 중복 {duplicates}, 호스트 검사 누락 {sorted(missing)}')


def run_shard(root, group):
    from workflow.tests.run_music_regression import execute_regression_worker
    (root / group).mkdir()
    with stage(root, group):
        return execute_regression_worker(SHARDS[group], group, root / group)


def run_base(root):
    from workflow.tests.run_management_audit import MANAGEMENT_AUDIT_MODULES
    from workflow.tests.run_music_regression import execute_regression_worker
    with stage(root, 'gui'):
        subprocess.run(['npm', 'run', 'build'], cwd='gui', check=True)
    with stage(root, 'collection'):
        suite = unittest.defaultTestLoader.loadTestsFromNames(MANAGEMENT_AUDIT_MODULES)
        cases = list(flatten(suite))
        inventory = [case.id() for case in cases]
        (root / 'inventory.json').write_text(json.dumps(inventory, indent=2))
        validate_inventory(inventory)
        base = unittest.TestSuite(case for case in cases if group_for(case.id()) == 'base')
        (root / 'base').mkdir()

    commands = [[sys.executable, '-m', 'workflow.tests.audit_groups', str(root), group] for group in SHARDS]
    # SIGALRM and fork-based tests need a single-threaded main interpreter.
    parallel = os.environ.get('SLIME_AUDIT_SERIAL') != '1'
    with ExitStack() as stack:
        workers = [stack.enter_context(subprocess.Popen(cmd)) for cmd in commands] if parallel else []
        with stage(root, 'base'):
            code = execute_regression_worker((), 'base', root / 'base', suite=base)
        if parallel:
            codes = [worker.wait() for worker in workers]
        else:
            codes = [subprocess.run(cmd).returncode for cmd in commands]
    return code or int(any(codes))


def run_host(root):
    from workflow.tests.run_music_regression import execute_regression_worker
    (root / 'host-hermes').mkdir()
    return execute_regression_worker(HOST + HOST_MODULES + host_selections(), 'host-hermes', root / 'host-hermes')


def combine(root, exit_code):
    inventory = json.loads((root / 'inventory.json').read_text())
    validate_inventory(inventory)
    total = dict.fromkeys(COUNTS, 0)
    groups = {}
    diagnostics = []
    junit = ET.Element('testsuites')
    with (root / 'execution.log').open('w') as log:
        for group in ('base', *SHARDS, 'host-hermes', *CASES):
            if group in SHARDS and not any(group_for(name) == group for name in inventory):
                continue
            path = root / group
            summary = json.loads((path / 'summary.json').read_text())
            expected = {name for name in inventory if group_for(name) == group}
            actual = json.loads((path / 'executed.json').read_text())
            if not expected or set(actual) != expected or len(actual) != len(expected):
                raise ValueError(f'{group} 실행 목록 불일치: 누락 {expected - set(actual)}, 중복 또는 추가 {set(actual) - expected}')
            counts = {key: summary[key] for key in COUNTS}
            if sum(counts.values()) != len(actual) or min(counts.values()) < 0:
                raise ValueError(f'{group} 집계 불일치')
            groups[group] = dict(counts, elapsed_seconds=summary['elapsed_seconds'], exit_code=summary['exit_code'])
            for key in COUNTS:
                total[key] += counts[key]
            exit_code = exit_code or summary['exit_code']
            diagnostics.extend(summary.get('diagnostics', []))
            suite = ET.parse(path / 'junit.xml').getroot()
            suite.set('name', group)
            junit.append(suite)
            print(f'=== {group} ===', file=log)
            with (path / 'execution.log').open() as source:
                for line in source:
                    log.write(line)
    write_rankings(root, groups)
    ET.ElementTree(junit).write(root / 'junit.xml', encoding='utf-8')
    if total['failed'] or total['errors'] or total['skipped']:
        exit_code = exit_code or 1
    result = dict(total, exit_code=exit_code, groups=groups, diagnostics=diagnostics[:8])
    (root / 'exit-code').write_text(str(exit_code))
    (root / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    return result


if __name__ == '__main__':
    root = Path(sys.argv[1])
    sys.exit(run_shard(root, sys.argv[2]) if len(sys.argv) == 3 else run_host(root))
