"""표준 제작 순서와 단계별로 사용할 수 있는 MCP 명령. 진행 상태를 추정하거나 실행하지 않는다."""

from . import contract as studio


def production_stages() -> list[dict]:
    """조회와 저장을 나눈다. 명령이 없는 공정은 외부에서 검증한 결과가 필요하다."""
    return [
        dict(stage="registration", label="정후면 원화 왜곡 보정과 정합",
             inspect=[], write=[], requiresExternalInput=True,
             evidence="전신·얼굴별 원본 해시, 변환과 역변환, 기준점 잔차, 유효 마스크"),
        dict(stage="draft", label="깊이 등고선 초안 등록",
             inspect=[studio.READ_STUDIO_REVISION, studio.READ_STUDIO_FILE],
             write=[studio.CREATE_STUDIO_PROJECT], requiresExternalInput=True,
             evidence="외부에서 정후면을 결합한 GLB, 성분·구멍별 형상 해시, 높이와 배율 일치"),
        dict(stage="silhouette", label="외곽 다듬기",
             inspect=[studio.PREVIEW_GEOMETRY],
             write=[studio.CHECK_STUDIO_SILHOUETTE, studio.EVALUATE_STUDIO_APPEARANCE, studio.APPLY_GEOMETRY],
             requiresExternalInput=False, evidence="고정 카메라별 외곽 오차와 보호 영역 변화"),
        dict(stage="volume", label="2차안 입체 조형",
             inspect=[studio.INSPECT_SECTION_STACK, studio.INSPECT_SURFACE, studio.PREVIEW_GEOMETRY],
             write=[studio.APPLY_GEOMETRY], requiresExternalInput=False,
             evidence="연속 단면 두께, 패임과 교차, 외곽 회귀 검사"),
        dict(stage="landmarks", label="얼굴과 신체 구조선 확정",
             inspect=[studio.READ_STUDIO_FILE, studio.INSPECT_SURFACE, studio.INSPECT_FACE], write=[],
             requiresExternalInput=True, evidence="시점별 가시 구조선, 대응 표면과 미측정 영역"),
        dict(stage="detail", label="구조선 기반 세부 조형",
             inspect=[studio.PREVIEW_GEOMETRY, studio.INSPECT_SURFACE],
             write=[studio.APPLY_GEOMETRY], requiresExternalInput=False,
             evidence="구조선 오차, 주변부 보존, 자기 교차와 관절 루프 검수"),
        dict(stage="rig", label="골격과 스킨 바인딩",
             inspect=[studio.READ_STUDIO_REVISION, studio.INSPECT_MOTION],
             write=[studio.EDIT_STUDIO_MODEL], requiresExternalInput=False,
             evidence="본 계층, 가중치 합, 시험 자세의 관절 변형"),
        dict(stage="equipment", label="무기 장착",
             inspect=[studio.READ_STUDIO_REVISION], write=[studio.EDIT_STUDIO_MODEL],
             requiresExternalInput=False, evidence="양손 파지점과 무기 끝점, 원본 몸체 보존"),
        dict(stage="motion", label="모션 연결과 동작 검수",
             inspect=[studio.READ_MOTION_TRACK, studio.INSPECT_MOTION],
             write=[studio.LINK_STUDIO_MOTION, studio.EDIT_WEAPON_TRAJECTORY],
             requiresExternalInput=True, evidence="모션 작업 ID, 프레임별 파지·접지·관통과 궤적"),
    ]
