# 분석 재현

공개 화면은 정적 파일만 사용한다. 저장소 루트에서 `python3 code/check_public.py docs`로 표본 수를 점검하고 `python3 -m http.server 3000 --directory docs`로 볼 수 있다. 전체 분석 재실행에는 별도로 보관한 학과 주소·논문 연결 자료와 KOAD 결과가 필요하다. 공개 데이터만으로는 개인별 연결을 재현할 수 없다.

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

새로 내보낸 행은 인용 군집 뒤에 저널군 비트값 1(APS 주요 저널), 2(EPJ 계열)를 둔다. 전국 학과 표본에는 개별 저널의 공개 코드도 추가한다. `venues`에는 [분류 대상 저널과 저널군](venues.py)을 담는다. 저널은 OpenAlex 대표 발행처의 ISSN, 정규화한 저널명, 저널별 DOI 규칙, 기존 PRE·Physica A 표식으로 식별한다. 코드 `0`은 확인된 분류 대상 외 저널, `null`은 저널을 확인할 수 없는 행이다. 원문 DOI나 논문 식별자는 공개 데이터에 포함하지 않는다.

학교별 화면은 `school`(학교명, 반복 가능), `field=keyword|content|citation`, `topic`(공개 자료의 분야 ID), `journal`, `nameMode=contains|exact|combined`, `name` 조건을 URL에서 읽는다. 저널 필터는 `journal=acs-nano`, `journal=group-devices`, `journal=group-acs`처럼 지정한다. 기존 `journal=pre|physica-a|aps|epj` 주소도 지원한다. 기준 비중의 분모는 저널 미확인 행을 포함한 학교·연도 전체 논문이다.

출판사와 개별 저널 목록에는 선택한 연도 범위의 전국 표본에서 3편 이상 확인된 저널을 표시한다. 출판사 전체 집계에도 그 기준을 적용한다. `journal=publisher-acs`는 조건을 충족한 ACS 저널을 묶는다. 출판사 표기는 카탈로그 기준이며 EPJ 시리즈는 공동 발행으로 표시한다.

SCIE 등재 여부는 사용 권한이 있는 Clarivate Master Journal List의 SCIE 목록에서 확인한다. ISSN 또는 eISSN을 한 행에 하나씩 적은 `issn` 열 CSV를 준비하고, `atlas.py`에 `--scie FILE --scie-as-of YYYY-MM-DD`를 전달한다. 날짜는 목록 기준일이며 논문의 출판 연도 당시 등재 여부를 뜻하지 않는다. 공개 자료에는 카탈로그와 대조된 저널 코드와 기준일만 포함한다. 이때 SCIE 조건이 기본으로 켜진다. `scie=0`으로 끌 수 있다.

확장 저널 집계는 위의 `atlas.py` 단계에서 원자료로 재생성한다. 이 단계에는 위 명령의 입력 `D`, `M`, `F`와 `D/source/references.sqlite`가 필요하다. 공개된 7칸 배열에는 일치시킬 논문 식별자가 없으므로 기존 공개본에서 복원할 수 없다.

공개 검사 코드는 자료 형태와 주요 집계를 확인한다. 개인별 색인, 원본 소속, 논문 목록과 계정 정보를 공개 폴더에 넣지 않는다.
