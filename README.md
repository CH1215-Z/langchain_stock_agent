# 떨어지기 전에 — 재고 소진 예측·발주 비서

LangChain KR 「2026 LangChain Personal Agent Hackathon」 참가 작품 (Deep Agents, 제출 마감 12/21(월) 20:00).

> 사용자가 재고를 신경 쓰지 않아도, 떨어지기 전에 근거가 붙은 발주안을 알림으로 받고 **승인 한 번**으로 끝내게 해주는 에이전트.
> 재고가 충분하거나, 입고 예정이 있거나, 같은 일이 다시 들어오면 **아무 말도 하지 않습니다.**

## 처음 오셨다면 읽는 순서
1. [`HANDOFF.md`](HANDOFF.md) — 지금 어디까지 왔고 다음에 무엇을 하는지 (작업 시작·끝날 때 꼭 갱신)
2. [`docs/01_대회_요약.md`](docs/01_대회_요약.md) — 대회 규칙, 심사 기준, 제출물
3. [`docs/02_방향.md`](docs/02_방향.md) — 무엇을 만들고 무엇을 안 만드는지
4. [`docs/03_역할_일정.md`](docs/03_역할_일정.md) — 누가 언제 무엇을

## 폴더
| 폴더 | 내용 |
|---|---|
| `prototype/` | 동작하는 시제품 (주문 도착 → 원판 부족 판단 → 작업표 → 승인 후 발주). 대본 모델로 키 없이 실행 가능 |
| `db/` | 재고 비서 DB 설계 (Oracle DDL, 실제 작업 기록 데이터, 소진 예측 뷰). 제출용은 SQLite로 옮길 예정 |
| `docs/` | 대회 요약, 방향, 역할·일정, Claude 작업 분담, 모델·비용 |

## 바로 실행 (키 없이)
```
cd prototype
pip install -r requirements.txt
python run.py                    # 대본 모델로 시나리오 6개 재생
python tests/test_scenario.py    # "ok" 가 나오면 통과
```
진짜 LLM: 루트의 `.env.example` 을 `.env` 로 복사해 키를 넣고 `python run.py --model anthropic:claude-haiku-5-5`.

## 지켜야 할 것
- API 키(`.env`)와 **고객사 원본 주문서**는 절대 커밋하지 않기.
- 작업 전 `git pull`, 끝나면 `HANDOFF.md` 갱신 후 push.
