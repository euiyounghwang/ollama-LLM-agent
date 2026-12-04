# Git
<i>Git
- 가장 최근 커밋 1개를 로컬에서 완전히 삭제 (수정했던 파일 내용도 모두 되돌아감)
git reset --hard HEAD^

- 수정했던 코드 내용만 로컬에 남겨두고 커밋 이력만 지우고 싶다면 --hard 대신 --soft를 사용하세요 (git reset --soft HEAD^)

- 원격 저장소(GitHub 등)에 강제로 덮어쓰기
git push -f origin <브랜치명>

- Git Branch Manage
    - git branch -d 브랜치명
    - git push origin --delete 브랜치명