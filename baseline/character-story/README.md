# 캐릭터 스토리 배역과 장면별 원화 배정

문서 버전: main

[공통 원화 관리 기준](../npc-catalog/README.md)에서 실명 단역과 익명 엑스트라의 구분, 원화 선택, 명명과 이력 관리 방법을 확인한다.

가람편의 서사 등급은 `slime-lore/world/character-story/garam/cast/character-roles-main.md`의 조연과 실명 단역 명단에서 확인한다. [가람편 실명 전용 원화](../npc-main.md#가람편-실명-전용-원화)는 해당 인물에게만 배정한다.

## 실명 필요성과 배역 교체 검토

1. 발행 대본과 편집 등록판에서 당사자의 경험·선택·약속·관계·신체 특징이 다음 행동이나 대사의 근거인지 확인한다. 빈센트의 수주와 미지급 고백, 토마의 신발과 발자국처럼 당사자 교체로 의미가 사라지는 경우 실명 단역으로 분류한다.
2. 실제 재등장과 재등장의 필요성을 구분한다. 인수표·전언·근무 인계로 다른 사람이 같은 일을 맡아도 사건과 감정선이 유지되면 익명 엑스트라를 권한다. 교체 지점과 전달할 정보·권한을 적는다. 단순한 화면 전환이나 한 대화의 연속성만으로 고정 배역으로 올리지 않는다.
3. 단계 ID와 분기, 직접 접촉과 간접 언급, 대역 교체의 결과와 재사용이 필요한 마지막 지점을 기록한다. 원화 유형과 노출 기간은 별도 정보다. 검수 제안은 사용자 채택 뒤에만 반영한다.

## 연속 등장과 재등장

**장면별 배역이 같은 이름으로 매핑된 경우에만 동일인으로 집계한다.** 익명 배역의 연속성은 채택된 고유번호와 대본으로 확인한다. 직책·화자 번호·행동·외형·공용 원화가 같아도 실명 인물의 등장이나 동행 근거로 쓰지 않는다.

익명 배역을 정할 때는 같은 거점에서 업무를 이어 갈 수 있으면 기존 인물을 우선한다. 재회 장면에는 앞서 맡은 일이나 약속을 남겨 같은 사람임을 알 수 있게 한다. 서로 대화하거나 인계하는 두 당사자, 교대가 명시된 배역은 구분한다. 흰마루 보호 지점의 연락담당73은 SC0177과 SC0185에서 같은 사람이다.

**한 번의 만남이 끝난 뒤 같은 인물이 다시 직접 등장하면 재등장이다.** 대본의 대사·지문·행동 지시·분기만으로 판단한다. 같은 경로에서 앞선 만남이 끝난 대목과 다시 접촉한 대목을 장면·단계 ID로 함께 남긴다. 삽화·컷 설명·원화는 외형과 배정을 검토할 때만 사용한다.

| 상황 | 판정 |
|---|---|
| 대화가 다음 장면으로 이어지거나 다른 곳을 보여 준 뒤 같은 만남으로 돌아온다. | 연속 등장으로 한 번만 센다. |
| 일행과 계속 동행하다가 한동안 대사가 없던 인물이 다시 말한다. | 연속 등장이다. |
| 헤어진 뒤 다른 일을 마치고 돌아와 같은 인물을 다시 만난다. | 같은 사건·장소이거나 장면 번호가 연속이어도 재등장이다. |
| 특정 선택을 해야 처음 만난 인물을 다시 만난다. | 해당 경로에서만 조건부 재등장이다. 서로 배타적인 경로는 합산하지 않는다. |
| 이름·서명·소지품·회상만 나온다. | 직접 만남에서 제외한다. |
| 같은 이름으로 매핑된 두 등장 사이에 앞선 만남이 끝났는지 확인할 수 없다. | 미확인으로 남기고 필요한 근거를 적는다. |

## 장면별 배치와 제작 기록

- 장면 원고와 채택 삽화에서 배역과 필수 조건을 확인하고 [배치 순서](../npc-catalog/README.md#배치-순서)에 따라 원화를 고른다.
- [지역과 인물 연속성](../npc-catalog/README.md#지역과-인물-연속성)을 적용할 때는 옷을 갈아입거나 짐을 내려놓는 지문을 기준으로 상태를 바꾼다. 이름 매핑이 없는 다른 장면의 엑스트라에게 이 연속성을 적용하지 않는다.
- 배치 검토에는 장면별 배역, 선택한 외형의 참조 ID 또는 경로, 등장·퇴장 조건, 재사용 근거와 동작을 남긴다. 삽화에만 보이는 사람과 필드 배우를 구분한다. 전용 인물은 일반 군중에 배정하지 않는다.
- 장면별 제작 기록은 이 문서가 있는 스토리 폴더에 두고 원본을 상대 경로로 연결한다. 이관 시 장면 문서와 검수 자료, 등록 출처는 새 원본에 직접 연결하고 에피소드 폴더에 심볼릭 링크를 남기지 않는다.

## 가람편 전투 상대의 원화

SC0011 추격조장15는 [경비대장 사방도](../npc-enemy-extras/captain/captain-four-directions-v1.png)와 [전투 준비 원화](../npc-enemy-extras/captain/captain-combat-ready-v1.png)를 사용한다. 058에서 손을 들어 제지하는 인물이 `captain`이고 옆에서 검을 뽑는 안뜰 경비가 [`guard`](../npc-enemy-extras/guard/guard-four-directions-v1.png)다. 전투 키와 배역의 관계는 [인간형 적 대조 절차](../../docs/story-human-enemies-main.md)에 따라 확인한다.

## 가람편 공용 원화 배정 근거

- SC0158에서 짚신을 돌려주는 사람과 받는 사람을 구별하기 위해 84번을 하역 보조본으로 쓴다.
- 연락인32는 SC0097 s05~s19에서 대피 완료를 확인하고 작업팀과 돌아온다. 첫 접점 연락인219는 SC0200 s08에서 상대방의 동의를 묻는다. 회색고개 연락인174와 현장 연락인233은 SC0346 s06과 SC0357 s09에서 답신과 제안서를 전달한다. 녹색 목수건과 사선 가방을 공유한다. 흰마루 SC0177과 SC0185는 연락담당73 한 사람이 맡는다. SC0185의 소매 속 매듭과 설원 방한 겉옷은 장면별로 유지한다.
- 곡온벌 담당49는 SC0142 s02~s05에서 젖은 짐의 표식과 교대 장부를 확인한다. 기록담당57은 SC0151 s06~s08, s31~s41에서 테사의 이틀치 증언을 나눠 기록한다. 같은 창구 복색을 사용해도 반품 표식과 증언 문서로 업무가 구분된다. 옷을 갈아입었다는 회상은 담당49에게만 해당한다.

## 실명에서 익명으로 전환한 배역

포로1과 부상자3은 각각 19번과 74번을 사용한다. 아래 표는 전환 당시의 원화와 용도를 기록한다. 현재 배정에는 [공용 채택본](../npc-catalog/extras-main.md)을 사용한다.

| 장면 | 원화 | 용도 |
|---|---|---|
| SC0019 | [담당자 / 갈색 조끼 관측 담당](../npc-extras-staff/brown-vest-observer-four-directions/brown-vest-observer-four-directions-main.png) · [기록](../npc-extras-staff/brown-vest-observer-four-directions/manifest.yaml) | 갈대나루 짐 인수자 |
| SC0027·0028 | [담당자 / 남색 셔츠·황토색 허리띠](../npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/extra-staff-navy-ochre-sash-four-directions-main.png) · [기록](../npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/manifest.yaml) | 하선 목격자 |
| SC0061~0063 | [무장 해제 경비](../npc-extras-guard/surrendered-guard/guard-surrender-main.png) | 투항 자세 |
| SC0107~0108 | [갈색 주머니를 든 사람](../npc-extras-traveler/brown-pouch-traveler/brown-pouch-traveler-four-directions-main.png) | 인수지 정정 |
| SC0109·0111 | [녹색 목수건 수레 승객](../npc-extras-staff/green-scarf-courier-four-directions/green-scarf-courier-four-directions-main.png) | 수레 기울기 확인 |
| SC0111~0112 | [갈색 조끼 운송 담당](../npc-extras-carrier/brown-vest-stair-carrier-four-directions/brown-vest-stair-carrier-four-directions-main.png) | 수레 정차 |
| SC0143·0144 | [운송인 / 푸른 목수건·갈색 조끼](../npc-extras-carrier/blue-scarf-carrier-four-directions/blue-scarf-carrier-four-directions-main.png) · [기록](../npc-extras-carrier/blue-scarf-carrier-four-directions/manifest.yaml) | 운송 거절 증인 |
| SC0192·0193 | [담당자 / 자주 조끼·검정 치마](../npc-extras-staff/salt-returns-clerk-four-directions/salt-returns-clerk-four-directions-main.png) · [기록](../npc-extras-staff/salt-returns-clerk-four-directions/manifest.yaml) | 문서 전달자 |
| SC0310·0311 | [여행자 / 붉은 상의·녹색 허리띠](../npc-extras-traveler/bowl-returnee-four-directions/bowl-returnee-four-directions-main.png) · [기록](../npc-extras-traveler/bowl-returnee-four-directions/manifest.yaml) | 빗을 찾는 운송인 |
| SC0160·0161 | [주민 / 갈색 모자·회색 수염](../npc-extras-villager/cap-resident-four-directions/cap-resident-four-directions-main.png) · [기록](../npc-extras-villager/cap-resident-four-directions/manifest.yaml) | 주민 몫 첫 수령 담당 |
| SC0160·0162 | [담당자 / 남색 셔츠·황토색 허리띠](../npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/extra-staff-navy-ochre-sash-four-directions-main.png) · [기록](../npc-extras-staff/extra-staff-navy-ochre-sash-four-directions/manifest.yaml) | 귀환대 식량 담당 |
| SC0200·0201 | [담당자 / 녹색 목수건 연락인](../npc-extras-staff/green-scarf-courier-four-directions/green-scarf-courier-four-directions-main.png) · [기록](../npc-extras-staff/green-scarf-courier-four-directions/manifest.yaml) | 첫 접점 연락인 |
| SC0299·0303 | [은색 갑옷·붉은 망토 호위](../npc-extras-guard/silver-armor-red-cape-four-directions/silver-armor-red-cape-four-directions-main.png) · [기록](../npc-extras-guard/silver-armor-red-cape-four-directions/manifest.yaml) | 신병 인수와 구금 문의 |
| SC0362·0369 | [갈색 망토 전달자](../npc-extras-staff/brown-cloak-messenger-four-directions/brown-cloak-messenger-four-directions-main.png) · [기록](../npc-extras-staff/brown-cloak-messenger-four-directions/manifest.yaml) | 인계 조건 전달 |
| SC0194 | [황토 조끼·짧은 머리](../npc-extras-staff/grain-operations-four-directions/grain-operations-four-directions-main.png) · [기록](../npc-extras-staff/grain-operations-four-directions/manifest.yaml) | 손실 기록 대조와 보고 요청 |
| SC0350·0351 | [갈색 조끼 운송 담당](../npc-extras-carrier/brown-vest-stair-carrier-four-directions/brown-vest-stair-carrier-four-directions-main.png) · [기록](../npc-extras-carrier/brown-vest-stair-carrier-four-directions/manifest.yaml) | 계단 사용 종료일 안내 |
| SC0350·0351 | [일꾼 / 콧수염·앞치마](../npc-extras-worker/grain-store-worker-four-directions/grain-store-worker-four-directions-main.png) · [기록](../npc-extras-worker/grain-store-worker-four-directions/manifest.yaml) | 계단 사용 첫날 안내 |
| SC0107·0108 | [담당자 / 가르마·갈색 곱슬머리](../npc-extras-staff/tower-clerk-four-directions/tower-clerk-four-directions-main.png) · [기록](../npc-extras-staff/tower-clerk-four-directions/manifest.yaml) | 결계탑 인계 담당 |
| SC0127·0128 | [일꾼 / 콧수염·앞치마](../npc-extras-worker/grain-store-worker-four-directions/grain-store-worker-four-directions-main.png) · [기록](../npc-extras-worker/grain-store-worker-four-directions/manifest.yaml) | 곡온벌 창고 작업자 |
| SC0310·0311 | [무장조 / 오른쪽 어깨 뒤 화살통](../npc-extras-fighter/extra-fighter-right-quiver-four-directions/extra-fighter-right-quiver-four-directions-main.png) · [기록](../npc-extras-fighter/extra-fighter-right-quiver-four-directions/manifest.yaml) | 사냥꾼 |
| SC0346·0347·0357 | [녹색 목수건 연락인](../npc-extras-staff/green-scarf-courier-four-directions/green-scarf-courier-four-directions-main.png) · [기록](../npc-extras-staff/green-scarf-courier-four-directions/manifest.yaml) | 회색고개 지시와 별도 현장 제안서 전달 |
| SC0258·0260 | [청회색 셔츠 담당](../npc-extras-staff/blue-apron-return-clerk-four-directions/blue-apron-return-clerk-four-directions-main.png) · [기록](../npc-extras-staff/blue-apron-return-clerk-four-directions/manifest.yaml) | 수문 연락과 귀환 확인 분담 |
| SC0336·0338·0339 | [일꾼 / 콧수염·앞치마](../npc-extras-worker/grain-store-worker-four-directions/grain-store-worker-four-directions-main.png) · [기록](../npc-extras-worker/grain-store-worker-four-directions/manifest.yaml) | 출입 기록 전달과 수선 점검 |
| SC0341·0343 | [경비 / 남색 누비 조끼](../npc-extras-guard/quilted-escort-four-directions/quilted-escort-four-directions-main.png) · [기록](../npc-extras-guard/quilted-escort-four-directions/manifest.yaml) | 사벨을 인계하는 호위와 인수하는 경비 |
| SC0131·0132 | [갈색 수염 방앗간 정비공](../npc-extras-worker/porter-four-directions/porter-four-directions-main.png) · [기록](../npc-extras-worker/porter-four-directions/manifest.yaml) | 마모 점검과 시험 가동 |
| SC0086·0099 | [흰 머릿수건 주민](../npc-extras-villager/white-kerchief-dishes-four-directions/white-kerchief-dishes-four-directions-main.png) · [기록](../npc-extras-villager/white-kerchief-dishes-four-directions/manifest.yaml) | 그릇 운반과 입주 통행로 확보 |
| SC0346·0353 | [교차 끈 작업자](../npc-extras-worker/cross-strap-loader-four-directions/cross-strap-loader-four-directions-main.png) · [기록](../npc-extras-worker/cross-strap-loader-four-directions/manifest.yaml) | 적재지 작업자와 지시를 기다리는 짐꾼 |
| SC0376·0379·0385 | [갈색 조끼 관측 담당](../npc-extras-staff/brown-vest-observer-four-directions/brown-vest-observer-four-directions-main.png) · [기록](../npc-extras-staff/brown-vest-observer-four-directions/manifest.yaml) | 길목 신호수와 높은 관측터의 관측 담당 |
| SC0400·0401·0405·0406 | [갈색 납작모자 담당](../npc-extras-staff/flat-cap-clerk-four-directions/flat-cap-clerk-four-directions-main.png) · [기록](../npc-extras-staff/flat-cap-clerk-four-directions/manifest.yaml) | 외곽 인수·인원 확인·짐 보관 분담 |

SC0160의 배분 담당과 두 인계점의 수령인, SC0200의 연락인과 SC0201의 대표는 각각 다른 배역이다. 같은 공용 원화로 동일인을 추정하지 않는다. SC0299와 SC0303은 호위와 문의 담당으로 나눈다. SC0362와 SC0369의 전달자도 서로 다른 사람이다. SC0258과 SC0260은 연락을 주고받는 두 사람이다. SC0357의 현장 연락인도 SC0346·0347의 연락인과 별개다.
