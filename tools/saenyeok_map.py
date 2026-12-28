"""새녘편 전용 장소 지도. 왕복 길을 공유하고 면담 순서에 따라 첫 세 밤의 출발지가 바뀐다."""
OBSERVATORY, STAIRS, SPRING, BOOTH, ROOF, WORKSHOP = range(6)
ARCHIVE, GUILD, GATE, RIDGE, RIVER, LODGING = range(6, 12)
CAMP, ROCK, BASIN, DRY, COURT, DREAM, HOUSE = range(12, 19)
LANDMARKS = (
    ("야간 관측실", 10, 14), ("돌계단", 19, 30), ("샘터", 18, 55),
    ("가림막", 7, 64), ("관측 옥상", 18, 12), ("유리 공방", 5, 36),
    ("기록실", 30, 24), ("별우물 길드", 31, 45), ("수금막", 40, 57),
    ("마른 능선", 61, 34), ("여울가", 66, 58), ("산등성이 취침소", 54, 13),
    ("윗막", 81, 20), ("둘째 바위", 94, 32), ("물받이", 86, 53),
    ("마른 터", 76, 82), ("안뜰", 17, 80), ("꿈속의 방", 46, 92), ("마중의 집", 5, 88),
)
ROADS = (
    (ROOF, OBSERVATORY), (OBSERVATORY, STAIRS), (STAIRS, SPRING), (SPRING, BOOTH),
    (STAIRS, WORKSHOP), (OBSERVATORY, ARCHIVE), (ARCHIVE, GUILD), (SPRING, GUILD),
    (GUILD, GATE), (GATE, RIDGE), (RIDGE, RIVER), (RIDGE, LODGING), (RIDGE, CAMP),
    (CAMP, ROCK), (ROCK, BASIN), (BASIN, RIVER), (RIVER, DRY), (GUILD, COURT),
    (COURT, HOUSE), (HOUSE, BOOTH), (DRY, DREAM), (SPRING, DREAM), (CAMP, RIVER),
)
VISITS = {
    "01.01": OBSERVATORY, "01.02": STAIRS, "01.03": SPRING, "01.05": BOOTH,
    "01.16": OBSERVATORY, "02.01": SPRING, "03.01": WORKSHOP, "04.01": ROOF,
    "05.01": SPRING, "06.01": SPRING, "07.01": SPRING, "08.01": ARCHIVE,
    "08.07": WORKSHOP, "09.01": ARCHIVE, "10.01": GATE, "10.08": GUILD,
    "10.09": GATE, "10.11": RIDGE, "11.04": RIVER, "12.04": RIDGE,
    "12.07": GATE, "13.01": OBSERVATORY, "15.01": ROOF, "16.01": WORKSHOP,
    "18.01": COURT, "19.01": HOUSE, "20.01": COURT, "21.01": ARCHIVE,
    "22.07": GUILD, "22.09": RIVER, "23.01": LODGING, "24.02": RIDGE,
    "24.06": GUILD, "25.01": COURT, "26.01": OBSERVATORY, "27.01": GUILD,
    "27.04": CAMP, "28.01": BASIN, "29.01": CAMP, "29.08": ROCK,
    "30.01": CAMP, "31.10": ROCK, "32.09": BASIN, "33.01": ROCK,
    "34.01": CAMP, "34.06": BASIN, "35.05": RIDGE, "35.07": GUILD,
    "36.01": COURT, "37.08": GUILD, "37.10": RIDGE, "38.01": DRY,
    "39.02": ROCK, "40.01": DRY, "41.06": RIVER, "42.01": DRY,
    "43.07": BASIN, "44.01": DRY, "46.01": DREAM, "48.01": DRY,
    "50.02": RIDGE, "50.07": GUILD, "51.01": ARCHIVE, "52.01": COURT,
    "53.01": GUILD, "53.04": RIDGE, "54.01": DRY, "55.01": DREAM,
    "63.01": DRY, "63.04": RIDGE, "63.05": GUILD, "63.07": ARCHIVE,
    "63.09": HOUSE, "63.10": OBSERVATORY,
}


def build_map(scenes):
    places = [dict(name=name, x=x, y=y, exits=[]) for name, x, y in LANDMARKS]
    for a, b in ROADS:
        places[a]["exits"].append(b)
        places[b]["exits"].append(a)
    for key, target in VISITS.items():
        scenes[key].update(destination=target)
    return dict(name="별우물", start=OBSERVATORY, places=places)
