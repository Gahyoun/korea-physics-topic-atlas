# 저널과 논문 분류표 읽기

물리학 계열 소속 표기로 연결한 2014–2026년 OpenAlex 고유 논문 29,113편을 담았다. 2014–2025년 학습 논문 27,053편 가운데 23,058편, 2026년 부분연도 투영 논문 2,060편 가운데 1,540편에 인용 군집을 배정했다. 논문을 세는 단위는 OpenAlex Work ID다. 두 CSV는 Excel에서 한글을 읽을 수 있도록 UTF-8 BOM으로 저장했다. [논문별 분류 근거](paper-classification.csv) · [저널별 분류 조합과 편수](journal-classification.csv)

## 저널별 집계

저널 식별자, 인용 군집, OpenAlex 대표 토픽, 추가 토픽의 조합마다 한 행이다. `work_count`를 모두 더하면 29,113편이다. 한 저널의 인용 군집 분포를 구할 때에는 그 저널 안에서 군집별로 이 열을 합산한다. 저널을 확인한 논문은 29,067편이며, 46편은 `journal_id=missing`에 포함했다. 저널 ID와 개별 논문에 기록된 OpenAlex 1차 출처 ID는 각각 별도 열에 있다. 저널 미관측인 논문도 저장소 등 1차 출처 ID가 있을 수 있다.

OpenAlex 대표 토픽이 기록된 논문은 29,106편이다. 추가 토픽 58,212건 가운데 원자료의 점수가 0인 후보는 8,761건이다. 추가 토픽은 대표 토픽을 제외하고 중복을 제거한 원 응답의 후보이며, 집계에서 가중치를 주지 않았다. 추가 토픽의 ID·이름·도메인·분야·세부분야 배열은 같은 순서로 정렬했다. 한 논문이 여러 토픽에 기여하므로 추가 토픽별 합산 결과는 고유 논문 수를 넘을 수 있다. 토픽명과 계층은 2026년 12월 7일 저장한 공식 API를 기준으로 했다. [OpenAlex 토픽 설명](https://help.openalex.org/data/topics/) · [공식 토픽 API](https://api.openalex.org/topics)

## 논문별 배정 근거

| 열 | 읽는 법 |
| --- | --- |
| `openalex_work_id`, `openalex_work_url`, `publication_year`, `title`, `doi`, `doi_url` | OpenAlex 서지를 확인할 수 있다. 연도별 목록과 같은 출처의 제목과 DOI를 사용했다. 빈 셀은 미관측값이다. |
| `journal_id`, `journal_title`, `openalex_primary_source_id`, `journal_match_basis` | 프로젝트의 저널 대응과 OpenAlex 원 출처를 기록했다. |
| `citation_role`, `citation_status`, `citation_decision_ko` | 학습 또는 투영, 최종 배정 상태와 사유를 표시한다. |
| `n_references` | OpenAlex가 제공한 참고문헌 목록에서 같은 ID를 중복 제거하고 해당 논문 자신의 ID를 제외한 편수다. |
| `n_neighbors`, `n_community_neighbors` | 공통 참고문헌 2개 이상, IDF 가중 코사인 0.04 이상인 이웃을 논문당 최대 20편까지 선택했다. 학습 시 두 방향 중 하나에서 선택된 연결을 합치므로 학습 논문의 총이웃은 20편을 넘을 수 있다. 두 번째 열은 후보 군집에 속한 이웃 수다. |
| `in_strength`, `support` | 후보 군집 이웃으로 향하는 가중치 합, 이 값이 전체 이웃 가중치에서 차지하는 비율(0–1)이다. 보류된 논문의 진단값도 포함한다. |
| `core_score`, `core_rank`, `core` | 군집 내 연결 가중치 합에 지지율을 곱한 값과 학습·배정 논문의 군집별 순위다. 상위 10편에 중심 논문 표식을 붙였다. |
| `citation_cluster`, `citation_cluster_label` | 논문 참고문헌 공유망에서 찾은 군집과 사후에 붙인 이름이다. `missing`은 보류를 뜻한다. |
| `kps_primary_id`, `kps_primary_label`, `kps_secondary_ids`, `kps_secondary_labels`, `kps_fit`, `kps_mapping_rationale_ko` | 군집의 대표 제목·주제어 등에서 해석한 한국물리학회 분과와 대응 근거다. 같은 군집의 논문은 같은 대응을 물려받는다. `direct`는 직접 대응, `boundary`는 여러 분야 경계, `weak`는 약한 대응이다. |
| `openalex_primary_topic_id`, `openalex_primary_topic_label`, `openalex_additional_topic_ids`, `openalex_additional_topic_labels`, `additional_zero_score_count`, `additional_absent_score_count` | 해당 논문의 OpenAlex 대표·추가 토픽과, 추가 후보 중 점수 0 또는 점수 결측의 수다. 배열은 JSON 형식이다. |

학습 논문은 참고문헌 공유망의 가중 Leiden 군집에서 배정했다. 2026년 논문은 고정한 학습 군집 중 이웃의 가중치 합이 가장 큰 군집으로 투영했다. `citation_status=assigned`가 되려면 고유 참고문헌이 3개 이상, 후보 군집 이웃이 2편 이상, 해당 이웃의 가중치 점유율이 35% 이상이어야 한다. 학습 군집에는 배정 검토 전후 각각 30편 이상이 남아야 한다. 참고문헌으로 군집을 정한 뒤 분과를 대응시켰다. OpenAlex 토픽은 서비스가 별도로 공급한 논문별 분류다. [군집 학습 코드](https://github.com/Gahyoun/korea-physics-topic-atlas/blob/main/code/citation_waves/fit.py) · [군집별 분과 대응과 근거](../kps-fields.json)

## 보류 사유

| `citation_status` | 해당되는 첫 사유 |
| --- | --- |
| `no_references` | 저장된 고유 참고문헌 0개 |
| `few_references` | 저장된 고유 참고문헌 1–2개 |
| `few_neighbors` | 참고문헌 공유 조건을 충족한 이웃 2편 미만 |
| `small_community` | 학습 시 군집 전체가 최소 30편에 미달 |
| `no_classified_neighbors` | 투영할 때 배정된 학습 이웃 없음 |
| `few_community_neighbors` | 후보 군집 안의 이웃이 2편 미만 |
| `low_support` | 후보 군집의 연결 가중치 점유율이 35% 미만 |

원 논문 표를 저널·군집·대표 토픽·추가 토픽 조합으로 다시 집계해 저널 CSV와 웹 집계의 모든 행을 대조했다. [웹 집계](../journal-map.json) · [CSV 생성·검증 코드](https://github.com/Gahyoun/korea-physics-topic-atlas/blob/main/code/citation_waves/build_classification_csv.py)

세부 주제의 교차 집계 원자료도 제공한다. [연도별 모아레 집계 CSV](moire-series.csv) · [논문별 포함·제외 판정 CSV](moire-works.csv)
