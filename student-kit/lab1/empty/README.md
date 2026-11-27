# 모아 로그인

Python 3.10 이상으로 실행하는 로컬 로그인 앱입니다. 외부 패키지나 계정 설정이 필요하지 않습니다.

```sh
python3 server.py
```

브라우저에서 http://localhost:8000 에 접속한 뒤 **회원가입**으로 계정을 만드세요. 가입하면 자동으로 로그인됩니다. 다른 포트는 `PORT=8001 python3 server.py`로 지정합니다.

- 이메일·비밀번호 회원가입, 로그인, 로그아웃, 새로고침 후 세션 유지
- 이메일 대소문자 통합, 입력 검증, 중복 가입·인증 오류 안내
- PBKDF2-HMAC-SHA256 600,000회와 개별 무작위 salt로 비밀번호 저장
- 7일 세션, HttpOnly·SameSite=Lax 쿠키, 서버에는 세션 토큰의 SHA-256 해시만 저장
- 로그아웃 시 서버 세션 삭제, 로그인 시 현재 세션 교체
- 출처 및 커스텀 헤더 검사, IP별 10분당 15회 가입·로그인 요청 제한
- 데이터는 `data/auth.sqlite3`에 저장되며 Git에서 제외됩니다.

## 테스트

```sh
python3 -m unittest discover -s tests -v
```

## 범위

이 앱은 로컬 실행용으로 `127.0.0.1`에만 바인딩됩니다. Python `http.server`는 [공식 문서](https://docs.python.org/3/library/http.server.html)에서도 운영 환경용으로 권장하지 않습니다. 공개 서비스로 배포하려면 운영용 웹 프레임워크·서버로 이전하고 HTTPS 및 Secure 쿠키, 외부 저장소 기반 요청 제한을 적용해야 합니다. 이메일 소유권 확인, 비밀번호 재설정, 소셜 로그인은 포함하지 않습니다. 비밀번호 해시는 Python의 [hashlib 문서](https://docs.python.org/3/library/hashlib.html#key-derivation)에 설명된 PBKDF2를 사용합니다.
