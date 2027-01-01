"""Three.js 검수 재질의 전체 GLSL을 브라우저 없이 EGL에서 컴파일하고 링크한다."""

import json
from pathlib import Path
import subprocess

import moderngl

SOURCE_SCRIPT = Path(__file__).with_name("modeling_review_shader_sources.mjs")
NODE = "node"
BACKEND = "egl"
VERTEX = "vertex"
FRAGMENT = "fragment"
IRIS_UNIFORM = "studioIrisMap"
SKINNING = "skinning"
MORPH = "morphTargets"


def check_programs():
    """실제 사용 중인 Three.js가 생성한 네 조합 중 하나라도 빠지면 실패한다."""
    variants = json.loads(subprocess.check_output([NODE, str(SOURCE_SCRIPT)]))
    required = {(skin, morph) for skin in (True, False) for morph in (True, False)}
    context = moderngl.create_standalone_context(backend=BACKEND)
    try:
        for variant in variants:
            combination = variant[SKINNING], variant[MORPH]
            program = context.program(
                vertex_shader=variant[VERTEX], fragment_shader=variant[FRAGMENT]
            )
            try:
                if IRIS_UNIFORM not in program:
                    raise RuntimeError("홍채 셰이더가 조립되지 않았습니다.")
                required.remove(combination)
                print(f"스키닝 {combination[0]}, 표정 변형 {combination[1]} 링크 통과")
            finally:
                program.release()
        if required:
            raise RuntimeError(f"검수 재질 조합 누락 {required}")
    finally:
        context.release()


if __name__ == "__main__":
    check_programs()
