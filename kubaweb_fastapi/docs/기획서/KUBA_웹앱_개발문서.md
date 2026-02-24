# KUBA 46기 웹앱 개발 문서

> 최종 업데이트: 2026년 1월 29일  
> 작성자: AI 개발 에이전트  
> 노션 정리용 마스터 문서

---

## 📁 프로젝트 구조

```
kubaweb_fastapi/
├── app/
│   ├── main.py                 # FastAPI 앱 엔트리포인트
│   ├── config.py               # 설정 (일정, 점수, 공휴일 등)
│   ├── database.py             # CSV 데이터베이스 유틸리티
│   ├── scoring.py              # 점수 계산 로직
│   ├── auth/                   # 인증 모듈
│   │   ├── dependencies.py     # User 클래스, 의존성
│   │   └── utils.py            # JWT 토큰 처리
│   ├── api/                    # API 라우터 (탭별 관리)
│   │   ├── auth.py             # 인증 (로그인/로그아웃)
│   │   ├── calendar.py         # 캘린더 API
│   │   ├── activities.py       # 활동인증 API
│   │   ├── notices.py          # 공지사항 API
│   │   ├── score.py            # 점수 API
│   │   ├── langex.py           # 🔥 랭익 API (NEW)
│   │   ├── draft.py            # 드래프트 API
│   │   ├── votes.py            # 투표 API
│   │   └── admin.py            # 운영진/조관리 API
│   ├── static/
│   │   ├── css/
│   │   │   └── main.css        # 메인 스타일시트
│   │   └── js/
│   │       ├── app.js          # 메인 앱 로직
│   │       ├── api.js          # API 클라이언트
│   │       └── calendar.js     # 캘린더 모듈
│   └── templates/
│       ├── base.html           # 기본 레이아웃
│       ├── main.html           # 메인 페이지
│       └── components/         # 탭 컴포넌트
│           ├── calendar.html   # 캘린더
│           ├── notices.html    # 공지사항
│           ├── activities.html # 활동인증
│           ├── records.html    # 활동기록
│           ├── langex.html     # 🔥 랭익 (NEW)
│           ├── score.html      # 점수
│           ├── group.html      # 조관리
│           └── draft.html      # 드래프트
├── data/                       # 📂 데이터 저장소 (CSV)
│   ├── users.csv               # 사용자 정보
│   ├── activity.csv            # 활동 기록
│   ├── attendance.csv          # 출석 기록
│   ├── langex_meetings.csv     # 랭익 번개 목록
│   ├── langex_participants.csv # 랭익 참가자
│   ├── langex_buddies.csv      # 외국인 버디 정보
│   ├── langex_cafes.csv        # 카페 정보
│   └── langex_expressions.csv  # 표현 모음
├── docs/기획서/                # 이 문서
├── venv/                       # Python 가상환경
└── requirements.txt            # 의존성
```

---

## 🎯 핵심 기능

### 1. 캘린더 탭
- **월별 캘린더 표시**: 스와이프 또는 버튼으로 월 이동
- **일정 표시**:
  - 공휴일 (빨간색)
  - KUBA 공식 일정 (조원OT, 전체OT, City Tour 등)
  - 학교 일정 (개강, 수강신청, 기말고사 등)
  - 기간 일정 (설 연휴, 중간고사 등) - 테두리로 표시
- **활동 기록 표시**: 색깔 점(dot)으로 표시
  - 🟤 밥조
  - 🟣 미션
  - 🔵 랭익
  - 🟢 주말 조모임
- **날짜 클릭 시 상세 모달**: 해당 날짜의 모든 일정과 활동 표시
- **월별 통계**: 밥조/미션/랭익 횟수

### 2. 공지사항 탭
- **전체/조별 공지 필터**
- **공지 상세 보기**
- **리액션 기능**: 👍 좋아요, 🔥 불 (각각 카운트 표시)
- **새 공지 작성** (운영진 전용)

### 3. 활동인증 탭
- **활동 등록 폼**:
  - 활동 유형: 밥조, 미션, 랭익, 주말 조모임
  - 날짜 선택 (기본값: 오늘)
  - 이벤트 선택 (필수)
  - 같이한 멤버 선택
  - 인증샷 업로드 (선택)
- **활동 목록 표시**

### 4. 활동기록 탭 (Records)
- **월별/주차별 뷰 전환**
- **달력에 활동 표시**
- **월별 통계** (밥조/미션/랭익/조모임)
- **활동 내역 리스트**

