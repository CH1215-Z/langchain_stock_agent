# 떨어지기 전에 — 재고 소진 예측·발주 비서

LangChain KR 「2026 LangChain Personal Agent Hackathon」 참가 작품 (Deep Agents, 제출 마감 12/21(월) 20:00).

> 사용자가 재고를 신경 쓰지 않아도, 떨어지기 전에 근거가 붙은 발주안을 알림으로 받고 **승인 한 번**으로 끝내게 해주는 에이전트.
> 재고가 충분하거나, 입고 예정이 있거나, 같은 일이 다시 들어오면 **아무 말도 하지 않습니다.**

## 처음 오셨다면 읽는 순서
0. [`AGENTS.md`](AGENTS.md) — **사람·AI 모두 일하기 전에 꼭 읽기** (작업 중 표시, 충돌 막는 규칙)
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
- 파일은 GitHub 웹 화면의 "Add files via upload" 대신 **아래 방법(git)으로** 올리기. 웹 업로드는 `.gitignore`를 거치지 않아 키나 고객 파일이 그대로 올라갈 수 있어요.

## git으로 올리는 방법

### 처음 한 번
1. GitHub에서 저장소 초대 메일의 **Accept invitation** 누르기
2. 내 PC로 받기 (둘 중 하나)
   - **GitHub Desktop**: File → Clone repository → `CH1215-Z/langchain_stock_agent`
   - **명령줄**:
     ```
     git clone https://github.com/CH1215-Z/langchain_stock_agent.git
     cd langchain_stock_agent
     ```

### 매번 작업할 때
| 순서 | GitHub Desktop | 명령줄 |
|---|---|---|
| 1. 최신본 받기 (작업 **전**) | **Fetch origin** → **Pull origin** | `git pull` |
| 2. 파일 수정 | 탐색기에서 저장소 폴더 안에 저장 | 〃 |
| 3. 올릴 파일 확인 | 왼쪽 **Changes**에 뜬 목록 확인 | `git status` |
| 4. 기록 남기기 | 아래 Summary에 무엇을 했는지 쓰고 **Commit to main** | `git add 파일이름` → `git commit -m "무엇을 했는지"` |
| 5. 올리기 | **Push origin** | `git push` |

- 올리기 전에 `HANDOFF.md` 맨 위 "기록"에 한 줄 추가하기.
- `git push`가 거절되면(다른 사람이 먼저 올린 경우) `git pull` 후 다시 `git push`.
- 3번에서 `.env`, 고객사 주문서, `output/`, `runs/` 같은 파일이 보이면 올리지 말고 팀에 물어보기.

### 엑셀(xlsx) 예제를 올릴 때
고객 파일이 실수로 올라가지 않도록 `.gitignore`가 **모든 xlsx를 막아 두었어요.** 예제로 꼭 필요한 엑셀만 아래 순서로 올립니다.
1. **실제 회사명·현장명·사람 이름이 없는지** 확인 (가상 이름으로 바꾸기)
2. **외부 연결 끊기**: 엑셀 → 데이터 → **연결 편집**(또는 "링크 편집") → 모두 선택 → **연결 끊기**.
   목록이 비어 있으면 통과. 다른 회사 파일 경로와 값이 숨어 들어가는 것을 막아요.
3. 가능하면 새 통합 문서를 만들어 **값만 붙여넣기**로 옮긴 파일을 쓰기
4. 막아 둔 것을 일부러 넘겨서 추가:
   ```
   git add -f demo/예제파일.xlsx
   git commit -m "예제 엑셀 추가"
   git push
   ```
   GitHub Desktop은 막힌 파일이 목록에 안 보이므로, 이 경우만 명령줄(`git add -f`)을 쓰세요.
