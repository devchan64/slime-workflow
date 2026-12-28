"""실제 서버에 연결하지 않고 검수 명령의 경로와 실패 시 기록을 확인한다."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow.common import management_gateway as gateway
from workflow.domains.game_admin import restart, service


class ReviewCommandContractTests(unittest.TestCase):
    def test_cli_and_gateway_accept_same_review_inputs(self):
        review_command_cases = {
            'review-status': {},
            'review-heal': {},
            'review-health': {'hp': 0},
            'review-map': {'mapId': 'meadow'},
            'review-map-restore': {},
            'review-story': {'sceneId': 'CS-GARAM-SC0009', 'step': 1},
            'review-restore': {},
            'review-flee': {'battleId': 'battle:1'},
            'review-preset': {'preset': 'guard'},
            'review-ready': {},
            'review-restart': {'confirm': 'restart-local-game'},
        }
        cli_field_options = {'sceneId': '--scene-id', 'battleId': '--battle-id', 'mapId': '--map-id'}
        self.assertEqual(set(gateway.MANAGEMENT_SERVICE_COMMANDS['game-admin']), set(review_command_cases))
        for review_command_name, expected_command_payload in review_command_cases.items():
            with self.subTest(command=review_command_name):
                if review_command_name not in ('review-ready', 'review-restart'):
                    expected_command_payload = dict(account='test00', **expected_command_payload)
                review_cli_arguments = ['command', 'game-admin', review_command_name]
                for command_field_name, command_field_value in expected_command_payload.items():
                    review_cli_arguments.extend([
                        cli_field_options.get(command_field_name, '--' + command_field_name), str(command_field_value),
                    ])
                with patch.object(gateway, 'execute_management_command', return_value={}) as mock_gateway_request:
                    with contextlib.redirect_stdout(io.StringIO()):
                        gateway.execute_gateway_cli(review_cli_arguments)
                expected_gateway_request = ('game-admin', review_command_name, expected_command_payload)
                self.assertEqual(mock_gateway_request.call_args.args[:3], expected_gateway_request)
                self.assertEqual(gateway.resolve_management_command(*expected_gateway_request),
                                 ('POST', '/game-admin/' + review_command_name))

    def test_failed_restart_is_recorded_and_releases_lock(self):
        with TemporaryDirectory() as temporary_review_directory, patch.object(service, 'ROOT', Path(temporary_review_directory)):
            with patch.object(restart, 'restart', side_effect=ValueError('검수 실패')) as mock_restart_request:
                with self.assertRaisesRegex(ValueError, '검수 실패'):
                    service.execute('review-restart', {'confirm': 'restart-local-game'})
            with patch.object(service, 'player_command', return_value={'account': 'test01'}):
                service.execute('review-status', {'account': 'test01'})
            review_log_path = Path(temporary_review_directory) / '.local/game-admin/history.jsonl'
            first_start_record, first_end_record, next_start_record, next_end_record = [
                json.loads(review_log_line) for review_log_line in review_log_path.read_text().splitlines()
            ]
            mock_restart_request.assert_called_once_with(first_start_record['id'])
            self.assertEqual(first_start_record['id'], first_end_record['id'])
            self.assertEqual(first_end_record['error'], '검수 실패')
            self.assertIn('finished', first_end_record)
            self.assertNotEqual(first_end_record['id'], next_start_record['id'])
            self.assertEqual(next_end_record['after'], {'account': 'test01'})