### 5. 🔥 랭익 탭 (NEW)
- **랭익 참가**: 열린 번개 목록 조회 및 참가
- **랭익 생성**: 새 번개 모임 생성
- **언어별 필터**: 영어, 일본어, 중국어, 스페인어, 프랑스어
- **랭익이란? 팝업**: 첫 방문 시 설명, "다시 보지 않기" 옵션 (localStorage)
- **참가자 현황**: 한국인/버디 인원 표시

### 6. 점수 탭
- **개인 점수 표시**: 소수점 1자리
- **점수 계산 기준 안내**
- ~~랭킹 표시~~ (제거됨)

### 7. 조관리 탭
- **조원 목록**
- **조장/인사팀/교류팀 배지**
- **조별 공지사항**
- **승인 대기 활동** (조장용)
- **출석 관리** (조장용)

### 8. 드래프트 탭 (NEW - 완전 재구성)
- **데이터 업로드**: CSV/Excel 파일 업로드
- **10가지 선발 기준 설정**:
  1. 🎂 나이
  2. 🏫 학과
  3. ⚧ 성별
  4. 🎓 학번 (입학년도)
  5. 🎮 취미
  6. 🍺 주량
  7. 🧠 MBTI
  8. 🌐 관심 언어
  9. 📚 해외 경험
  10. 💬 지원 동기
- **가중치 슬라이더**: 0~100 조절
- **옵션 선택**: 다양하게/비슷하게/우선순위 등
- **결과 표시**: 순위별 정렬, 내보내기 기능

---

## 🔧 기술 스택

### Backend
- **Framework**: FastAPI (Python 3.12)
- **Server**: Uvicorn
- **Port**: 8502
- **Database**: CSV 파일 기반 (Pandas)

### Frontend
- **HTML/CSS/JavaScript** (바닐라)
- **JavaScript**: ES5 문법 (모바일 호환성)
- **API 통신**: XMLHttpRequest
- **스타일**: CSS 변수 기반 테마

### 배포
- **도메인**: kuba46.art
- **SSL**: Let's Encrypt
- **프록시**: Nginx (8502 → 443)
- **프로세스 관리**: nohup + systemd

---

## 📂 데이터베이스 구조 (CSV 기반)

### 탭별 데이터 파일 매핑

| 탭 | API 파일 | 데이터 파일(들) |
|---|---|---|
| 캘린더 | `calendar.py` | `config.py` (일정 설정) |
| 공지사항 | `notices.py` | `kuba_notices_db.csv`, `kuba_notice_reactions_db.csv` |
| 활동인증 | `activities.py` | `kuba_activity_db.csv` |
| 활동기록 | `activities.py` | `kuba_activity_db.csv` |
| 🔥 랭익 | `langex.py` | `langex_meetings.csv`, `langex_participants.csv`, `langex_buddies.csv`, `langex_cafes.csv`, `langex_expressions.csv` |
| 점수 | `score.py` | `kuba_attendance_db.csv` |
| 조관리 | `admin.py` | `users.csv`, `kuba_activity_db.csv` |
| 드래프트 | `draft.py` | 업로드된 CSV/Excel |
| 투표 | `votes.py` | `kuba_votes_db.csv`, `kuba_vote_responses_db.csv` |

### 주요 데이터 스키마

#### users.csv (사용자)
```csv
이름,조,학번,역할,생성일
홍길동,1조,20210001,조원,2026-01-01
김조장,1조,20200001,조장,2026-01-01
```

#### kuba_activity_db.csv (활동 기록)
```csv
이름,조,유형,날짜,내용,사진,승인상태,승인자,승인일
홍길동,1조,밥조,2026-01-28,점심 모임,/uploads/xxx.jpg,승인,김조장,2026-01-28
```

#### langex_meetings.csv (랭익 번개)
```csv
id,creator_id,creator_type,language,title,description,topic,date,time,location,location_detail,max_korean,max_buddy,status,created_at
abc123,홍길동,korean,영어,일상회화 연습,,일상회화,2026-02-01,14:00,카페 안암동,,5,3,open,2026-01-28 12:00
```

#### langex_participants.csv (랭익 참가자)
```csv
id,meeting_id,user_id,user_name,user_type,joined_at
p001,abc123,홍길동,홍길동,korean,2026-01-28 12:30
p002,abc123,John,John,buddy,2026-01-28 13:00
```

