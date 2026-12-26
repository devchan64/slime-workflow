"""Run asset-service fixtures against a fresh PostgreSQL cluster inside the audit container."""
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from workflow.tests.audit_timing import stage

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT.parent / 'slime-assets'
REPORT = Path('/report')
ENGINE_VENDOR_DIRECTORY = 'vendor'
ENGINE_CHECKSUM_FILENAME = 'SHA256SUMS'
ENGINE_WHEEL_PATTERN = 'slime_engine-*-py3-none-any.whl'
ENGINE_INSTALL_DIRECTORY = 'asset-engine'
ENGINE_VERIFICATION_MODULE = 'slime_engine.verify_install'
ENGINE_INSTALL_STAGE = 'asset-engine-install'
PYTHON_PATH_VARIABLE = 'PYTHONPATH'
CASES = {
    'asset-http': ('test_management_gateway_over_real_http',
                   'workflow.tests.test_asset_service_http.AssetServiceHttpTests'),
    'asset-ledger': ('test_current_ledger_seed_export_roundtrip',
                     'workflow.tests.test_asset_ledger_roundtrip.AssetLedgerRoundtripTests'),
}


def install_asset_engine(asset_repository_root: Path, audit_scratch_directory: Path) -> Path:
    """DB를 만들기 전에 에셋 스냅샷의 배포본만 검증해 임시 경로에 설치한다."""
    engine_vendor_directory = asset_repository_root / ENGINE_VENDOR_DIRECTORY
    engine_wheel_paths = list(engine_vendor_directory.glob(ENGINE_WHEEL_PATTERN))
    if len(engine_wheel_paths) != 1:
        raise ValueError('에셋 검사에 사용할 엔진 Wheel이 하나여야 합니다.')
    engine_wheel_path = engine_wheel_paths[0]
    engine_checksum_path = engine_vendor_directory / ENGINE_CHECKSUM_FILENAME
    expected_engine_digest = sha256(engine_wheel_path.read_bytes()).hexdigest()
    if engine_checksum_path.read_text(encoding='ascii').split() != [expected_engine_digest, engine_wheel_path.name]:
        raise ValueError('에셋 엔진 Wheel의 파일명 또는 체크섬이 일치하지 않습니다.')
    engine_install_path = audit_scratch_directory / ENGINE_INSTALL_DIRECTORY
    subprocess.run(
        [sys.executable, '-m', 'pip', 'install', '--no-index', '--no-deps', '--target',
         str(engine_install_path), str(engine_wheel_path)],
        check=True,
    )
    # 전역 설치본과 PYTHONPATH가 임시 설치의 누락을 가리지 않도록 표준 라이브러리만 허용한다.
    subprocess.run(
        [sys.executable, '-E', '-S', '-m', ENGINE_VERIFICATION_MODULE, str(engine_vendor_directory.resolve())],
        cwd=engine_install_path, check=True,
    )
    return engine_install_path


def asset_fixture_python_path(engine_install_path: Path) -> str:
    """하위 API 검사도 원장 준비와 같은 엔진을 먼저 읽고, 기존 모듈 경로는 보존한다."""
    original_python_path = os.environ.get(PYTHON_PATH_VARIABLE)
    if not original_python_path:
        return str(engine_install_path)
    return os.pathsep.join((str(engine_install_path), original_python_path))


def seed_bundle(engine_install_path: Path):
    from workflow.common.actor_ledger import read_asset_bytes
    from workflow.common.map_tile_assets import load_registered_tiles, resolve_registered_asset
    from workflow.domains.map_assets.database_seed import build_billboard_database_seed, build_map_database_seed
    from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document
    effects = load_unique_yaml_document(ASSETS / 'assets/sprites/effects/catalog.yaml')['effects']
    registry = load_registered_tiles()
    for effect in effects:
        if effect['renderer'] == 'waypoint-animation':
            path, metadata = resolve_registered_asset(effect['animation'], *registry, 'assets/sprites/effects')
            effect['animationData'] = json.loads(read_asset_bytes(path, metadata['sha256']))
    sys.path[:0] = [str(ASSETS), str(engine_install_path)]
    try:
        from asset_service.table_ledger import ACTOR_TABLE_NAMES
        from asset_service.registrations import read_catalog
        paths = {effect[key] for effect in effects for key in ('image', 'animation') if key in effect}
        registrations = [row for row in read_catalog(ASSETS)['assets'] if row['path'] in paths]
    finally:
        del sys.path[:2]
    return {'registrations': registrations, 'spriteTables': {name: [] for name in ACTOR_TABLE_NAMES},
            'billboards': build_billboard_database_seed(ASSETS, '/assets'),
            'maps': build_map_database_seed(ASSETS), 'effects': effects}


