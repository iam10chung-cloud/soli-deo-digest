"""진단 스크립트 (Python)

Windows 배치 파일은 인코딩과 줄바꿈에 민감해서 깨지기 쉽습니다.
이 스크립트는 Python으로 쓰여 그런 문제가 없습니다.

    python check-setup.py

아무것도 변경하지 않습니다. 무엇이 있고 무엇이 없는지만 알려줍니다.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

OK = "[OK]  "
BAD = "[없음]"


def line(label: str, ok: bool, note: str = "") -> None:
    mark = OK if ok else BAD
    text = f"  {mark} {label}"
    if note:
        text += f"   {note}"
    print(text)


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)

    print("─" * 52)
    print(" LIFE & 설정 점검")
    print("─" * 52)
    print(f"\n  폴더: {here}\n")

    missing = 0

    # Are we in the right folder at all?
    if os.path.exists("life_digest.py"):
        line("life_digest.py", True)
    else:
        line("life_digest.py", False, "<- 잘못된 폴더")
        print("        주소창이 ...\\repo 로 끝나야 합니다.")
        print("        압축을 풀면 repo 폴더가 한 겹 더 생기는 경우가 있습니다.")
        print("─" * 52)
        return 1

    # The workflow is a dotfolder: Windows hides it by default.
    wf = os.path.join(".github", "workflows", "weekend-digest.yml")
    if os.path.exists(wf):
        line(".github/workflows/weekend-digest.yml", True)
    else:
        line(".github/workflows/weekend-digest.yml", False)
        print("        숨김 폴더가 빠졌습니다. 압축을 다시 푸세요.")
        print("        탐색기: 보기 > 표시 > 숨긴 항목")
        missing += 1

    # Korean font: without it the cover renders as empty boxes.
    font = os.path.join("assets", "fonts", "NanumMyeongjo-Regular.woff2")
    if os.path.exists(font):
        line("assets/fonts/  (한글 폰트)", True)
    else:
        line("assets/fonts/  (한글 폰트)", False, "<- 표지 한글이 네모로 나옵니다")
        missing += 1

    line("lifedigest/  (프로그램)", os.path.isdir("lifedigest"))
    if not os.path.isdir("lifedigest"):
        missing += 1

    # Optional files
    line("cover.txt  (표지 문구 지정)", os.path.exists("cover.txt"),
         "" if os.path.exists("cover.txt") else "(없어도 자동 생성)")
    line("requirements.txt", os.path.exists("requirements.txt"))

    print()

    # git
    git = shutil.which("git")
    if git:
        try:
            ver = subprocess.run([git, "--version"], capture_output=True,
                                 text=True, timeout=10).stdout.strip()
        except Exception:
            ver = "git"
        line(ver, True)
    else:
        line("git", False, "<- https://git-scm.com/download/win")
        missing += 1

    line(".git  (저장소 초기화됨)", os.path.isdir(".git"),
         "" if os.path.isdir(".git") else "(push 스크립트가 만들어 줍니다)")

    print()
    print("─" * 52)

    if missing:
        print(f" 문제 {missing}개. 위 설명을 확인하세요.")
        print("─" * 52)
        return 1

    print(" 다음:")
    print("   bash push-to-github.sh 내아이디")
    print()
    print(" 그다음 GitHub 저장소 Settings → Secrets 에서")
    print("   MAIL_ID / MAIL_PASS / MAIL_TO 등록")
    print("─" * 52)
    return 0


if __name__ == "__main__":
    sys.exit(main())
