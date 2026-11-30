"""Fixed no-argument client for the current user-authorized writer edit."""
import json
import socket
import sys

if __name__ == '__main__':
    try:
        if len(sys.argv) != 1:
            raise ValueError('인자를 허용하지 않습니다.')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(30)
            client.connect('/control/writer-edit.sock')
            client.sendall(b'submit\n')
            data = b''
            while b'\n' not in data and len(data) <= 4096:
                chunk = client.recv(4097 - len(data))
                if not chunk:
                    break
                data += chunk
        if not data.endswith(b'\n') or len(data) > 4096:
            raise ValueError('응답 오류')
        result = json.loads(data)
        if isinstance(result, dict) and result.get('error') == '상주 모델의 GPU 양도 절차가 필요합니다. 작가 제안을 검토하세요.':
            raise ValueError(result['error'])
        if not isinstance(result, dict) or 'error' in result:
            raise ValueError('접수 결과를 확인할 수 없습니다. 이력을 확인하세요.')
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, TypeError) as error:
        sys.exit('작가 접수 실패: ' + str(error))
