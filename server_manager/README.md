# KUBA 서버 관리자

Windows에서 KUBA 운영 서버를 상태 확인하고 재시작하는 작은 데스크톱 앱입니다.

## 실행

프로젝트 루트의 `KUBA_Server_Manager.cmd`를 더블클릭합니다. 런처는
`outputs/KUBA_Server_Manager.exe`를 우선 사용하고, 실행 파일이 없으면 설치된 Python으로
원본 앱을 엽니다. WSL Ubuntu가 설치된 현재 운영 PC를 기준으로 합니다.

앱은 다음 세 항목을 확인합니다.

- WSL systemd의 `fastapi-kuba` 서비스 상태와 Main PID
- WSL 내부 `http://127.0.0.1:8502/health` 응답
- 외부 `https://kuba46.art/health` 응답과 지연 시간

`서버 재시작`은 확인 대화상자 후 현재 Main PID를 종료합니다. systemd의 `Restart=always`
정책으로 새 프로세스가 시작되며, 앱은 내부·외부 헬스 체크가 모두 정상으로 돌아올 때까지 최대
60초 동안 기다립니다. 서비스가 비활성 상태이면 systemd start를 시도합니다.

## 터미널 점검

GUI를 열지 않고 상태만 JSON으로 확인할 수도 있습니다.

```powershell
python server_manager/kuba_server_manager.py --check
```

재시작과 복구 확인:

```powershell
python server_manager/kuba_server_manager.py --restart
```
