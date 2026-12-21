"""검수 게임의 고정된 로컬 경로로만 전투 진단을 요청한다."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re


def read_local_combat_review(current_review_payload):
    current_account_name = current_review_payload.get('account')
    if (set(current_review_payload) != {'account'} or not isinstance(current_account_name, str)
            or not re.fullmatch('test0[0-9]', current_account_name)):
        raise ValueError('검수 계정 test00~test09 중 하나를 선택하세요.')
    current_secret_file = os.environ.get('SLIME_GAME_CONTENT_SECRET_FILE')
    if not current_secret_file or os.environ.get('SLIME_GAME_CONTENT_ORIGIN', '').rstrip('/') not in (
            'http://127.0.0.1:18083', 'http://localhost:18083'):
        raise ValueError('로컬 콘텐츠 API 연결 설정을 확인하세요.')
    local_game_connection = HTTPConnection('127.0.0.1', 18080, timeout=5)
    try:
        local_service_secret = Path(current_secret_file).read_text().strip()
        if not local_service_secret or any(character.isspace() for character in local_service_secret):
            raise ValueError('검수 서비스 인증 설정을 확인하세요.')
        local_game_connection.request('GET', '/internal/v1/local/combat-review/' + current_account_name,
                                      headers={'Authorization': 'Bearer ' + local_service_secret})
        local_game_response = local_game_connection.getresponse()
        if local_game_response.status == 404:
            raise ValueError('검수 캐릭터가 없거나 로컬 검수 기능이 꺼져 있습니다.')
        if local_game_response.status != 200:
            raise ValueError('검수 게임의 인증과 서버 상태를 확인하세요.')
        return json.loads(local_game_response.read(262144))
    except (OSError, json.JSONDecodeError):
        raise ValueError('로컬 검수 게임에 연결할 수 없습니다.') from None
    finally:
        local_game_connection.close()
