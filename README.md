# STEMM research wave

2014–2025년 국내 대학알리미 이공·의약계열 학부 학과와 OpenAlex 논문 소속을 연결했다. 학술대회 포함 표본은 고유 논문 417,606편이고, 학술대회 제외 표본은 389,613편이다. 캠퍼스 215곳의 해당 연도 공시 명칭을 기준으로 탐색할 수 있다.

네트워크, 인용 은하 지도, 학과·의대 히트맵과 학과 군집 흐름도는 각 도표의 **전체화면** 버튼으로 펼친다. **전체화면 닫기**를 누르면 보던 위치로 돌아간다.

- [유사 연구 네트워크](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/)에서 연도 레이어를 바꾸고 학과를 검색하거나 끌어서 이웃 학과를 확인할 수 있다. 육각형 면적은 학과의 전체 고유 논문 수와 식별 표본의 출판 연구자 1인당 고유 논문 수 사이에서 전환한다.
- [인용 은하 지도](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/galaxy/)에서 같은 참고문헌을 인용한 논문을 연도별로 탐색한다. 학회 포함판에서는 361,155편, 제외판에서는 340,613편이 지도에 놓였다. 논문 제목이나 소속을 검색해 같은 해 이웃 논문을 열 수 있다.
- [의과대학 인용 은하 지도](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/galaxy/medicine/)에서는 고유 논문 18,496편에서 의과대학 소속을 확인했다. 저널 18,268편, 학술대회 164편, 기타 게재처 57편, 유형 미상 7편이다. [저널 논문](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/galaxy/?scope=medicine&type=journal)과 [학술대회 논문](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/galaxy/?scope=medicine&type=conference)을 전환하고 연간 고유 편수를 비교할 수 있다.
- [학과 유사도·안정점](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/landscape/)에서 학과 쌍의 코사인 유사도, 반복 분할의 비일관성, 해상도 간 학과의 흐름을 볼 수 있다. 한 해에 연구축 배정 논문이 10편 이상인 학과가 비교 대상이다.
- [연구 흐름](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/waves/)에서 전국·대학·학과의 연구축별 연간 논문 수를 비교할 수 있다.
- 학과명을 바꾼 전후의 연구 흐름은 같은 캠퍼스에서 일대일 계승이 확인된 연도끼리 연결한다. 연도별 논문 목록은 당시 이름으로 조회한다. [학과 계보 원자료](https://github.com/Gahyoun/korea-university-department-evolution/tree/a98385013da6a117b87b6ea20d10b64ca3450e62/alluvial) · [연도별 명칭 대응표](docs/citation-waves/stemm-data/department-lineages.json)
- [대학·학과별 특화 시기](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/periods/)에서 단위 밖 전국의 동일 연구축 증가율과 비교한 초과 편수와 BY 보정 결과를 연도별로 확인한다.
- [의대 교실·진료과 비교](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/galaxy/medicine/clusters/)에서 의대 표본 내부의 인용 군집과 세부 소속이 얼마나 겹치는지 볼 수 있다.
- [연도별 논문 군집과 연구축 검증](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/paper-communities/)에서 1990–2025년의 γ=1, 연도별 안정 후보, 인용 동일가중 비교판 및 논문별 배정표를 조회한다.
- [자료와 방법](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/methods/)에서 소속 연결, 연구축 분류, 군집 해상도 판정과 좌표 계산을 설명한다. [참고문헌](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/methods/#references)에서 인용한 방법과 적용 이유를 읽고 본문의 해당 수식으로 돌아갈 수 있다. 이전 [물리학계열 분석](https://gahyoun.github.io/korea-stemm-topic-atlas/citation-waves/physics.html)도 열 수 있다.

학과 커뮤니티와 논문 군집의 화면 색상은 공개 분할 자료에서 `python3 code/build_cluster_colors.py`로 재생성한다. [군집 번호·HEX 대응표](docs/citation-waves/stemm-data/cluster-colors/cluster-colors.csv.gz)

정적 사이트는 `docs/`에서 배포한다. 익명화된 학과 집계는 `code/export_stemm_atlas.py`, 논문 좌표는 `code/export_paper_galaxy.py`, 공개 연도 네트워크의 해상도 재분석은 `code/community_landscape.py`로 재생성한다. 페이지 템플릿은 `code/build_stemm_pages.py`에 있다. 은하 지도에는 공개 논문 제목·OpenAlex 논문 식별자·학과를 담았다.
