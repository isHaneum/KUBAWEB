# KUBA 47 운영 웹앱

KUBA 47기의 일정, 공지, 활동, 조 운영과 커뮤니티를 관리하는 FastAPI 기반 웹앱입니다.

완료된 면접·드래프트 기능과 중복 스냅샷은 활성 앱에서 분리했습니다. 이전 기수 자료,
지원서 PDF, 운영 백업, 로컬 로그처럼 크거나 민감한 파일은 Git에서 제외되는 `archive/`에만
로컬 보관합니다.

## 구현 범위

- 일정·공지·활동 기록과 승인, 조별 운영, 점수 집계
- 버디 매칭, 프로필, 커뮤니티, 랭귀지 익스체인지
- 관리자 작업, 역할 기반 접근 제어, 가입·로그인·비밀번호 재설정
- Web Push와 설치형 PWA
- Gemini 2.5 Flash 기반 HOI 안내 챗봇: 한국어·영어 응답, 최근 대화 문맥, Google Search
  grounding과 출처 표시, API 장애 또는 키 미설정 시 로컬 FAQ 폴백

## 역할과 해결한 문제

이 저장소에서는 요구사항 정리부터 FastAPI API, Jinja2/JavaScript 화면, CSV 저장 계층,
운영 설정과 기수 전환까지 전 과정을 구현·운영합니다.

- 단일 활성 앱 구조로 정리해 중복 FastAPI 스냅샷, 완료된 면접 기능, 코드 백업을 공개 소스에서 제거
- 운영 데이터와 업로드를 소스 트리 밖으로 분리하고 CSV 갱신에 프로세스 간 잠금과 원자적 교체 적용
- 가입 코드·JWT 키·Gemini 키·VAPID 개인 키를 런타임 시크릿으로 분리하고 코드 내 인증 기본값 제거
- HOI가 답할 수 없는 최신 정보는 추측하지 않고 공식 링크 또는 로컬 FAQ로 안내하도록 제한

정확한 활성 사용자 수는 공개 가능한 집계 근거가 없어 기재하지 않습니다. 운영 지표를 공개할 때는
기간, 집계 기준, 중복 제거 방식을 함께 명시합니다.

## 활성 구조

```text
app/
  api/          기능별 FastAPI 라우터
  auth/         로그인, 가입, 권한
  static/       CSS, JavaScript, PWA, 공용 이미지
  templates/    Jinja2 페이지와 탭 컴포넌트
  config.py     기수, 데이터 경로, 일정, 점수 정책
  database.py   CSV 저장소 접근
  main.py       앱 진입점과 라우터 등록
archive/        Git에서 제외하는 이전 기수·대용량·민감 로컬 자료
data/           로컬 개발 데이터(Git 제외)
uploads/        로컬 업로드(Git 제외)
```

## 실행

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8503 --reload
```

Windows PowerShell에서는 가상환경 활성화 명령으로 `.venv\Scripts\Activate.ps1`을 사용합니다.

## 런타임 데이터

운영 데이터는 소스 트리와 분리합니다. 기본 운영 위치는
`/home/gksdm/kubaweb_data/current`이며 환경변수로 변경할 수 있습니다.

- `KUBA_COHORT` (기본값 `47`)
- `KUBA_DATA_ROOT`
- `KUBA_DATA_DIR`
- `KUBA_UPLOADS_DIR`
- `KUBA_ENV` (`development` 또는 `production`)
- `KUBA_LEADER_JOIN_CODE`
- `KUBA_MEMBER_JOIN_CODE`
- `KUBA_ADMIN_JOIN_CODE`
- `KUBA_SECRET_KEY`
- `KUBA_GEMINI_API_KEYS` (쉼표로 여러 키 지정 가능)

가입 코드와 API 키에는 코드 내 기본값이 없습니다. 운영 환경변수 또는 소스 트리 밖의 런타임
시크릿 파일로만 주입해야 하며, 저장소에 노출된 적이 있는 값은 재사용하지 않습니다.

`KUBA_SECRET_KEY`가 없으면 소스 트리 밖의 런타임 시크릿 디렉터리에 새 키를 생성합니다.
HOI는 Gemini 키가 없거나 API 호출이 실패하면 로컬 FAQ 모드로 동작합니다.

47기 일정과 점수 정책은 확정된 운영안에 맞춰 `app/config.py`에서 갱신해야 합니다.
