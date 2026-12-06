# 분석 재현

공개 화면은 정적 파일만 사용한다. 저장소 루트에서 `python3 code/check_public.py docs`로 표본 수를 점검하고 `python3 -m http.server 8000 -d docs`로 볼 수 있다. 전체 분석 재실행에는 별도로 보관한 학과 주소·논문 연결 자료와 KOAD 결과가 필요하다. 공개 데이터만으로는 개인별 연결을 재현할 수 없다.

## 원자료가 있을 때

Python 3.10 이상, DuckDB, PyArrow, requests, NumPy, SciPy, scikit-learn, Gensim, threadpoolctl, Matplotlib이 필요하다. 그래프 분석 당시의 버전은 Gensim 4.3.0, NumPy 1.26.4, SciPy 1.11.4, scikit-learn 1.5.0이다. 다른 OS에서는 `KFONT`에 한글 글꼴 경로를 지정한다. 모든 중간 결과는 비공개 폴더에 둔다.

1. [물리학 명부 생성](../COHORT.md). 수학·컴퓨터는 `select_histories.py`의 학과 개편 이력에서 `build.py ROOT EVENTS_FOLDER OUT_DIR`로 선별한다. `inputs.json`, `works.parquet`, `scope.parquet`을 물리학 분석 폴더에 각각 `mcs.json`, `mcs.parquet`, `scope.parquet`으로 둔다. 후보 ID는 이번 원자료 버전에 종속된다.
2. `train.py`와 `project.py`는 전국 텍스트 학습·투영 코드다. 다음 단계는 전국 DB에서 제목·초록과 임베딩을 읽는 뷰가 준비됐다고 가정한다.
3. 아래는 코드 폴더에서 실행하는 순서다. D는 비공개 물리학 분석 폴더, N은 전국 DB, M은 LSA 모델, F는 별도로 검증한 논문 목록, P는 공개 자료를 **검사하기 위한 비공개 작업 폴더**로 지정한다. 수집은 OpenAlex 사용료가 발생할 수 있다. 매 응답의 결과를 SQLite에 저장하고 이미 조회한 항목은 건너뛴다.

```sh
umask 077
mkdir -p "$D/source" "$P/docs"
python text.py "$N" "$D/papers.parquet" "$D/text.parquet"
python text.py "$N" "$D/mcs.parquet" "$D/mtext.parquet"
python collect.py "$D/source" "$D/papers.parquet"
python collect.py "$D/source" "$D/mcs.parquet"
for s in 17 29; do
  python network.py "$D" "$D/papers.parquet" "$s" "$D/phy$s.parquet"
  python network.py "$D" "$D/mcs.parquet" "$s" "$D/mcs$s.parquet"
done
python cluster.py "$D"
python atlas.py "$D" "$M" "$F" "$P/docs"
python dist.py "$D"
python matched.py "$D"
python restricted.py "$D"
python persistence.py "$D" "$P"
python check_public.py "$P/docs"
```

4. [새 명칭 방향](../ALIGNMENT.md), [같은 저자의 변화](../INDIVIDUAL.md), [연구단](../LABS.md)의 계산은 각 보고서에 적은 명령을 따른다. `atlas.py`를 다시 실행하면 행 순서가 새로 섞인다. 이전 개인별 색인을 새 화면에 적용하지 않는다. 학습 결과가 달라지면 대표 단어와 군집 이름의 대응을 다시 확인한다. 보고서 템플릿의 해석과 수기는 2026년 12월 6일 표본을 기준으로 작성했다.

## 주요 설정

공유 참고문헌 가중치는 1 + log((1 + 논문 수)/(1 + 문헌 인용 빈도))다. 논문별 단위 벡터의 내적으로 간선 가중치를 정한다. 어느 한쪽의 이웃이면 더 큰 가중치를 채택한다. node2vec의 p=1, q=0.5, 노드당 길이 16의 경로 6개, skip-gram 창 크기 4, 부정 표본 5개, 학습 3회, 작업 스레드 1개다. 연도별로 독립 학습하지 않는다. 군집 초기값은 31과 43이다.

## 공개 형식

`data.json`의 papers와 focus는 각각 학과 표본과 연구자·지도교수 통합 표본이다. 한 행의 순서는 연도, 내용 군집, 통계물리 표식, 텍스트 종류, 학과 목록, 내용 키워드 목록, 인용 군집이다. 표식은 비트값 1(PRE), 2(Physica A), 4(관련 표현)를 합친다. focus에는 학과와 저자를 표시하지 않는다. `mds.json`의 각 행은 연도, 유효 논문 수, 평면 좌표 두 개, 전년 거리, 시간축 점수다. 5편 미만이면 좌표가 없다.

공개 검사 코드는 자료 형태와 주요 집계를 확인한다. 개인별 색인, 원본 소속, 논문 목록과 계정 정보를 공개 폴더에 넣지 않는다.
