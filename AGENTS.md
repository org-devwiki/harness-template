# AGENTS.md

<!-- devwiki101_harness:start -->
## 중앙 에이전트 규칙

작업을 시작할 때 프로젝트 루트에서 아래 명령을 실행하고 출력된 중앙 지침과 Git 정책을 읽는다.
작업 브랜치가 중앙 정책과 다르거나 조회가 실패하면 상태를 먼저 알린다.
요구 리뷰·작업지시에는 중앙 README의 `harness guide plan`을,
구현에는 `harness guide implement`를 사용한다. 셸 함수 없이 읽으려면 아래 마지막
`git show`에 `.agents/skills/plan/SKILL.md`, `.agents/skills/plan/template.md` 또는
`.agents/skills/implement/SKILL.md`를 같은 커밋의 파일 경로로 추가한다.

```sh
(
  set -eu
  git status --short --branch
  source_url=$(python3 -c 'import json; print(json.load(open(".harness.json", encoding="utf-8"))["source"])')
  branch=$(python3 -c 'import json; print(json.load(open(".harness.json", encoding="utf-8"))["branch"])')
  git check-ref-format "refs/heads/$branch"
  policy_git=$(mktemp -d)
  trap 'rm -rf -- "$policy_git"' EXIT
  git init -q --bare "$policy_git"
  git -C "$policy_git" fetch -q --depth=1 --no-tags -- "$source_url" "refs/heads/$branch"
  revision=$(git -C "$policy_git" rev-parse --verify 'FETCH_HEAD^{commit}')
  printf '
중앙 정책 커밋 %s
' "$revision"
  git -C "$policy_git" show "$revision:AGENTS.md" "$revision:git-policy.yml"
)
```
<!-- devwiki101_harness:end -->

## 자료 관리 범위

중앙 하네스 연결과 작업 문서 경로는 이 저장소의 관리 작업에 적용한다.
강의·학생 실습 자료 안의 지침과 예제 구조는 각 자료의 안내를 따른다.
