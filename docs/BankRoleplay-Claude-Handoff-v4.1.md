# 뱅크롤플 v4.1 개발 인수인계

2026년 12월 15일 기준 · 12월 24일 발표 예정 · 최신 커밋 `8af5593` (main)

## 0. 다음 작업자에게 먼저

뱅크롤플은 사용자가 가상 은행 행원이 되어 AI가 연기하는 고객을 응대하고, 금융소비자보호 관점에서 상담을 평가받는 데스크톱용 교육 시뮬레이터입니다. Django + Vue(빌드 없이 Django 템플릿에 포함) + SQLite로 동작합니다.

**한 줄 요약:** 기능과 화면은 거의 끝났고, 남은 핵심은 **실제 키로 외부 서비스(LLM·공시·음성)를 한 번씩 돌려 보는 것**과 **배포·발표 리허설**입니다. 코드상으로는 키가 없어도 전 기능이 로컬 모드로 동작합니다.

| 영역 | 상태 |
|---|---|
| 상담·평가·기록·발표 시연 | 완료 (로컬 모드로 검증) |
| 금융 용어 사전 866건 + 상담 중 추천 용어 | 완료 |
| 외부 LLM 연동 (GMS 등 OpenAI 호환) | 코드 완료, **실제 호출 미검증** |
| 채점 근거 검증·이중부정·모호 표현 감점 | 코드 완료, 실제 LLM 채점 결과로는 미검증 |
| 고객별 음성 (Azure 서버 TTS + 브라우저 음성) | 코드 완료, **Azure 키 없음** → 브라우저 음성으로 시연 |
| 금감원 공시 적금·예금 동기화 | 코드 완료, 실제 응답 미검증 |
| 설계 다이어그램 4종 + 설계 PDF | 완료 (12/15 구현 기준) |
| 최종 UI (화이트 & 청록 테마) | 완료 |
| 배포·운영 보안 | **미착수** |
| 발표 시연 리허설 | **미착수** |

## 1. 실행 방법

### Windows (가장 쉬움)
`13-pjt\start-windows.cmd`를 더블클릭합니다. Python 3.11 이상과 첫 실행 때 인터넷이 필요합니다. 가상환경(.venv) 생성, 패키지 설치, DB 마이그레이션 후 http://127.0.0.1:8000 에서 열립니다.

