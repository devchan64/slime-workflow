"""Ref2VA 전용 선택 의존성. 기본 SDPA 실행에서는 패키지를 불러오지 않는다."""
from pathlib import Path
import sys

BACKEND_FIELD = "attention_backend"
SDPA = "sdpa"
CK_INT8 = "comfy_kitchen_int8"
CK_VERSION = "0.2.42"
CK_ROOT = Path(__file__).resolve().parents[3] / ".local/minimax-h3-ref2va" / f"ck-{CK_VERSION}"
CK_PACKAGE = "comfy_kitchen"
CK_MODULE = CK_ROOT / CK_PACKAGE / "__init__.py"
CK_HIP = CK_ROOT / CK_PACKAGE / "backends/hip/_C.abi3.so"
CK_METADATA = CK_ROOT / f"{CK_PACKAGE}-{CK_VERSION}.dist-info/METADATA"


def backend_name(request):
    name = request.get(BACKEND_FIELD, SDPA)
    if name not in (SDPA, CK_INT8):
        raise ValueError("지원하지 않는 Ref2VA 어텐션입니다.")
    return name


def kitchen_installed():
    return all(path.is_file() for path in (CK_MODULE, CK_HIP, CK_METADATA))


def load_int8_attention(torch):
    """전용 GPU 작업자에서만 호출한다. HIP 미지원 시 SDPA로 자동 변경하지 않는다."""
    if not kitchen_installed() or not torch.version.hip:
        raise RuntimeError(f"Comfy Kitchen {CK_VERSION} HIP 설치를 확인하세요.")
    sys.path.insert(0, str(CK_ROOT))
    try:
        import comfy_kitchen as ck
    finally:
        sys.path.remove(str(CK_ROOT))
    if Path(ck.__file__).resolve() != CK_MODULE.resolve() or not ck.int8_attention_is_available():
        raise RuntimeError("지정된 Comfy Kitchen INT8 어텐션 커널을 사용할 수 없습니다.")
    return ck.int8_attention
