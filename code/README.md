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

전국 학교 화면은 기존 29,914편의 익명 행 순서와 첫 일곱 필드(발행연도·군집·공개 소속·키워드 등)를 보존한다. 연구자 비교용 1,860편은 별도 표본이다. 학교 화면에는 저널군 비트, 저널 공개 코드, 기준일 SCIE 목록과 **그 논문 게재처의 ISSN이 직접 일치하는지**를 추가했다. 학회·ACS·소자 등 사전에 지정한 저널군에는 기존 짧은 코드를 유지했고, 관측 표본의 다른 저널에도 공개 코드를 부여했다.

1. 원 분석의 비공개 `papers_index.json`, 공개본, 소속·주제 입력을 대조해 `school_trends/works.parquet`을 만든다. 익명 행 번호와 원 논문이 일대일이어야 한다. `source/references.sqlite`의 OpenAlex 대표 게재처와 원 논문을 결합한 `journal_trends/work_journals.parquet`은 원 논문마다 한 행이다. 이 두 표와 생성 코드, 원본 ISSN 목록은 연구 Drive에 보관한다.
2. SCIE 목록의 기준일을 `metadata.json`의 `snapshot_date`에, 인쇄·전자 ISSN을 중복 제거한 값은 `issn.csv`의 `issn` 열에 둔다. 공개 화면의 판본은 안칭사범대 도서관이 배포한 **2026-11-16자** SCIE 목록이다. 구 ISSN만 있는 기록을 현행 후속 저널의 등재 여부로 채우지 않는다. 목록 미일치를 출판 당시 비등재로 분류할 수 없다. [배포 공지](https://lib.aqnu.edu.cn/info/1542/15124.htm) · [Clarivate Master Journal List](https://mjl.clarivate.com/collection-list-downloads)
3. 3편 기준은 선택한 연도 범위의 **전국 고유 논문** 수에 적용한다. SCIE 선택 시에는 ISSN이 실제 일치한 논문으로 기준을 계산한다. 같은 학교에 여러 소속이 있으면 학교·연도에서 한 번 센다. 비중 분모는 해당 학교·연도의 학과 조건에 맞는 전체 논문이다. 게재처가 확인된 드문 저널은 공개 코드 0으로 묶고, 저장소·게재처 미상은 null로 둔다. 공개하지 않은 저널의 SCIE 상태도 null이다.
4. 관측 저널의 출판 그룹은 OpenAlex 발행기관 계보와 기존 80종의 저널별 발행처 분류를 사용한다. OpenAlex 그룹이 없는 경우 DOI의 Crossref 예탁 출판사와 저널 ISSN을 대조하고, 발행기관을 확인할 수 없는 저널은 별도로 표시한다. EPJ 시리즈에는 공동 발행 표기를 쓴다. 발행기관·소유 학회·원문 접속 플랫폼은 다를 수 있다. 여러 발행처 기록이 잡힌 저널에는 표본 최빈 그룹을 적용한다.

```sh
python code/attach_journals.py docs/data.json "$D" "$D/journal_trends/scie" docs/data.json
python code/check_public.py docs
```

`school`(반복 가능), `track`, `nameMode`, `name`, `field`, `topic`, `journal`을 조합해 학교·학과·분야를 고른다. 예를 들어 `journal=publisher-acs`는 ACS 출판 그룹, `journal=acs-nano`는 ACS Nano, `journal=group-devices`는 지정한 반도체·전자소자 저널군을 고른다. `partial=1`은 2026년 부분자료를 포함하고, `scie=0`은 SCIE 조건을 해제한다.
