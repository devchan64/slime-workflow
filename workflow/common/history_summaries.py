"""공용 이력에 표시할 제한된 저장 입력 요약을 읽는다."""
import json
import math
import os
import re
import stat
import secrets
from urllib.parse import urlsplit

from workflow.common.record_folders import resolve_record_folder
from workflow.common.management_transport import send_management_json_response


def validate_history_tag(tag):
    if not isinstance(tag,str) or len(tag)>80 or any(ord(c)<32 or ord(c)==127 for c in tag):
        raise ValueError('태그는 줄바꿈 없이 80자 이하여야 합니다.')
    return tag.strip()


def read_history_summary(directory, service=''):
    descriptor=os.open(directory/'request.json', os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(descriptor,'rb') as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError('입력 파일 형식 오류')
        raw=handle.read(1048577)
    if len(raw)>1048576:
        raise ValueError('입력 파일 크기 초과')
    request=json.loads(raw)
    if not isinstance(request,dict):
        raise ValueError('입력 기록 형식 오류')
    summary={}
    if 'history_tag' in request:
        summary['history_tag']=validate_history_tag(request['history_tag'])
    try:
        fd=os.open(directory/'history-tag.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode): raise ValueError('태그 파일 오류')
            metadata=json.loads(handle.read(4097))
        if isinstance(metadata,dict) and isinstance(metadata.get('tag'),str) and len(metadata['tag'])<=80:
            summary['history_tag']=metadata['tag']
    except FileNotFoundError:
        pass
    try:
        marker_fd=os.open(directory/'history-marker.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(marker_fd,'rb') as marker_handle:
            if not stat.S_ISREG(os.fstat(marker_handle.fileno()).st_mode): raise ValueError('마커 파일 오류')
            marker_record=json.loads(marker_handle.read(4097))
        if isinstance(marker_record,dict) and type(marker_record.get('marked')) is bool:
            summary['marked']=marker_record['marked']
    except FileNotFoundError:
        pass
    tag=request.get('tag')
    if isinstance(tag,str) and len(tag)<=80 and '\n' not in tag and '\r' not in tag and tag.strip():
        summary['tag']=tag.strip()
    for key in ('width','height','frames','steps','seed'):
        value=request.get(key)
        if type(value) is int and 0<=value<=4294967295:
            summary[key]=value
    for key in ('pose_include_hands','pose_include_face'):
        value=request.get(key)
        if type(value) is bool:
            summary[key]=value
    if service == 'minimax-h3-image':
        sampler = request.get('sampler', 'euler')
        if sampler in ('euler', 'lcm'):
            summary['sampler'] = sampler
    if service in ('wan21-i2v','wan21-t2v'):
        enabled=request.get('action_lora')
        variant=request.get('action_variant','fight')
        variants=('fight','attack_high','attack_low') if service=='wan21-i2v' else ('fight',)
        if type(enabled) is bool and (not enabled or variant in variants):
            summary['action_lora']=enabled
            if enabled:
                summary['action_variant']=variant
                strength=request.get('action_strength')
                if type(strength) in (int,float) and math.isfinite(strength) and 0 < strength <= 2:
                    summary['action_strength']=strength
    duration=request.get('duration_seconds')
    if type(duration) in (int,float) and math.isfinite(duration) and 0<duration<=3600:
        summary['duration_seconds']=duration
    return summary


def audio_result_available(directory,service):
    """완료된 시도의 관리 파일만 관측하며, 유효하지 않은 경로는 표시하지 않는다."""
    from workflow.domains.hermes_agent.delegation_store import read_bounded_delegation_record
    try:
        status=read_bounded_delegation_record(directory/'status.json')
        result=read_bounded_delegation_record(directory/'result.json')
        if status.get('status')!='completed' or not isinstance(result,dict):return False
        attempt=result.get('attempt')
        if not isinstance(attempt,str) or not re.fullmatch(r'[a-f0-9]{32}',attempt):return False
        attempts=directory/'attempts';attempt_dir=attempts/attempt
        filename='sound.wav' if service=='sfx-dasheng-audiogen' else 'music.wav'
        audio=attempt_dir/filename
        return not attempts.is_symlink() and not attempt_dir.is_symlink() and not audio.is_symlink() and audio.is_file() and attempt_dir.resolve().parent==attempts.resolve()
    except (OSError,ValueError,TypeError,AttributeError):return False


def video_image_attempt(directory):
    from workflow.domains.hermes_agent.delegation_store import read_bounded_delegation_record
    try:
        status_path = directory / 'status.json'
        status = read_bounded_delegation_record(status_path) if status_path.exists() else {}
        if not isinstance(status, dict) or status.get('status') == 'queued':
            return None
        if status.get('status') == 'running':
            pointer_path = directory / 'current-attempt.json'
            pointer = read_bounded_delegation_record(pointer_path)
            if not isinstance(pointer, dict) or pointer_path.stat().st_mtime_ns < status_path.stat().st_mtime_ns:
                return None
            attempt = pointer.get('id')
        else:
            result = read_bounded_delegation_record(directory / 'result.json')
            attempt = result.get('attempt') if isinstance(result, dict) else None
        if not isinstance(attempt,str) or not re.fullmatch(r'[a-f0-9]{32}',attempt):
            return None
        attempts=directory/'attempts'; attempt_dir=attempts/attempt; image=attempt_dir/'output-000.png'
        if attempts.is_symlink() or attempt_dir.is_symlink() or image.is_symlink() or not image.is_file() or attempt_dir.resolve().parent!=attempts.resolve():
            return None
        return attempt
    except (OSError,ValueError,TypeError):
        return None


def handle_history_summaries_request(handler, routes):
    if urlsplit(handler.path).path!='/management/history-summaries':
        return False
    try:
        from workflow.common.management_environment import validate_loopback_request_host
        from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
        origin=validate_loopback_request_host(handler)
        if handler.headers.get('Origin')!=origin or handler.headers.get('Content-Type','').split(';')[0]!='application/json':
            raise ValueError('동일 출처 JSON 요청이 필요합니다.')
        length=int(handler.headers.get('Content-Length','0'))
        if not 0<length<=4096:
            raise ValueError('요청 크기 오류')
        payload=json.loads(handler.rfile.read(length))
        if not isinstance(payload,dict) or set(payload)!={'service','ids'} or not isinstance(payload['service'],str) or payload['service'] not in MANAGEMENT_SERVICE_ROUTES:
            raise ValueError('생성기 요청 오류')
        ids=payload['ids']
        if not isinstance(ids,list) or len(ids)>30 or len(set(ids))!=len(ids) or any(not isinstance(id,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}',id) for id in ids):
            raise ValueError('이력 ID 목록 오류')
        route=MANAGEMENT_SERVICE_ROUTES[payload['service']]
        summaries={}
        for id in ids:
            try:
                directory=resolve_record_folder(routes,route,id)
                summaries[id]=read_history_summary(directory,payload['service'])
                if payload['service'] in {'minimax-h3-image','flux-image','flux-character','flux-mannequin','flux-billboard','flux-prop','flux-vegetation','flux-building','flux-seamless','flux-expression'}:
                    image=directory/'result.png'
                    summaries[id]['image_available']=not image.is_symlink() and image.is_file()
                elif payload['service'] in {'wan22-fun-control','wan22-vace','wan22-i2v','minimax-h3-i2v','minimax-h3-ref2va','wan21-t2v','wan21-i2v','wan22-animate2','dwpose','kimodo','qwen-image-layered'}:
                    summaries[id]['image_attempt']=video_image_attempt(directory)
                    if payload['service']=='qwen-image-layered':
                        from workflow.domains.hermes_agent.delegation_store import read_bounded_delegation_record
                        status = read_bounded_delegation_record(directory / 'status.json')
                        if isinstance(status, dict) and status.get('id', id) == id:
                            summaries[id]['layered_status'] = status.get('status')
                            attempt = summaries[id]['image_attempt']
                            if status.get('status') == 'completed' and attempt:
                                from workflow.generators.qwen_image_layered.quality import layer_quality
                                summaries[id]['quality'] = layer_quality(directory / 'attempts' / attempt)
                elif payload['service'] in {'music-heartmula','music-minimax','music-magenta','sfx-dasheng-audiogen'}:
                    summaries[id]['audio_available']=audio_result_available(directory,payload['service'])
            except (OSError,ValueError,TypeError):
                continue
        send_management_json_response(handler,200,{'summaries':summaries})
    except (ValueError,TypeError,OSError) as error:
        send_management_json_response(handler,400,{'error':str(error)})
    return True


def handle_history_tag_request(handler, routes):
    request_path=urlsplit(handler.path).path
    if request_path not in ('/management/history-tag','/management/history-marker'): return False
    try:
        from workflow.common.management_environment import validate_loopback_request_host
        from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
        if handler.headers.get('Origin') != validate_loopback_request_host(handler) or handler.headers.get('Content-Type','').split(';')[0] != 'application/json':
            raise ValueError('동일 출처 JSON 요청이 필요합니다.')
        length=int(handler.headers.get('Content-Length','0'))
        if not 0 < length <= 4096: raise ValueError('요청 크기 오류')
        data=json.loads(handler.rfile.read(length))
        if request_path == '/management/history-marker':
            if not isinstance(data,dict) or set(data)!={'service','id','marked'} or not isinstance(data['service'],str) or data['service'] not in MANAGEMENT_SERVICE_ROUTES or type(data['marked']) is not bool:
                raise ValueError('마커 요청 형식 오류')
            if not isinstance(data['id'],str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}',data['id']): raise ValueError('작업 ID 오류')
            directory=resolve_record_folder(routes,MANAGEMENT_SERVICE_ROUTES[data['service']],data['id'])
            dirfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            name='.history-marker-'+secrets.token_hex(12)+'.tmp'
            try:
                fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dirfd)
                with os.fdopen(fd,'w',encoding='utf-8') as marker_handle: json.dump({'marked':data['marked']},marker_handle)
                os.replace(name,'history-marker.json',src_dir_fd=dirfd,dst_dir_fd=dirfd)
            finally:
                try: os.unlink(name,dir_fd=dirfd)
                except FileNotFoundError: pass
                os.close(dirfd)
            send_management_json_response(handler,200,{'id':data['id'],'marked':data['marked']})
            return True
        if not isinstance(data,dict) or set(data)!={'service','id','tag'} or not isinstance(data['service'],str) or data['service'] not in MANAGEMENT_SERVICE_ROUTES:
            raise ValueError('지원하지 않는 생성기입니다.')
        if not isinstance(data['id'],str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}',data['id']): raise ValueError('작업 ID 오류')
        tag=validate_history_tag(data['tag'])
        directory=resolve_record_folder(routes,MANAGEMENT_SERVICE_ROUTES[data['service']],data['id'])
        dirfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        name='.history-tag-'+secrets.token_hex(12)+'.tmp'
        try:
            fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dirfd)
            with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump({'tag':tag},f,ensure_ascii=False)
            os.replace(name,'history-tag.json',src_dir_fd=dirfd,dst_dir_fd=dirfd)
        finally:
            try: os.unlink(name,dir_fd=dirfd)
            except FileNotFoundError: pass
            os.close(dirfd)
        send_management_json_response(handler,200,{'id':data['id'],'tag':tag})
    except (OSError,ValueError,TypeError,KeyError) as error:
        send_management_json_response(handler,400,{'error':str(error)})
    return True
