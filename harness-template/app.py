"""교육용 회원가입 및 로그인 프로그램."""

from getpass import getpass

from src.auth import login, signup


def main():
    while True:
        print("\n1. 회원가입  2. 로그인  0. 종료")
        try:
            choice = input("선택: ").strip()
            if choice == "0":
                return
            if choice not in {"1", "2"}:
                print("0, 1, 2 중 하나를 입력하세요.")
                continue
            email = input("이메일: ")
            password = getpass("비밀번호: ")
        except (EOFError, KeyboardInterrupt):
            print("\n종료합니다.")
            return

        if choice == "1":
            if signup(email, password):
                print("회원가입에 성공했습니다.")
            else:
                print("회원가입에 실패했습니다. 입력, 중복 이메일 또는 저장 파일을 확인하세요.")
        elif login(email, password):
            print("로그인에 성공했습니다.")
        else:
            print("로그인에 실패했습니다. 이메일과 비밀번호를 확인하세요.")


if __name__ == "__main__":
    main()