def run_assets(groups):
    with tempfile.TemporaryDirectory() as scratch:
        tmp = Path(scratch)
        with stage(REPORT, ENGINE_INSTALL_STAGE):
            engine_install_path = install_asset_engine(ASSETS, tmp)
        # Docker uses the submitting user's numeric uid, which may have no passwd entry.
        passwd = tmp / 'passwd'
        passwd.write_text(f'audit:x:{os.getuid()}:{os.getgid()}:audit:/tmp:/bin/sh\n')
        password = tmp / 'password'
        password.touch(mode=0o600)
        password.write_text(secrets.token_hex(24))
        pg = dict(os.environ, LD_PRELOAD='libnss_wrapper.so', NSS_WRAPPER_PASSWD=str(passwd),
                  NSS_WRAPPER_GROUP='/etc/group', PGDATA=str(tmp / 'db'))
        subprocess.run(['initdb', '-U', 'asset_test_owner', '--pwfile', password, '--auth-host=scram-sha-256',
                        '--auth-local=trust', '--no-sync', '--locale=C.UTF-8'], env=pg, check=True)
        subprocess.run(['pg_ctl', '-w', 'start', '-o', f'-F -k {tmp} -h 127.0.0.1 -p 55432'], env=pg, check=True)
        try:
            subprocess.run(['createdb', '-h', tmp, '-p', '55432', '-U', 'asset_test_owner', 'slime_assets_local'],
                           env=pg, check=True)
            seed = tmp / 'seed.json'
            if 'asset-ledger' in groups:
                with stage(REPORT, 'seed'):
                    seed.write_text(json.dumps(seed_bundle(engine_install_path), ensure_ascii=False))
            # The upstream fixtures invoke the workflow interpreter only while their API is live.
            client = tmp / 'workflow-client'
            client.write_text('#!/bin/sh\nexec python -m workflow.tests.audit_assets client "$@"\n')
            client.chmod(0o700)
            env = dict(os.environ, ASSET_TEST_DATABASE_PORT='55432', ASSET_TEST_PASSWORD_FILE=str(password),
                       ASSET_TEST_WORKFLOW_ROOT=str(ROOT), ASSET_TEST_WORKFLOW_PYTHON=str(client),
                       ASSET_TEST_LEDGER_SOURCE_ROOT=str(ASSETS), ASSET_TEST_SEED_FILE=str(seed))
            env[PYTHON_PATH_VARIABLE] = asset_fixture_python_path(engine_install_path)
            failed = False
            for group in groups:
                case, _ = CASES[group]
                directory = REPORT / group
                directory.mkdir()
                with stage(REPORT, group + '-fixture'), (directory / 'fixture.log').open('w') as log:
                    result = subprocess.run([sys.executable, '-m', 'unittest', '-v',
                                             'asset_service.test_api.AssetServiceApiTests.' + case],
                                            cwd=ASSETS, env=dict(env, AUDIT_GROUP=group),
                                            stdout=log, stderr=subprocess.STDOUT, timeout=400)
                if result.returncode or not (directory / 'summary.json').is_file():
                    print(f'{group}: fixture failed, see {directory}/fixture.log')
                    failed = True
            return int(failed)
        finally:
            subprocess.run(['pg_ctl', 'stop', '-m', 'fast', '-w'], env=pg, check=True)


if __name__ == '__main__':
    if sys.argv[1:2] == ['client']:
        from workflow.tests.run_music_regression import execute_regression_worker
        group = os.environ['AUDIT_GROUP']
        case = CASES[group][1]
        if sys.argv[2:4] != ['-m', 'unittest'] or sys.argv[4] not in (case, case.rsplit('.', 1)[0]):
            raise ValueError('Unexpected asset fixture command')
        sys.exit(execute_regression_worker([case], group, REPORT / group))
    sys.exit(run_assets(sys.argv[1:] or CASES))
