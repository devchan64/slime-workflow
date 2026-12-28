import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from workflow.common import management_gateway as gateway
from workflow.domains.game_admin import service


class AdminTests(unittest.TestCase):
    def test_reference_mode_never_writes_restart_markers(self):
        from workflow.domains.game_admin import restart
        with patch.dict('os.environ', clear=True), patch.object(restart, 'ready') as ready:
            with self.assertRaisesRegex(ValueError, 'slime.sh'):
                restart.restart('fixture')
            ready.assert_not_called()

    def test_payload_validation(self):
        invalid = [('review-status', {'account':value}) for value in ('test','test10','test0０','','test001')]
        invalid += [('review-health',dict(account='test01',hp=True)),
                    ('review-story',dict(account='test09',sceneId='CS-GARAM-SC0011',step=0)),
                    ('review-restart',dict(confirm=True)),
                    ('review-ready',dict(url='https://example.org')),
                    ('review-preset',dict(account='test09',preset='other')),
                    ('review-map',dict(account='test09',mapId='../other'))]
        for operation, payload in invalid:
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                gateway.resolve_management_command('game-admin',operation,payload)

    def test_cli_and_gui(self):
        args=['command','game-admin','review-story','--account','test01',
              '--scene-id','CS-GARAM-SC0011','--step','3']
        with patch.object(gateway,'execute_management_command',return_value={}) as call, contextlib.redirect_stdout(io.StringIO()):
            gateway.execute_gateway_cli(args)
        service_name, operation, payload = call.call_args.args[:3]
        self.assertEqual(payload,dict(account='test01',sceneId='CS-GARAM-SC0011',step=3))
        method, path = gateway.resolve_management_command(service_name,operation,payload)
        self.assertEqual(gateway.identify_management_command(path,method,payload),(service_name,operation,payload))

    def setUp(self):
        self.calls=[]
        self.record=dict(account='test01',active=False,party=False,reserved=False,battle=None,replayActive=False)
        self.login=patch.object(service,'login',return_value='sensitive-token')
        self.login.start()
        self.addCleanup(self.login.stop)
        self.http=patch.object(service,'request_local',side_effect=self.api)
        self.http.start()
        self.addCleanup(self.http.stop)

    def api(self,port,path,body,token):
        self.assertEqual(token, 'sensitive-token' if path.endswith(('review-state','review-session')) else 'game-token')
        self.calls.append((path,body))
        if path.endswith('review-state'):
            return self.record
        if path.endswith('review-session'):
            return dict(user_id='test01',access_token='game-token')
        state=dict(me=dict(version=len(self.calls),mode='FIELD',hp=2,maxHp=10),
                   map=dict(id='away'),battle=self.record['battle'])
        return state if body is None else dict(state=state)

    def test_region_review_restores_position_separately_from_story(self):
        args = dict(account='test01')
        with self.assertRaises(ValueError):
            service.player_command('review-map-restore', args, {})
        self.record.update(currentStory='trace', returnMap='stonewarm', replayActive=True)
        with self.assertRaises(ValueError):
            service.player_command('review-restore', args, {})
        with self.assertRaises(ValueError):
            service.player_command('review-preset', dict(args, preset='guard'), {})
        audit = {}
        service.player_command('review-map-restore', args, audit)
        self.assertEqual([item['path'] for item in audit['requests']], ['developer/map-restore'])

    def test_presets_and_audit(self):
        for preset,code,index in [('guard','0009',8),('pursuit','0011',2)]:
            with TemporaryDirectory() as directory, patch.object(service,'ROOT',Path(directory)):
                report=service.execute('review-preset',dict(account='test01',preset=preset))
                self.assertEqual([r['path'] for r in report['requests']],
                                 ['developer/restore-health','developer/map-move','developer/story-replay'])
                self.assertEqual([r['version'] for r in report['requests']],[3,4,5])
                self.assertEqual(self.calls[-3][1]['sceneId'],'CS-GARAM-SC'+code)
                self.assertEqual(self.calls[-3][1]['beatIndex'],index)
                history=(Path(directory)/'.local/game-admin/history.jsonl').read_text()
                self.assertNotIn('sensitive-token',history)
                self.assertNotIn('game-token',history)
                self.assertEqual(json.loads(history.splitlines()[-1]),report)
                self.calls.clear()

    def test_active_read_no_session_and_no_takeover(self):
        self.record['active']=True
        service.player_command('review-status',dict(account='test01'),{})
        with self.assertRaises(ValueError):
            service.player_command('review-heal',dict(account='test01'),{})
        self.assertTrue(all(path.endswith('review-state') for path,_ in self.calls))

    def test_flee_checks_battle_and_version(self):
        self.record['battle']=dict(id='battle1',turnId=4,version=12,status='ACTIVE')
        with self.assertRaises(ValueError):
            service.player_command('review-flee',dict(account='test01',battleId='other'),{})
        service.player_command('review-flee',dict(account='test01',battleId='battle1'),{})
        self.record['battle']['status']='PREPARING'
        service.player_command('review-flee',dict(account='test01',battleId='battle1'),{})
        request=self.calls[-3][1]
        self.assertEqual(request['expectedVersion'],12)
        self.assertEqual(request['action'],dict(type='SURRENDER',battleId='battle1',turnId=4))

    def test_failed_operation_logs_out_once(self):
        self.http.stop()
        def fail(port,path,body,token):
            if path.endswith('restore-health'):
                raise ValueError('locked')
            return self.api(port,path,body,token)
        with patch.object(service,'request_local',side_effect=fail), self.assertRaisesRegex(ValueError,'locked'):
            service.player_command('review-heal',dict(account='test01'),{})
        self.assertEqual(self.calls[-1][0],'/v1/auth/logout')
