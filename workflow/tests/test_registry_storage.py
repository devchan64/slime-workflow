"""임시 저장소에서 읽기 전용 관측과 파일 교체 시 연결 정리를 확인한다."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_process_registry import (
    observe_private_process_registry, open_private_process_registry,
)
from workflow.domains.hermes_agent.independent_registry_storage import open_registry_database


class RegistryStorageTests(TestCase):
    def setUp(self):
        self.registry_root_path = Path(self.enterContext(TemporaryDirectory()))
        self.registry_database_path = self.registry_root_path / 'state/process.sqlite3'

    def test_observation_does_not_create_missing_storage(self):
        self.assertEqual(observe_private_process_registry(self.registry_root_path), {
            'state': 'not_recorded', 'process_identity': 'unconfirmed', 'restart_safe': False,
        })
        self.assertFalse(self.registry_database_path.parent.exists())

    def test_observer_cannot_write_and_closes_connection(self):
        with open_private_process_registry(self.registry_root_path):
            pass
        with open_registry_database(self.registry_root_path, allow_database_write=False) as registry_database_connection:
            self.assertEqual(registry_database_connection.execute('PRAGMA query_only').fetchone(), (1,))
            with self.assertRaises(sqlite3.OperationalError):
                registry_database_connection.execute('CREATE TABLE unexpected_write (id INTEGER)')
        with self.assertRaises(sqlite3.ProgrammingError):
            registry_database_connection.execute('SELECT 1')

    def test_replaced_file_rejected_before_database_use(self):
        original_database_connect = sqlite3.connect
        opened_database_connections = []

        def replace_file_after_connection(*database_connect_args, **database_connect_options):
            registry_database_connection = original_database_connect(*database_connect_args, **database_connect_options)
            opened_database_connections.append(registry_database_connection)
            self.registry_database_path.rename(self.registry_database_path.with_suffix('.old'))
            self.registry_database_path.touch(mode=0o600)
            return registry_database_connection

        for allow_database_write in (False, True):
            with self.subTest(writable=allow_database_write):
                with open_private_process_registry(self.registry_root_path):
                    pass
                with patch.object(sqlite3, 'connect', side_effect=replace_file_after_connection):
                    with self.assertRaises(ValueError):
                        with open_registry_database(self.registry_root_path, allow_database_write=allow_database_write):
                            self.fail('교체된 DB 연결을 사용하면 안 됩니다.')
                with self.assertRaises(sqlite3.ProgrammingError):
                    opened_database_connections.pop().execute('SELECT 1')
                self.assertEqual(self.registry_database_path.stat().st_size, 0)

    def test_public_state_directory_is_rejected_without_permission_changes(self):
        self.registry_database_path.parent.mkdir()
        self.registry_database_path.parent.chmod(0o755)
        self.assertEqual(observe_private_process_registry(self.registry_root_path)['state'], 'unconfirmed')
        with self.assertRaises(ValueError):
            with open_private_process_registry(self.registry_root_path):
                self.fail('다른 사용자에게 공개된 상태 디렉터리입니다.')
        self.assertFalse(self.registry_database_path.exists())
        self.assertEqual(self.registry_database_path.parent.stat().st_mode & 0o777, 0o755)