#### langex_buddies.csv (외국인 버디)
```csv
id,name,nationality,languages,student_id,email,registered_at
b001,John Smith,미국,영어,2024E001,john@email.com,2026-01-15
```

---

## 🔐 인증 시스템

### User 클래스 (app/auth/dependencies.py)
```python
class User(BaseModel):
    name: str       # 이름
    group: str      # 조 (1조, 2조, ...)
    role: str       # member, leader, admin
    
    @property
    def is_admin(self) -> bool:
        return self.role == "admin"
    
    @property
    def is_leader(self) -> bool:
        return self.role in ["leader", "admin"]
```

### 의존성 함수
- `get_current_user(request)` → `Optional[User]`
- `require_login(request)` → `User` (없으면 401)
- `require_leader(request)` → `User` (조장 아니면 403)
- `require_admin(request)` → `User` (관리자 아니면 403)

### API에서 사용
```python
@router.get("/my")
async def get_my_score(
    request: Request, 
    user: User = Depends(get_current_user)
):
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    
    # user.name, user.group, user.is_admin 등으로 접근
    score = calculate_score(user.name, user.group)
    return {"score": score}
```

---

## 🐛 해결한 이슈들

### 1. 캘린더 요일 정렬 오류
- **문제**: 1일이 목요일인데 다른 위치에 표시
- **원인**: Python calendar 모듈 기본값이 월요일 시작
- **해결**: `calendar.setfirstweekday(calendar.SUNDAY)` 추가
- **파일**: `app/api/calendar.py`

### 2. 모바일에서 캘린더 미로딩
- **문제**: PC에서는 작동하나 모바일에서 "로딩 중..." 멈춤
- **원인 1**: CSS 문법 오류 (불필요한 `}` 문자)
- **원인 2**: 모던 JavaScript 문법 (fetch, arrow function, const/let)
- **해결**:
  - CSS 오류 수정
  - calendar.js를 ES5 문법으로 완전 재작성
  - fetch → XMLHttpRequest
  - const/let → var
  - arrow function → function
- **파일**: `app/static/css/main.css`, `app/static/js/calendar.js`

### 3. 공지사항 리액션 카운트 미표시
- **문제**: 리액션 버튼 있으나 숫자 안 보임
- **해결**: 버튼에 카운트 span 추가, active 클래스 동적 적용
- **파일**: `app/templates/components/notices.html`

### 4. 활동 기록 이벤트 드롭다운 누락
- **문제**: 필수 이벤트 선택 메뉴 사라짐
- **해결**: HTML에 이벤트 select 요소 복원
- **파일**: `app/templates/components/activities.html`

### 5. 탭 글자 잘림
- **문제**: 모바일에서 "활동...", "드래..." 등 잘림
- **해결**: 
  - 탭 버튼 폰트 크기 증가 (11px → 13px)
  - 패딩 증가 (12px 6px → 14px 10px)
  - 5개 초과 시 스크롤 모드 적용
- **파일**: `app/static/css/main.css`, `app/static/js/app.js`

### 6. 여름방학 표시 숨김
- **요청**: 여름방학 기간 표시 제거
- **해결**: config.py에서 여름방학 항목 주석 처리
- **파일**: `app/config.py`

### 7. User 객체 접근 오류 (2026-01-29)
- **문제**: 점수, 조관리 탭에서 "활동을 불러올 수 없습니다" 오류
- **원인**: `score.py`, `admin.py`에서 User 객체를 dictionary처럼 접근
  - ❌ `user["name"]`, `user.get("is_admin")`
  - ✅ `user.name`, `user.is_admin`
- **해결**: 
  - User 클래스 import 추가
  - 타입 힌트 `dict` → `User` 변경
  - 객체 접근 방식 수정
- **파일**: `app/api/score.py`, `app/api/admin.py`

### 8. 랭익 API NaN 오류 (2026-01-29)
- **문제**: 랭익 번개 목록 API에서 500 에러
- **원인**: CSV 파일의 빈 값이 NaN으로 로드되어 JSON 직렬화 실패
- **해결**: 
  - `load_csv()`에서 `df.fillna('')` 추가
  - 숫자 필드 안전한 변환 로직 추가
- **파일**: `app/api/langex.py`

---

## 📅 일정 데이터 구조

### config.py 주요 설정

