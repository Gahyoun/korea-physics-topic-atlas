# 이공의약 연구 흐름

2014–2025년 국내 대학알리미 이공·의약계열 학부 학과와 OpenAlex 논문 소속을 연결했다. 학술대회 포함 표본은 고유 논문 417,606편이고, 학술대회 제외 표본은 389,613편이다. 캠퍼스 215곳의 해당 연도 공시 명칭을 기준으로 탐색할 수 있다.

- [유사 연구 네트워크](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/)에서 연도 레이어를 바꾸고 학과를 검색하거나 끌어서 이웃 학과를 확인할 수 있다. 육각형 면적은 학과의 전체 고유 논문 수와 식별 표본의 출판 연구자 1인당 고유 논문 수 사이에서 전환한다.
- [인용 은하 지도](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/galaxy/)에서 같은 참고문헌을 인용한 논문을 연도별로 탐색한다. 학회 포함판에서는 361,155편, 제외판에서는 340,613편이 지도에 놓였다. 논문 제목이나 소속을 검색해 같은 해 이웃 논문을 열 수 있다.
- [의과대학 인용 은하 지도](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/galaxy/medicine/)에서는 고유 논문 18,496편에서 의과대학 소속을 확인했다. 저널 18,268편, 학술대회 164편, 기타 게재처 57편, 유형 미상 7편이다. [저널 논문](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/galaxy/?scope=medicine&type=journal)과 [학술대회 논문](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/galaxy/?scope=medicine&type=conference)을 전환하고 연간 고유 편수를 비교할 수 있다.
- [학과 유사도·안정점](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/landscape/)에서 학과 쌍의 코사인 유사도, 반복 분할의 비일관성, 해상도 간 학과의 흐름을 볼 수 있다. 한 해에 연구축 배정 논문이 10편 이상인 학과가 비교 대상이다.
- [연구축별 추이](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/trends/)에서 전국·대학·학과의 연구축별 연간 논문 수를 비교할 수 있다.
- [자료와 방법](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/methods/)에서 소속 연결, 연구축 분류, 군집 해상도 판정과 좌표 계산을 설명한다. 이전 [물리학계열 분석](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/physics.html)도 열 수 있다.

정적 사이트는 `docs/`에서 배포한다. 익명화된 학과 집계는 `code/export_stemm_atlas.py`, 논문 좌표는 `code/export_paper_galaxy.py`, 공개 연도 네트워크의 해상도 재분석은 `code/community_landscape.py`로 재생성한다. 페이지 템플릿은 `code/build_stemm_pages.py`에 있다. 은하 지도에는 공개 논문 제목·OpenAlex 논문 식별자·학과를 담았다.
