from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from workflow.domains.agent_hub.migration import import_legacy_hub
from workflow.domains.agent_hub.store import HubStore


class AgentHubMigrationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.destination = self.root / 'runs.sqlite3'
        with closing(sqlite3.connect(self.destination)) as conn, conn:
            conn.execute('CREATE TABLE workflow_run (run_id TEXT PRIMARY KEY)')
            conn.execute("INSERT INTO workflow_run VALUES ('existing')")
        self.legacy_path = self.root / 'legacy.sqlite'
        HubStore(self.legacy_path, self.root).post_message(from_agent='codex', to_agent='antigravity', body='hello')
        with closing(sqlite3.connect(self.legacy_path)) as conn, conn:
            conn.execute('PRAGMA foreign_keys=OFF')
            for table in ('messages', 'notes', 'path_locks', 'tasks', 'agents'):
                conn.execute(f'ALTER TABLE agent_hub_{table} RENAME TO {table}')

    def test_import_preserves_existing_workflow_and_messages(self):
        result = import_legacy_hub(self.legacy_path, self.destination, self.root)
        self.assertEqual(result['counts']['messages'], 1)
        self.assertEqual(import_legacy_hub(self.legacy_path, self.destination, self.root)['status'], 'already_imported')
        store = HubStore(self.destination, self.root)
        self.assertEqual(store.read_messages(agent_name='antigravity')[0]['body'], 'hello')
        with closing(sqlite3.connect(self.destination)) as conn, conn:
            self.assertEqual(conn.execute('SELECT run_id FROM workflow_run').fetchone()[0], 'existing')

    def test_import_rejects_existing_hub_data(self):
        HubStore(self.destination, self.root).post_message(from_agent='codex', to_agent='antigravity', body='new')
        with self.assertRaises(ValueError):
            import_legacy_hub(self.legacy_path, self.destination, self.root)
        with closing(sqlite3.connect(self.destination)) as conn, conn:
            self.assertEqual(conn.execute('SELECT body FROM agent_hub_messages').fetchone()[0], 'new')

if __name__ == '__main__':
    unittest.main()