```python
# 공휴일 (MM-DD 형식)
HOLIDAYS = {
    "01-01": {"name": "새해", "is_holiday": True},
    "02-16": {"name": "설 연휴", "is_holiday": True},
    # ...
}

# 기간 일정
PERIOD_EVENTS = [
    {"name": "조원면접", "start": "2026-02-02", "end": "2026-02-06", "type": "kuba", "color": "#8B2635"},
    {"name": "중간고사", "start": "2026-04-20", "end": "2026-04-24", "type": "exam", "color": "#6C757D"},
    # ...
]

# KUBA 공식 일정
OFFICIAL_EVENTS = [
    {"name": "조원OT", "date": "2026-02-20", "type": "OT", "required": True},
    {"name": "전체 OT", "date": "2026-02-26", "type": "OT", "required": True},
    # ...
]
```

---

## 🎨 UI/UX 설계

### 색상 테마
```css
--primary: #8B2635;          /* KUBA 메인 컬러 (버건디) */
--primary-dark: #6B1D28;
--primary-light: rgba(139, 38, 53, 0.1);
--bg-main: #F5F5F5;
--bg-card: #FFFFFF;
--text-primary: #1A1A1A;
--text-secondary: #666666;
```

### 활동 점 색상
```css
.dot-bobjo { background: #8B4513; }      /* 밥조 - 갈색 */
.dot-mission { background: #6B5B95; }    /* 미션 - 보라 */
.dot-langex { background: #0D6EFD; }     /* 랭익 - 파랑 */
.dot-weekend { background: #198754; }    /* 주말모임 - 초록 */
```

### 탭 레이아웃
- 5개 이하: 균등 분할 (flex: 1 1 0)
- 6개 초과: 가로 스크롤 (min-width: 80px, max-width: 120px)

---

## 🚀 서버 운영

### 서버 시작
```bash
cd /home/gksdm/kubaweb_fastapi
./venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8502
```

### 백그라운드 실행
```bash
nohup ./venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8502 > server.log 2>&1 &
```

### 서버 종료
```bash
pkill -f "uvicorn app.main:app.*8502"
```

### 로그 확인
```bash
tail -f /home/gksdm/kubaweb_fastapi/server.log
```

### 캐시 버스팅
CSS/JS 변경 시 `base.html`의 버전 파라미터 업데이트:
```html
<link rel="stylesheet" href="/static/css/main.css?v=20260128a">
```

---

## 📋 TODO / 추후 개발

### 진행 중
- [ ] 외국인 버디 가입 시스템 (학번 기반)
- [ ] 달력 일정 글자 동적 크기 조절
- [ ] 기간 일정 매일 라벨 표시

### 예정
- [ ] 다크모드 토글
- [ ] 투표 기능 완성
- [ ] 출석 체크 완성
- [ ] 푸시 알림
- [ ] 드래프트 결과 내보내기 (CSV/Excel)

### 완료
- [x] 캘린더 기본 기능
- [x] 공지사항 리액션
- [x] 점수 표시 (랭킹 제거)
- [x] 드래프트 Excel 업로드
- [x] 탭 레이아웃 개선
- [x] 모바일 호환성 수정 (ES5)
- [x] 🔥 랭익 탭 구현 (참가/생성)
- [x] 🔥 드래프트 탭 재구성 (10개 기준 설정)
- [x] User 객체 접근 오류 수정
- [x] CSV NaN 값 처리

---

## 🔗 연관 시스템

### 기존 kubaweb (Flask)
- 경로: `/home/gksdm/kubaweb`
- 포트: 8501
- 데이터 파일 공유 (CSV)

### 데이터 파일 위치
```
/home/gksdm/kubaweb/
├── kuba_activity_db.csv        # 활동 기록 (공유)
├── kuba_schedule_db.csv        # 일정 (공유)
├── kuba_notices_db.csv         # 공지사항 (공유)
├── kuba_notice_reactions_db.csv # 리액션 (공유)
├── kuba_votes_db.csv           # 투표 (공유)
├── kuba_attendance_db.csv      # 출석 (공유)
└── data/
    ├── users.csv               # 사용자
    └── draft_*.csv             # 드래프트

/home/gksdm/kubaweb_fastapi/data/
├── langex_meetings.csv         # 랭익 번개 (신규)
├── langex_participants.csv     # 랭익 참가자 (신규)
├── langex_buddies.csv          # 외국인 버디 (신규)
├── langex_cafes.csv            # 카페 정보 (신규)
└── langex_expressions.csv      # 표현 모음 (신규)
```

---

## 📞 문의

- **관리자**: 운영진
- **접속 URL**: https://kuba46.art

