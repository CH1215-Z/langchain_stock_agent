# 팀: 지켜야 할 것 · git으로 올리는 방법

(README에서 옮김, 12/16)

### 지켜야 할 것
- API 키(`.env`)와 **고객사 원본 주문서**는 절대 커밋하지 않기.
- 작업 전 `git pull`, 끝나면 `HANDOFF.md` 갱신 후 push.
- 파일은 GitHub 웹 화면의 "Add files via upload" 대신 **아래 방법(git)으로** 올리기. 웹 업로드는 `.gitignore`를 거치지 않아 키나 고객 파일이 그대로 올라갈 수 있어요.

### git으로 올리는 방법

#### 처음 한 번
1. GitHub에서 저장소 초대 메일의 **Accept invitation** 누르기
2. 내 PC로 받기 (둘 중 하나)
   - **GitHub Desktop**: File → Clone repository → `CH1215-Z/langchain_stock_agent`
   - **명령줄**:
     ```
     git clone https://github.com/CH1215-Z/langchain_stock_agent.git
     cd langchain_stock_agent
     ```

#### 매번 작업할 때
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

#### 엑셀(xlsx) 예제를 올릴 때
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
