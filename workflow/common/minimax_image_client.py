"""MiniMax H3 이미지 CLI와 MCP의 공용 입력 변환."""
from generators.minimax_h3_image.sampling import SAMPLERS, DEFAULT_SAMPLER
from workflow.common.management_commands import GENERATION_COMMAND_NAME
import base64
from pathlib import Path
import re


def building_guides():
    from workflow.domains.image.building_prompt import BUILDING_STRUCTURE_RECORDS
    return list(BUILDING_STRUCTURE_RECORDS.values())


def encode_reference(path):
    if path.stat().st_size > 3_000_000:
        raise ValueError('참조 이미지 크기 제한 초과')
    return base64.b64encode(path.read_bytes()).decode('ascii')


def prepare_image_request(payload, guide=None, expected=None):
    if not isinstance(payload, dict):
        raise ValueError('이미지 요청은 JSON 객체여야 합니다.')
    request = dict(payload)
    if guide is not None:
        from workflow.domains.image.building_prompt import BUILDING_STRUCTURE_RECORDS, BUILDING_STRUCTURE_ROOT
        if not isinstance(guide, str) or guide not in BUILDING_STRUCTURE_RECORDS:
            raise ValueError('등록되지 않은 건물 가이드입니다.')
        images = request.get('images', [])
        if not isinstance(images, list) or len(images) > 1:
            raise ValueError('건물 가이드 외 참조는 최대 1장입니다.')
        request['images'] = [encode_reference(BUILDING_STRUCTURE_ROOT / (guide + '.png')), *images]
    if expected is not None:
        if 'expected_prompt_sha256' in request and request['expected_prompt_sha256'] != expected:
            raise ValueError('프롬프트 확인값이 서로 다릅니다.')
        request['expected_prompt_sha256'] = expected
    if 'expected_prompt_sha256' in request:
        digest = request['expected_prompt_sha256']
        if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('프롬프트 확인값 오류')
    return request


def add_image_arguments(parser, operation):
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--payload-file', type=Path, help='preview와 generate 공용 JSON 요청')
    source.add_argument('--prompt')
    source.add_argument('--prompt-file', type=Path, help='UTF-8 프롬프트 파일')
    parser.add_argument('--building-guide', help='첫 참조로 적용할 건물 가이드 ID (building-guides 목록)')
    parser.add_argument('--width', type=int)
    parser.add_argument('--height', type=int)
    parser.add_argument('--steps', type=int, choices=(6,))
    parser.add_argument('--seed', type=int)
    parser.add_argument('--sampler', choices=SAMPLERS)
    parser.add_argument('--reference', type=Path, action='append', help='PNG 장당 3MB, 가이드 포함 최대 2장')
    if operation == GENERATION_COMMAND_NAME:
        parser.add_argument('--expected-prompt-sha256', help='preview 결과의 prompt_sha256')


def image_cli_request(args):
    defaults = dict(width=1024, height=1024, steps=6, seed=251204, sampler=DEFAULT_SAMPLER)
    if args.payload_file:
        from workflow.common.management_gateway import parse_management_request_json
        if args.reference or args.tag or any(getattr(args, key) is not None for key in defaults):
            raise ValueError('--payload-file 사용 시 참조와 생성 설정은 JSON에 지정하세요.')
        request = parse_management_request_json(args.payload_file.read_text(encoding='utf-8'))
    else:
        paths = args.reference or []
        if len(paths) + int(args.building_guide is not None) > 2:
            raise ValueError('참조 이미지는 최대 2장입니다.')
        request = {key: default if getattr(args, key) is None else getattr(args, key)
                   for key, default in defaults.items()}
        request.update(action=GENERATION_COMMAND_NAME, images=[encode_reference(path) for path in paths],
                       prompt=args.prompt if args.prompt is not None else args.prompt_file.read_text(encoding='utf-8'))
        if args.tag:
            request['tag'] = args.tag
    return prepare_image_request(request, args.building_guide, getattr(args, 'expected_prompt_sha256', None))
