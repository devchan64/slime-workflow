"""FLUX 이미지 서비스 프로필의 의존성 없는 공용 정의."""
FLUX_IMAGE_PROFILE_RECORDS = {
    'flux-image': ('일반 이미지', '입력한 내용과 참조 이미지로 이미지를 생성합니다.', 768, 768, 0),
    'flux-character': ('캐릭터', '캐릭터 외형과 자세를 설명하세요. 첫 참조로 신체 비율 기준을 선택할 수 있습니다.', 768, 1152, 0),
    'flux-mannequin': ('마네킨', '마네킨 제작 단계와 참조를 선택하고 필요한 변경을 입력하세요.', 768, 1152, 1),
    'flux-billboard': ('빌보드 가이드', '첫 참조에 점유 가이드를 선택하세요.', 768, 768, 1),
    'flux-prop': ('소품', '소품의 용도와 재질을 설명하세요.', 768, 768, 0),
    'flux-vegetation': ('식생', '식물의 종류와 형태를 설명하세요.', 768, 768, 0),
    'flux-building': ('건물', '첫 참조에 건물 배치 가이드를 선택하고 용도와 재질을 설명하세요.', 768, 768, 1),
    'flux-seamless': ('심리스 타일', '전역 주기 어텐션과 순환 VAE로 생성하고 3×3으로 확인합니다. 새 작업은 512×512 무참조만 지원합니다.', 512, 512, 0),
}


ARCHIVED_FLUX_SERVICES = frozenset((*FLUX_IMAGE_PROFILE_RECORDS, 'flux-expression'))
FLUX_RETIREMENT_MESSAGE = 'FLUX 이미지 생성기는 폐기되었습니다. 기존 이력은 조회할 수 있습니다. 새 작업은 MiniMax H3 생성기를 이용하세요.'


def reject_archived_flux_execution():
    raise ValueError(FLUX_RETIREMENT_MESSAGE)
