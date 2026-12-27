# 공용 엑스트라 베이스라인

문서 버전: main

[가람편 실명 전용 원화](npc-main.md#가람편-실명-전용-원화)는 다른 배역에 배정하지 않는다.

[유형·용도별 목록](character-story/extras-main.md) · [명명과 재사용 정책](character-story/README.md) · [EP03 제작 이력](character-story/garam/ep03-survivors/README.md)

인물별 전용 원화는 [등급별 목록](README.md#실명-인물과-엑스트라)에서 확인한다. 아래 유형별 폴더는 실명 단역과 엑스트라 등에 배정할 공용 외형을 관리한다. 외형마다 하위 폴더 하나에 채택본과 검수본, 각 제작 기록을 함께 둔다. 채택 파일은 해당 폴더의 `manifest.yaml`에서 확인한다.

| 유형 | 원본 폴더 | 외형 수 |
|---|---|---:|
| [주민](character-story/extras-main.md#주민) | [npc-extras-villager/](npc-extras-villager/) | 12 |
| [여행자](character-story/extras-main.md#여행자) | [npc-extras-traveler/](npc-extras-traveler/) | 4 |
| [운송인](character-story/extras-main.md#운송인) | [npc-extras-carrier/](npc-extras-carrier/) | 6 |
| [일꾼](character-story/extras-main.md#일꾼) | [npc-extras-worker/](npc-extras-worker/) | 11 |
| [담당자](character-story/extras-main.md#담당자) | [npc-extras-staff/](npc-extras-staff/) | 19 |
| [경비](character-story/extras-main.md#경비) | [npc-extras-guard/](npc-extras-guard/) | 4 |
| [무장조](character-story/extras-main.md#무장조) | [npc-extras-fighter/](npc-extras-fighter/) | 2 |
| 합계 | | 58 |

[지역 복색 통합표](character-story/extras-regional-main.md)에서 통합한 100종의 현재 대표본과 제작 이력으로만 보존한 1종을 확인한다. 이전 원화는 집계에서 제외한다. 역할 원화 2종은 별도다.

유형은 [공용 목록](character-story/extras-main.md)의 분류를 따른다. 이전 검수본의 생성 입력 경로는 당시 기록이며 외형 ID와 해시로 현재 원본을 대조한다.

혜진·혜원·경수·준기·상철의 원본은 [등급별 인물 폴더](README.md#실명-인물과-엑스트라)에 있다. [제3부 제작 기록](character-story/garam/ep03-survivors/README.md)은 당시 번호를 유지한다.

[실명 단역 16명의 공통 원화 배정표](npc-minor-main.md#공통-원화)에서 장면별 배정을 확인한다. 이든의 공용 범위는 4방향 전신에 한정한다.

EP03에서 이관한 외형은 기존 폴더명과 참조 ID를 유지한다. 예를 들어 [통합 전 운송인](npc-extras-carrier/carrier-four-directions/manifest.yaml)은 `baseline/npc-extras-carrier/carrier-four-directions/`에 있다. 드렌 전용 [황토색 허리띠 남성](character-story/garam/ep03-survivors/ochre-sash-man-four-directions/manifest.yaml)은 기존 장면 폴더에 남겨 둔다.

제작 기록의 `source.inputs`에서 이전 베이스라인을 가리키는 경로는 유형별 원본 경로로 이관했다. 외부 삽화는 생성 당시 경로와 해시를 유지한다. 이관 시점에 작업 트리에서 퇴역한 EP03 삽화 83개는 `slime-assets`의 `bf5c21e2^` 시점에서 원본 해시를 확인했다. 현재 삽화와 제작 당시 입력은 다를 수 있다.

동규(31번)·선재·정호·석원·선아·해령·도경·해주·태오는 [가람편 전용 목록](npc-main.md#가람편-실명-전용-원화)에서 관리한다. 원본과 검수 이력은 기존 외형 ID를 유지해 조연과 실명 단역 폴더로 옮겼다.

## 실명에서 익명으로 전환한 배역

| 장면 | 원화 | 용도 |
|---|---|---|
| SC0019 | [담당자 / 갈색 조끼 관측 담당](npc-extras-staff/brown-vest-observer-four-directions/brown-vest-observer-four-directions-main.png) · [기록](npc-extras-staff/brown-vest-observer-four-directions/manifest.yaml) | 갈대나루 짐 인수자 |
| SC0027·0028 | [담당자 / 남색 셔츠·황토색 허리띠](npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/extra-staff-navy-ochre-sash-four-directions-main.png) · [기록](npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/manifest.yaml) | 하선 목격자 |
| SC0061~0063 | [무장 해제 경비](npc-extras-guard/surrendered-guard/guard-surrender-main.png) | 투항 자세 |
| SC0107~0108 | [갈색 주머니를 든 사람](npc-extras-traveler/brown-pouch-traveler/brown-pouch-traveler-four-directions-main.png) | 인수지 정정 |
| SC0109·0111 | [녹색 목수건 수레 승객](npc-extras-staff/green-scarf-courier-four-directions/green-scarf-courier-four-directions-main.png) | 수레 기울기 확인 |
| SC0111~0112 | [갈색 조끼 운송 담당](npc-extras-carrier/brown-vest-stair-carrier-four-directions/brown-vest-stair-carrier-four-directions-main.png) | 수레 정차 |
| SC0143·0144 | [운송인 / 푸른 목수건·갈색 조끼](npc-extras-carrier/blue-scarf-carrier-four-directions/blue-scarf-carrier-four-directions-main.png) · [기록](npc-extras-carrier/blue-scarf-carrier-four-directions/manifest.yaml) | 운송 거절 증인 |
| SC0192·0193 | [담당자 / 자주 조끼·검정 치마](npc-extras-staff/salt-returns-clerk-four-directions/salt-returns-clerk-four-directions-main.png) · [기록](npc-extras-staff/salt-returns-clerk-four-directions/manifest.yaml) | 문서 전달자 |
| SC0310·0311 | [운송인 / 회색 콧수염·붉은 상의](npc-extras-carrier/extra-carrier-gray-mustache-four-directions/extra-carrier-gray-mustache-four-directions-main.png) · [기록](npc-extras-carrier/extra-carrier-gray-mustache-four-directions/manifest.yaml) | 빗을 찾는 운송인 |
| SC0160·0161 | [주민 / 갈색 모자·회색 수염](npc-extras-villager/cap-resident-four-directions/cap-resident-four-directions-main.png) · [기록](npc-extras-villager/cap-resident-four-directions/manifest.yaml) | 주민 몫 첫 수령 담당 |
| SC0160·0162 | [담당자 / 남색 셔츠·황토색 허리띠](npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/extra-staff-navy-ochre-sash-four-directions-main.png) · [기록](npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/manifest.yaml) | 귀환대 식량 담당 |
| SC0200·0201 | [담당자 / 녹색 목수건 연락인](npc-extras-staff/green-scarf-courier-four-directions/green-scarf-courier-four-directions-main.png) · [기록](npc-extras-staff/green-scarf-courier-four-directions/manifest.yaml) | 첫 접점 연락인 |
| SC0299·0303 | [은색 갑옷·붉은 망토 호위](npc-extras-guard/silver-armor-red-cape-four-directions/silver-armor-red-cape-four-directions-main.png) · [기록](npc-extras-guard/silver-armor-red-cape-four-directions/manifest.yaml) | 신병 인수와 구금 문의 |
| SC0362·0369 | [갈색 망토 전달자](npc-extras-staff/brown-cloak-messenger-four-directions/brown-cloak-messenger-four-directions-main.png) · [기록](npc-extras-staff/brown-cloak-messenger-four-directions/manifest.yaml) | 인계 조건 전달 |
| SC0194 | [황토 조끼 갈대 대표](npc-extras-staff/ochre-vest-representative-four-directions/ochre-vest-representative-four-directions-main.png) · [기록](npc-extras-staff/ochre-vest-representative-four-directions/manifest.yaml) | 손실 기록 대조와 보고 요청 |
| SC0350·0351 | [갈색 조끼 운송 담당](npc-extras-carrier/brown-vest-stair-carrier-four-directions/brown-vest-stair-carrier-four-directions-main.png) · [기록](npc-extras-carrier/brown-vest-stair-carrier-four-directions/manifest.yaml) | 계단 사용 종료일 안내 |
| SC0350·0351 | [일꾼 / 콧수염·앞치마](npc-extras-worker/grain-store-worker-four-directions/grain-store-worker-four-directions-main.png) · [기록](npc-extras-worker/grain-store-worker-four-directions/manifest.yaml) | 계단 사용 첫날 안내 |
| SC0107·0108 | [담당자 / 가르마·갈색 곱슬머리](npc-extras-staff/tower-clerk-four-directions/tower-clerk-four-directions-main.png) · [기록](npc-extras-staff/tower-clerk-four-directions/manifest.yaml) | 결계탑 인계 담당 |
| SC0127·0128 | [일꾼 / 콧수염·앞치마](npc-extras-worker/grain-store-worker-four-directions/grain-store-worker-four-directions-main.png) · [기록](npc-extras-worker/grain-store-worker-four-directions/manifest.yaml) | 곡온벌 창고 작업자 |
| SC0310·0311 | [무장조 / 오른쪽 어깨 뒤 화살통](npc-extras-fighter/extra-fighter-right-quiver-four-directions/extra-fighter-right-quiver-four-directions-main.png) · [기록](npc-extras-fighter/extra-fighter-right-quiver-four-directions/manifest.yaml) | 사냥꾼 |
| SC0346·0347·0357 | [녹색 목수건 연락인](npc-extras-staff/green-scarf-courier-four-directions/green-scarf-courier-four-directions-main.png) · [기록](npc-extras-staff/green-scarf-courier-four-directions/manifest.yaml) | 회색고개 지시와 별도 현장 제안서 전달 |
| SC0258·0260 | [청회색 셔츠 담당](npc-extras-staff/blue-apron-return-clerk-four-directions/blue-apron-return-clerk-four-directions-main.png) · [기록](npc-extras-staff/blue-apron-return-clerk-four-directions/manifest.yaml) | 수문 연락과 귀환 확인 분담 |
| SC0336·0338·0339 | [일꾼 / 콧수염·앞치마](npc-extras-worker/grain-store-worker-four-directions/grain-store-worker-four-directions-main.png) · [기록](npc-extras-worker/grain-store-worker-four-directions/manifest.yaml) | 출입 기록 전달과 수선 점검 |
| SC0341·0343 | [경비 / 남색 누비 조끼](npc-extras-guard/quilted-escort-four-directions/quilted-escort-four-directions-main.png) · [기록](npc-extras-guard/quilted-escort-four-directions/manifest.yaml) | 사벨을 인계하는 호위와 인수하는 경비 |
| SC0131·0132 | [갈색 수염 방앗간 정비공](npc-extras-worker/porter-four-directions/porter-four-directions-main.png) · [기록](npc-extras-worker/porter-four-directions/manifest.yaml) | 마모 점검과 시험 가동 |
| SC0086·0099 | [흰 머릿수건 주민](npc-extras-villager/white-kerchief-dishes-four-directions/white-kerchief-dishes-four-directions-main.png) · [기록](npc-extras-villager/white-kerchief-dishes-four-directions/manifest.yaml) | 그릇 운반과 입주 통행로 확보 |
| SC0346·0353 | [교차 끈 작업자](npc-extras-worker/cross-strap-loader-four-directions/cross-strap-loader-four-directions-main.png) · [기록](npc-extras-worker/cross-strap-loader-four-directions/manifest.yaml) | 적재지 작업자와 지시를 기다리는 짐꾼 |
| SC0376·0379·0385 | [갈색 조끼 관측 담당](npc-extras-staff/brown-vest-observer-four-directions/brown-vest-observer-four-directions-main.png) · [기록](npc-extras-staff/brown-vest-observer-four-directions/manifest.yaml) | 길목 신호수와 높은 관측터의 관측 담당 |
| SC0400·0401·0405·0406 | [갈색 납작모자 담당](npc-extras-staff/flat-cap-clerk-four-directions/flat-cap-clerk-four-directions-main.png) · [기록](npc-extras-staff/flat-cap-clerk-four-directions/manifest.yaml) | 외곽 인수·인원 확인·짐 보관 분담 |

SC0160의 배분 담당과 두 인계점의 수령인, SC0200의 연락인과 SC0201의 대표는 각각 다른 배역이다. 같은 공용 원화로 동일인을 추정하지 않는다. SC0299와 SC0303은 호위와 문의 담당으로 나눈다. SC0362와 SC0369의 전달자도 서로 다른 사람이다. SC0258과 SC0260은 연락을 주고받는 두 사람이다. SC0357의 현장 연락인도 SC0346·0347의 연락인과 별개다.