### 직접 실행
```sh
cd 13-pjt
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

- 데이터(DB, 로컬 키)는 `13-pjt/var/`에 생깁니다(`DATA_DIR`로 변경 가능). 압축본에는 포함되어 있지 않으며 첫 실행 때 새로 만들어집니다.
- **시연 브라우저는 Microsoft Edge를 권장합니다.** 이유는 6장 참고.

### 발표 시연 흐름
첫 화면 → 발표 시연 → 1번 고객(강재민, 보이스피싱 의심 송금)에게 연락 경위를 묻고 응대 → 상담 마치기 → 2번 고객(윤정희, 적금 최고금리 오해)에게 기본금리와 최고금리 차이 설명 → 보고서에서 실제 입력 문장과 개선 항목 확인.

## 2. 환경변수 (키는 절대 저장소에 넣지 않기)

`.env.example`에 이름만 있습니다. 실제 값은 **Windows 사용자 환경변수** 또는 로컬 `.env`(커밋 금지, .gitignore 처리됨)에만 둡니다. 서버 환경변수가 `.env`보다 우선합니다. 키를 채팅, 문서, Vue 코드에 붙이지 마세요.

| 변수 | 용도 | 비어 있으면 |
|---|---|---|
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | 고객 대화·힌트·평가에 외부 LLM 사용 (OpenAI Chat Completions 호환, SSAFY GMS 포함) | 로컬 규칙 기반으로 동작 |
| `LLM_TIMEOUT` (5–50초, 기본 35), `LLM_JSON_MODE` (0/1) | LLM 호출 제한 시간, JSON 모드 | 기본값 |
| `LLM_DAILY_CALLS` (기본 100) | 하루 외부 호출 한도 (LLM + 음성 공용) | 100 |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` (예: `koreacentral`) | 고객 8명 각자 다른 Azure 음성 | 브라우저 음성 |
| `FSS_API_KEY` | 금감원 적금·예금 공시 동기화 (`manage.py sync_savings`) | 동기화 안 함 |
| `BR_INPUT_PER_M`, `BR_OUTPUT_PER_M`, `BR_SPEECH_PER_M`, `BR_DAILY_COST` | 비용 추정·일일 비용 상한 | 0 (추정 안 함) |
| `BANKROLE_ENV`, `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `BANKROLE_SSL_REDIRECT`, `BANKROLE_HSTS_SECONDS`, `DATA_DIR` | 운영 배포 설정 | 로컬 개발 설정 |

설정 점검: `python manage.py check` (bankrole.W001–W006 경고), `python manage.py check_services` (실제 외부 호출로 연결 확인).

## 3. 코드 구조

| 파일 또는 폴더 | 역할 |
|---|---|
| `bankrole/settings.py`, `middleware.py`, `urls.py` | 로컬·운영 설정, 응답 보호, URL |
| `training/views.py` | 계정, 상태, 사전, 상담 시작·행동·음성·조회 API. 외부 실패 → 한국어 오류(`ai_error`, `speech_fallback`) |
| `training/models.py` | Profile, Shift(JSON 상담 기록), Scenario, Passage, RequestBudget, FinancialTerm |
| `training/catalog.py` | 상황 10개, **고객 8명 정의(`CUSTOMERS`: 이름·성별·연령대·말투)** |
| `training/simulation.py` | 난이도, 성향 5종, 선택지, 이해도, 로컬 채점 보정(이중부정·의무 표현·모호 표현) |
| `training/engine.py` | 고객 대화, 힌트, 구절 검색, 평가, 추천 용어, LLM 호출과 실패 분류(`AIServiceError`) |
| `training/speech.py` | **고객별 음성 매핑(`CAST`)**, SSML 생성, Azure 호출, 실패 분류(`SpeechError`) |
| `training/usage.py` | 일일 호출량·비용 관리 |
| `training/checks.py` | 설정 점검 경고 W001–W006 |
| `training/management/commands/` | `check_services`(연결 확인), `trial_ai`(실제 LLM 시험 상담), `sync_savings`(공시 동기화) |
| `training/templates/training/index.html` | Vue 화면 (Django `{% verbatim %}` 안) |
| `training/static/training/desk.js` | 화면 로직, 음성 재생·브라우저 음성 선택, 초안 복원, 검색 |
| `training/static/training/desk.css` → `studio.css` → `counter.css` | 스타일 (이 순서로 덮어씀. 최종 테마는 `counter.css` 맨 아래 "라이트 테마" 블록) |
| `training/static/training/people/<n>-<표정>.webp` | 고객 8명 × 표정 3종 |
| `training/fixtures/financial_terms.json`, `tools/build_terms.py`, `docs/financial-data.md` | 용어 866건 데이터와 출처·정제 기준 |
| `docs/*.svg`, `docs/BankRoleplay-Design-v4.1.pdf`, `tools/build_design.py` | 설계 다이어그램 6장과 PDF |
| `tools/check_*.py` | Playwright 브라우저 검사 5종 |

## 4. 지켜야 할 제품 규칙

- 다음 고객, 정답, 고객 속마음을 미리 보여 주지 않는다. 추천 용어·힌트도 사용자가 눌렀을 때만.
- 턴 수로 상담을 강제 종료하거나 사용자 발화를 끊지 않는다. 사용자가 직접 마칠 때까지 이어진다.
- 힌트 열람은 감점하지 않는다.
- 화면(CSS/HTML) 변경과 백엔드 변경은 커밋을 나눈다. UI 변경에서 `desk.js` 기능, Vue 디렉티브, DOM id, 테스트 선택자는 바꾸지 않는다.
- 용어 866건을 "실상담 500건", "금융상품 500개", "AI 학습 데이터"로 소개하지 않는다.
- 실제 키로 검증하기 전에는 로컬 시연을 "실시간 생성형 AI"로 소개하지 않는다. 입력에는 가상 정보만 쓴다.

## 5. 12/11 이후 작업 이력 (커밋 순)

| 커밋 | 내용 |
|---|---|
| `0f65773` | 공시 동기화가 공시 시작일을 ISO 날짜로 저장하고 다시 읽어 검증 |
| `5ef733c` | 외부 API 실패를 timeout/auth/quota/server/network/request/format으로 분류, 화면에 한국어 안내(504/503/502). 설정 점검 W001–W006, `check_services` |
| `d1c7795`, `7ec1d7b`, `d0ed76b` | "추천 용어 보기": 누를 때만 현재 상황 관련 용어 최대 3개, 다음 답변 후 숨김 |
| `36fbfa8` | 채점 근거가 실제 행원 발화에 있는지 검증, 이중부정·의무 표현·모호 표현 감점, 보정 상한 0.2 |
| `825ba30` | `.env.example` 설명 |
| `f203562` | 설계 다이어그램(유스케이스·ERD·클래스·시퀀스) 구현 기준 갱신 |
| `03f093b` | `manage.py trial_ai`: 실제 LLM으로 시험 상담 한 번 (키 출력 안 함) |
| `89ae947`, `13d3389`, `f0323a9` | 몰입형 창구 UI: 상단 HUD, 이해도 게이지, 음파, 3단 배치(1280–1920 스크롤 없음), 용어 사전 기본 펼침 |
| `da0d347`, `ab308bb` | 다크 테마 시안 2종 (최종 채택 안 됨, 이력만) |
| `fedc25c` | **최종 테마**: 화이트 & 청록 미니멀 (#F5F7F8 배경, 테두리 없는 흰 카드, #0D9488 강조) |
| `5e9d08b` | 고객별 Azure 음성 + SSML 운율, 실패 시 브라우저 음성으로 넘기는 응답 |
| `3065084` | 브라우저 음성: 늦게 로드되는 음성 대기, 성별 매칭, 고객별 음높이·속도, 겹침 방지 |
| `8af5593` | 같은 성별 안에서는 가장 품질 좋은 음성만 사용, README에 Edge 권장 |

## 6. 고객 음성

### 서버 음성 (Azure 키가 있을 때)
`training/speech.py`의 `CAST`. 연령대로 기본 속도·음높이를 정하고, 성향과 상황으로 조금 보정합니다(합계 rate ±10%, pitch ±5% 이내). 고객이 '차분' 상태가 되면 상황 보정이 빠집니다.

| 고객 | 성별/연령 | Azure Voice | rate / pitch |
|---|---|---|---|
| 윤정희 | 여성 · 70대 | SoonBok | −6% / −2% |
| 강재민 | 남성 · 20대 | Hyunsu | +4% / +2% |
| 김현정 | 여성 · 30대 | YuJin | +3% / +2% |
| 박상호 | 남성 · 50대 | BongJin | −2% / −3% |
| 김미영 | 여성 · 50대 | SunHi | −3% / −3% |
| 오준석 | 남성 · 40대 | GookMin | +1% / −2% |
| 서지안 | 여성 · 20대 | JiMin | +4% / +3% |
| 문도현 | 남성 · 30대 | InJoon | +1% / +2% |

성향 보정: 의심 많음 −3/−1, 금융 전문가 +2/−1, 술 마신 고객 −7/−2, 유튜브 맹신 +4/+2, 말이 적은 고객 −4/−2. 상황 보정: 급한 송금 +5/+2, 수수료 민원 +3/+2, 반복 항의 +2/+1.

Azure Speech 무료 등급(F0)은 신경망 음성 월 50만 자 무료입니다. 발급 방법: Azure Portal → Speech 리소스 생성(가격 계층 **Free F0**, 지역 Korea Central) → 키 및 엔드포인트의 KEY 1 → 환경변수 `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION=koreacentral` → `python manage.py check_services --only speech`.

### 브라우저 음성 (현재 시연 방식, Azure 키 없음)
개발 PC의 Windows 한국어 음성은 Heami(여성) 하나뿐이었습니다. 브라우저에 따라 결과가 다릅니다.

| 고객 | Edge (권장) | Chrome |
|---|---|---|
| 남성 4명 | InJoon(남성 자연 음성) | Google 한국의(여성)를 낮춘 소리 |
| 여성 4명 | SunHi(여성 자연 음성) | Google 한국의(여성) |

고객마다 음높이(0.88–1.12)와 속도(0.90–1.08)를 다르게 줍니다. Edge 자연 음성은 인터넷이 필요하며, 끊기면 Heami로 읽습니다. **아직 아무도 실제 소리를 들어 보지 않았습니다.**

## 7. 테스트

```sh
python manage.py makemigrations --check --dry-run
python manage.py test                       # 62개 통과 (12/15)
python -m pip install playwright
python -m playwright install chromium
# 비어 있는 별도 DATA_DIR로 서버를 띄운 뒤 (검사가 기록과 계정을 만듦)
python tools/check_desktop.py 8000          # 상담 전체 흐름, 보고서, 재도전, 삭제, 가입
python tools/check_dictionary.py 8000       # 용어 검색, 상담 복귀, 초안 복원
python tools/check_terms.py 8000            # 추천 용어 (누를 때만, 최대 3개)
python tools/check_concurrency.py 8000      # 게스트 8명 동시, 타인 기록 접근 차단
python tools/check_voice.py 8000            # 음성 대기·성별 매칭·겹침 방지·서버 실패 대체
```
12/15 기준 모두 통과. 브라우저 검사는 Linux의 Google Chrome으로 실행했습니다(`BROWSER_BIN`으로 브라우저 경로 지정 가능). 화면 확인용 스크린샷이 필요하면 `PREVIEW_DIR` 지정.

## 8. 남은 일 (우선순위 순)

### 1) 실제 LLM 연결 확인 — 최우선
SSAFY GMS 키를 Windows 사용자 환경변수에 넣습니다(`LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`은 GMS 안내값). 새 PowerShell에서:
```powershell
.venv\Scripts\python.exe manage.py check_services --only llm
.venv\Scripts\python.exe manage.py trial_ai
```
확인할 것: 고객 응답이 자연스러운지, 지연 시간, JSON 형식 오류(`format`) 여부. 오류가 나면 `LLM_JSON_MODE=1` 또는 `LLM_TIMEOUT` 조정. 개발 작업 환경에서는 gms.ssafy.io 접속이 막혀 있어 이 단계를 실행하지 못했습니다.

### 2) 실제 LLM 채점 결과 점검
같은 상황에서 좋은 답변과 나쁜 답변을 넣어 보고서 점수 차이, 인용한 근거 문장이 실제 발화와 맞는지 확인. 이중부정("안 되는 건 아니에요")과 모호 표현("아마", "대충")이 감점되는지 표본 확인.

### 3) 고객 목소리 실청취
Edge에서 발표 시연을 열어 강재민(InJoon) → 윤정희(SunHi) 목소리 확인. '고객 목소리 설정'의 자동 추천에 `Microsoft InJoon Online (Natural)`이 보이면 정상. 어색한 고객은 `speech.py`의 `CAST` 한 줄만 바꾸면 됩니다.

### 4) 금감원 공시 실제 수신
`FSS_API_KEY` 설정 후 `python manage.py sync_savings`, 저장된 공시 기준일을 원문과 대조.

### 5) 배포와 운영 보안
배포처(SSAFY 서버 등) 결정 필요. `BANKROLE_ENV=production`, 50자 이상 난수 `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, 지속 저장 `DATA_DIR`, HTTPS·프록시, 백업. Dockerfile 포함. 로그인 실패 제한이 프로세스 메모리 기반이라 여러 프로세스 운영 시 공유 캐시 필요.

### 6) 발표 리허설
발표 PC에서 Edge, 마이크 권한, 네트워크, 로컬 복구(키 없이도 시연 가능) 확인.

### 선택 작업
- `counter.css`에 테마를 세 번 바꾸며 남은, 쓰이지 않는 다크 규칙 정리 (화면 영향 없음, 마지막에).
- 고객별 말투(`CUSTOMERS.manner`)를 LLM 고객 프롬프트에도 반영하면 글과 목소리의 성격이 더 일치합니다(미구현).

## 9. 데이터 출처 (용어 866건)

공공데이터포털 세 기관 원본 1,208행에서 업무 연관성이 낮거나 설명이 부족한 321행을 제외하고 중복 21행을 제거. 우체국금융개발원 710개(기준일 2026-09-17), 예금보험공사 62개(2022-08-25), 재정경제부 94개(2024-09-05). 기존 직접 작성 풀이 20개는 별도. 학습용 참고 자료이며 AI 평가 근거로 쓰지 않습니다. 자세한 재현 방법은 `docs/financial-data.md`.

## 10. 저장소 메모

- 압축본에는 로컬 Git 이력(main)이 포함되어 있습니다. 원격 주소, 사용자 인증정보, 개인 DB(var), 가상환경(.venv)은 포함하지 않습니다. 실제 키는 이력 어디에도 없습니다(테스트용 가짜 값만 있음).
- 이력은 자동 작업 기록이며 팀원 개인 기여로 계산하지 않습니다. SSAFY GitLab 팀 저장소가 있으면 주소와 브랜치를 확인하고 기존 이력을 유지하세요.
- OneDrive 폴더에서 작업하면 동기화 중 git 잠금 파일(`.git/*.lock`)이 남을 수 있습니다. git 명령이 "File exists"로 실패하면 다른 git이 실행 중이 아닌지 확인한 뒤 해당 `.lock` 파일을 지우면 됩니다.

변경할 때는 작은 단위로 구현하고, 무엇을 바꿨는지, 어떤 테스트를 통과했는지, 실제 환경에서 확인하지 못한 부분이 무엇인지 함께 남겨 주세요.
