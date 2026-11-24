# Security policy

## Secret handling

- 가입 코드, 관리자 초기 비밀번호, JWT 서명 키, Gemini API 키, VAPID 개인 키를 커밋하지 않습니다.
- 운영 비밀값은 환경변수 또는 소스 트리 밖의 런타임 시크릿 파일로 주입합니다.
- `.env*`, `*.pem`, `data/`, `uploads/`, `archive/`는 Git에서 제외합니다.
- 공개 이력에 노출된 값은 삭제만으로 안전해지지 않습니다. 해당 서비스에서 즉시 폐기하고 새 값으로 교체합니다.

## Required production secrets

- `KUBA_SECRET_KEY` 또는 접근 권한이 제한된 `KUBA_SECRET_FILE`
- `KUBA_LEADER_JOIN_CODE`
- `KUBA_MEMBER_JOIN_CODE`
- `KUBA_ADMIN_JOIN_CODE` (관리자 가입 흐름을 사용할 때)
- `KUBA_GEMINI_API_KEYS` (HOI 또는 번역 기능을 사용할 때)

가입 코드가 비어 있거나 설정되지 않은 경우 회원가입 및 가입 코드를 이용한 비밀번호 재설정은
실패하도록 구현되어 있습니다.

## Reporting

민감정보 노출이나 인증 우회 가능성을 발견하면 공개 이슈에 값을 붙이지 말고 저장소 소유자에게
비공개 채널로 알려주세요. 보고에는 영향받는 파일과 커밋, 재현 조건, 예상 영향을 포함해주세요.
