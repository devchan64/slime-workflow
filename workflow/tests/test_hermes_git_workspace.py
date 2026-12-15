import subprocess
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from workflow.domains.hermes_agent.git_workspace import commit_and_push, inspect, remote_identity, snapshot_status
from workflow.domains.hermes_agent.git_workspace_bridge import serve_git_connections, authorize_question_selection


def git(path, *args):
    return subprocess.run(['git', '-C', str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


class GitWorkspaceTest(unittest.TestCase):
    def test_status_and_question_answer_work_through_git_bridge(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); repo=root/'repo'; repo.mkdir(); jobs=root/'jobs'; jobs.mkdir()
            git(repo,'init','-q','-b','main'); git(repo,'config','user.name','Test'); git(repo,'config','user.email','test@example.invalid')
            (repo/'a').write_text('old'); git(repo,'add','a'); git(repo,'commit','-qm','initial'); (repo/'a').write_text('new')
            remote=root/'remote.git'; subprocess.run(['git','init','--bare','-q',str(remote)],check=True); git(repo,'remote','add','origin',str(remote))
            old=jobs/'2026-12-15_11-36-39-303e02e9'; old.mkdir(); job=jobs/'current'; job.mkdir()
            session='a'*32; title='slime-workflow에서 커밋하고 푸시할 파일 범위'; answer='slime-workflow의 수정 파일 1개 전부'
            (old/'request.json').write_text(json.dumps({'prompt':'커밋 푸시','context':{'session_id':session}}))
            (old/'status.json').write_text(json.dumps({'status':'completed'}))
            form={'questions':[{'title':title,'options':[answer]}]}
            (old/'hermes-events.jsonl').write_text(json.dumps({'type':'result','text':'HERMES_QUESTION_FORM\n'+json.dumps(form,ensure_ascii=False)+'\nEND_HERMES_QUESTION_FORM'},ensure_ascii=False)+'\n')
            def call_bridge(jobdir,prompt,request,context=None):
                path=jobdir/'socket'; listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); listener.bind(str(path)); listener.listen()
                threading.Thread(target=serve_git_connections,args=(listener,repo,False,prompt,jobdir,context),daemon=True).start()
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                    client.connect(str(path)); client.sendall(request+b'\n'); result=json.loads(client.makefile('rb').readline())
                listener.close()
                return result
            status=call_bridge(old,'커밋 푸시',b'status')
            self.assertEqual(len(status['repositories']),1)
            self.assertTrue((old/'git-status-snapshot.json').is_file())
            prompt=f'질문 작업 {old.name}에 대한 답변:\n1. {title}\n답변: {answer}'
            request={'repository':'slime-workflow','paths':['a'],'message':'chosen','branch':'main','remote':'origin','head':git(repo,'rev-parse','HEAD'),'push':True}
            result=call_bridge(job,prompt,b'execute '+json.dumps(request).encode(),{'session_id':session})
            self.assertTrue(result['pushed'])
            self.assertEqual(git(remote,'rev-parse','refs/heads/main'),result['commit'])

    def test_question_all_selection_is_bound_to_snapshot_and_same_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); repo=root/'repo'; repo.mkdir()
            git(repo,'init','-q','-b','main'); git(repo,'config','user.name','Test'); git(repo,'config','user.email','test@example.invalid')
            remote=root/'remote.git'; subprocess.run(['git','init','--bare','-q',str(remote)],check=True)
            git(repo,'remote','add','origin',str(remote))
            (repo/'a').write_text('old'); (repo/'b').write_text('old'); git(repo,'add','a','b'); git(repo,'commit','-qm','initial')
            (repo/'a').write_text('new-a'); (repo/'b').write_text('new-b')
            snapshot=snapshot_status(repo,False,inspect(repo,False)); head=git(repo,'rev-parse','HEAD')
            jobs=root/'jobs'; jobs.mkdir(); old=jobs/'2026-12-15_11-36-39-303e02e9'; old.mkdir(); job=jobs/'current'; job.mkdir()
            session='a'*32; title='slime-workflow에서 커밋하고 푸시할 파일 범위'; answer='slime-workflow의 수정 파일 2개 전부'
            (old/'request.json').write_text(json.dumps({'prompt':'커밋 푸시','context':{'session_id':session}}))
            (old/'status.json').write_text(json.dumps({'status':'completed'}))
            form={'questions':[{'title':title,'options':[answer]}]}
            text='HERMES_QUESTION_FORM\n'+json.dumps(form,ensure_ascii=False)+'\nEND_HERMES_QUESTION_FORM'
            (old/'hermes-events.jsonl').write_text(json.dumps({'type':'result','text':text},ensure_ascii=False)+'\n')
            (old/'git-status-snapshot.json').write_text(json.dumps(snapshot))
            prompt=f'질문 작업 {old.name}에 대한 답변:\n1. {title}\n답변: {answer}'
            request={'repository':'slime-workflow','paths':['a','b'],'message':'changes','branch':'main','remote':'origin','head':head,'push':True}
            frozen=authorize_question_selection(repo,False,prompt,{'session_id':session},job,request)
            self.assertEqual(frozen,snapshot['slime-workflow'])
            (repo/'a').write_text('modified after selection')
            with self.assertRaisesRegex(ValueError,'변경|바뀌'):
                authorize_question_selection(repo,False,prompt,{'session_id':session},job,request)
            with self.assertRaises(ValueError):
                authorize_question_selection(repo,False,prompt,{'session_id':'b'*32},job,request)
            (repo/'a').write_text('new-a')
            (repo/'b').write_text('old'); (repo/'c').write_text('new-c')
            with self.assertRaisesRegex(ValueError,'변경|바뀌'):
                authorize_question_selection(repo,False,prompt,{'session_id':session},job,request)
            (repo/'c').unlink(); (repo/'b').write_text('new-b')
            (old/'git-status-snapshot.json').unlink()
            with self.assertRaisesRegex(ValueError,'고정된 파일 목록이 없습니다'):
                authorize_question_selection(repo,False,prompt,{'session_id':session},job,request)
            (old/'git-status-snapshot.json').write_text(json.dumps(snapshot))
            request['paths']=['a']
            with self.assertRaises(ValueError):
                authorize_question_selection(repo,False,prompt,{'session_id':session},job,request)
            request['paths']=['a','b']
            frozen=authorize_question_selection(repo,False,prompt,{'session_id':session},job,request)
            result=commit_and_push(repo,False,request,expected_snapshot=frozen)
            self.assertTrue(result['pushed'])
            self.assertEqual(git(remote,'rev-parse','refs/heads/main'),result['commit'])

    def test_user_named_file_is_committed_through_bridge(self):
        with tempfile.TemporaryDirectory() as directory:
            repo=Path(directory)/'repo'; repo.mkdir()
            git(repo,'init','-q','-b','main'); git(repo,'config','user.name','Test'); git(repo,'config','user.email','test@example.invalid')
            (repo/'a').write_text('old'); git(repo,'add','a'); git(repo,'commit','-qm','initial'); (repo/'a').write_text('new')
            request={'repository':'slime-workflow','paths':['a'],'message':'change a','branch':'main','remote':'origin','head':git(repo,'rev-parse','HEAD'),'push':False}
            listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); listener.bind(str(Path(directory)/'sock')); listener.listen()
            threading.Thread(target=serve_git_connections,args=(listener,repo,False,'slime-workflow 저장소 a 파일을 커밋해줘',Path(directory)),daemon=True).start()
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                client.connect(str(Path(directory)/'sock')); client.sendall(b'execute '+json.dumps(request).encode()+b'\n')
                result=json.loads(client.makefile('rb').readline())
            self.assertEqual(result['commit'],git(repo,'rev-parse','HEAD'))
            self.assertEqual(result['push_status'],'not_requested')
            listener.close()

    def test_followup_uses_only_previous_user_named_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            repo=Path(directory)/'repo'; repo.mkdir()
            git(repo,'init','-q','-b','main'); git(repo,'config','user.name','Test'); git(repo,'config','user.email','test@example.invalid')
            (repo/'a').write_text('old'); git(repo,'add','a'); git(repo,'commit','-qm','initial'); (repo/'a').write_text('new')
            request={'repository':'slime-workflow','paths':['a'],'message':'change a','branch':'main','remote':'origin','head':git(repo,'rev-parse','HEAD'),'push':False}
            listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); listener.bind(str(Path(directory)/'sock')); listener.listen()
            context={'messages':[{'role':'user','content':'slime-workflow 저장소의 a 파일을 수정해줘'}]}
            threading.Thread(target=serve_git_connections,args=(listener,repo,False,'수정을 커밋해줘',Path(directory),context),daemon=True).start()
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                client.connect(str(Path(directory)/'sock')); client.sendall(b'execute '+json.dumps(request).encode()+b'\n')
                result=json.loads(client.makefile('rb').readline())
            self.assertEqual(result['commit'],git(repo,'rev-parse','HEAD'))
            listener.close()

    def test_bridge_rejects_execute_without_user_authored_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'socket'
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(str(path)); listener.listen()
            thread = threading.Thread(target=serve_git_connections, args=(listener, Path(directory), False, '상태만 확인해줘', Path(directory)), daemon=True)
            thread.start()
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.connect(str(path)); client.sendall(b'execute {}\n')
                result = json.loads(client.makefile('rb').readline())
            self.assertIn('error', result)
            listener.close()

    def test_commit_push_preserves_other_staged_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'root'; root.mkdir()
            repo = root / 'slime-workflow'; repo.mkdir()
            remote = Path(directory) / 'remote.git'
            subprocess.run(['git', 'init', '--bare', '-q', str(remote)], check=True)
            git(repo, 'init', '-q', '-b', 'main')
            git(repo, 'config', 'user.name', 'Test')
            git(repo, 'config', 'user.email', 'test@example.invalid')
            (repo/'chosen').write_text('before')
            (repo/'other').write_text('before')
            git(repo, 'add', 'chosen', 'other'); git(repo, 'commit', '-qm', 'initial')
            git(repo, 'remote', 'add', 'origin', str(remote))
            git(repo, 'push', '-qu', 'origin', 'main')
            (repo/'chosen').write_text('after')
            (repo/'new-file').write_text('new content')
            (repo/'other').write_text('staged')
            git(repo, 'add', 'other')
            head = git(repo, 'rev-parse', 'HEAD')
            row = inspect(root, True)[0]
            self.assertEqual((row['repository'], row['branch']), ('slime-workflow', 'main'))
            request = {'repository':'slime-workflow', 'paths':['chosen', 'new-file'], 'message':'chosen only', 'branch':'main', 'remote':'origin', 'head':head, 'push':True}
            result = commit_and_push(root, True, request)
            self.assertTrue(result['pushed'])
            self.assertEqual(git(repo, 'diff', '--cached', '--name-only'), 'other')
            self.assertEqual(git(repo, 'show', '--format=', '--name-only', 'HEAD').splitlines(), ['chosen', 'new-file'])
            self.assertEqual(git(remote, 'rev-parse', 'refs/heads/main'), result['commit'])
            with self.assertRaises(ValueError):
                commit_and_push(root, True, request)

    def test_commit_failure_restores_untracked_file(self):
        with tempfile.TemporaryDirectory() as directory:
            repo=Path(directory); git(repo,'init','-q','-b','main')
            git(repo,'config','user.name','Test'); git(repo,'config','user.email','test@example.invalid')
            (repo/'a').write_text('a'); git(repo,'add','a'); git(repo,'commit','-qm','initial')
            (repo/'new').write_text('new')
            git(repo,'config','user.name',''); git(repo,'config','user.email','')
            request={'repository':'slime-workflow','paths':['new'],'message':'m','branch':'main','remote':'origin','head':git(repo,'rev-parse','HEAD'),'push':False}
            with self.assertRaises(ValueError): commit_and_push(repo, False, request)
            self.assertEqual(git(repo,'status','--porcelain','--','new'),'?? new')

    def test_staged_target_and_pathspec_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            repo=Path(directory); git(repo,'init','-q','-b','main')
            git(repo,'config','user.name','Test'); git(repo,'config','user.email','test@example.invalid')
            (repo/'a').write_text('a'); git(repo,'add','a'); git(repo,'commit','-qm','initial')
            (repo/'a').write_text('b'); git(repo,'add','a')
            request={'repository':'slime-workflow','paths':['a'],'message':'m','branch':'main','remote':'origin','head':git(repo,'rev-parse','HEAD'),'push':False}
            with self.assertRaises(ValueError): commit_and_push(repo, False, request)
            request['paths']=[':(glob)**']
            with self.assertRaises(ValueError): commit_and_push(repo, False, request)
            self.assertEqual(git(repo,'diff','--cached','--name-only'),'a')

    def test_remote_identity_omits_userinfo_and_query(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            git(repo, 'init', '-q')
            git(repo, 'remote', 'add', 'origin', 'https://user:secret@example.invalid/team/repo.git?token=secret')
            self.assertEqual(remote_identity(repo, 'origin'), {'name':'origin', 'destination':'example.invalid/team/repo.git'})
