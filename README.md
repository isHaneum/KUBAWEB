# KUBAWEB — KOrazy 46th KUBA Buddy Assistant

**46기 고려대학교 버디 어시스턴트 웹 플랫폼**

Built with FastAPI · Uvicorn · Jinja2 · Vanilla JS · CSV-backed data

---

## 주요 기능

| 탭 | 기능 |
|---|---|
| **Buddy** | 버디 매칭, 버디 정보 조회 |
| **Groups** | 조원 관리, 출석 관리, 활동 내역, 활동 승인, 가/감점, 버디 관리 |
| **Activities** | 활동 기록 등록 및 승인, 활동 추천 |
| **Schedules** | 공식 행사 · 주말 조모임 일정 관리 |
| **Score** | 조원 점수 조회 및 집계 |
| **Community** | 자유 게시판, 쿠밀리티(커뮤니티), 랭귀지 익스체인지 |
| **Notices** | 공지사항 (중요 공지 상단 고정) |
| **Games** | 사다리타기, 룰렛, 농구, 탑쌓기, 고스트 (AI 대전) |
| **Korean** | 한국어 퀴즈 |
| **KUpid** | 익명 매칭 (Kuba Cupid) |
| **ISF** | ISF 행사 티켓 관리 |
| **Admin** | 전체 조원 관리, 분석, 설문, 면접·드래프트 |
| **Hoi** | AI 챗봇 (Gemini 기반) |
| **Profile** | 프로필 관리 |

---

## 기술 스택

- **Backend** : FastAPI 0.109 · Uvicorn 0.27 · Python 3.11+
- **Templates** : Jinja2 3.1 · Vanilla HTML/CSS/JS (PWA 지원)
- **Auth** : JWT (python-jose) · PBKDF2-SHA256 비밀번호 해싱
- **Data** : Pandas CSV (원자적 쓰기 + mtime 캐시)
- **Push** : Web Push (pywebpush + VAPID)
- **AI** : Google Gemini API (gemini-2.5-flash)

---

## 프로젝트 구조

```
kubaweb_fastapi/          ← FastAPI 프로젝트 루트
├── app/
│   ├── main.py           ← FastAPI 앱 진입점
│   ├── config.py         ← 환경 설정 (경로, 시크릿 키 등)
│   ├── database.py       ← CSV load/save (mtime 캐시, 원자적 쓰기)
│   ├── scoring.py        ← 점수 계산 로직
│   ├── api/              ← API 라우터
│   │   ├── admin.py      ← 관리자 기능 (조원 관리, 비밀번호 초기화 등)
│   │   ├── activities.py · schedules.py · score.py · notices.py
│   │   ├── buddy_matching.py · langex.py · community.py · kubammunity.py
│   │   ├── games.py · ghost_game.py · korean_quiz.py
│   │   ├── kupid.py · isfl_ticket.py · interview.py · draft.py
│   │   ├── hoi.py · profile.py · push.py · analytics.py
│   │   └── ...
│   ├── auth/
│   │   ├── routes.py     ← 로그인 / 로그아웃
│   │   ├── utils.py      ← hash_password / verify_password / JWT
│   │   └── dependencies.py
│   ├── templates/
│   │   ├── main.html     ← SPA 셸 (탭 네비게이션)
│   │   ├── login.html
│   │   └── components/   ← 탭별 Jinja2 컴포넌트
│   └── static/           ← CSS · JS · 아이콘 · manifest.json · sw.js
├── data/                 ← CSV 데이터 (gitignore 권장)
├── uploads/              ← 업로드 이미지
├── requirements.txt
├── run_dev.sh            ← 개발 서버 (포트 8503, --reload)
├── run_prod.sh           ← 프로덕션 서버 (포트 8502)
└── fastapi-kuba.service  ← systemd 서비스 유닛
```

---

## 로컬 실행

```bash
# 1. 의존성 설치
cd kubaweb_fastapi
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. 개발 서버 (포트 8503, auto-reload)
bash run_dev.sh

# 3. 프로덕션 서버 (포트 8502)
bash run_prod.sh
```

접속: `http://localhost:8503` (dev) / `https://kuba46.art` (prod)

---

## 서비스 관리 (systemd)

```bash
# 재시작
pkill -f "uvicorn app.main:app"   # systemd Restart=always 로 자동 재시작

# 상태 확인
sudo systemctl status fastapi-kuba
sudo journalctl -u fastapi-kuba -f
```

---

## 환경 변수

| 변수 | 설명 |
|---|---|
| `KUBA_ENV` | `development` / `production` |
| `KUBA_GEMINI_API_KEYS` | Gemini API 키 (`,` 구분) |
| `KUBA_LEADER_JOIN_CODE` | 조장 가입 코드 |
| `KUBA_MEMBER_JOIN_CODE` | 조원 가입 코드 |

또는 `~/.config/kubaweb_fastapi/join_codes.env` 파일에서 로드.

---

## 권한 체계

| 역할 | 권한 |
|---|---|
| `admin` / 슈퍼유저 (유한음·박효빈) | 전체 조 조회, 조원 비밀번호 초기화 |
| `leader` (조장) | 본인 조 조원 관리, 출석·점수 수정 |
| `조원` | 프로필·활동·게임·커뮤니티 |
| `buddy` | 버디 전용 기능 |
