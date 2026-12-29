"""Check new native dialog calls and stylesheet references in a checkout."""
import re
import subprocess
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
SCOPES = ("static", "templates", "routes")
DIALOG = re.compile(r"(?<![\w$.])(?:(?:window|globalThis)\s*\.\s*)?(?:alert|confirm|prompt)\s*\(")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=CORE).decode("utf-8")


def violations(base):
    patch = git("diff", "--relative", "--no-color", "-U0", base, "HEAD", "--", *SCOPES)
    current = ""
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif current.endswith((".js", ".html", ".py")) and line.startswith("+") and DIALOG.search(line[1:]):
            yield f"{current}: new native dialog"

    added = git("diff", "--relative", "--name-only", "--diff-filter=AR", "-z", base, "HEAD", "--", "static")
    for name in added.split("\0"):
        if not name.endswith(".css"):
            continue
        refs = subprocess.run(
            ["git", "grep", "-l", "-F", "-e", Path(name).name, "HEAD", "--", *SCOPES, "services"],
            cwd=CORE, stdout=subprocess.PIPE, check=False,
        )
        if refs.returncode > 1:
            refs.check_returncode()
        if not any(path != "HEAD:" + name for path in refs.stdout.decode("utf8").splitlines()):
            yield f"{name}: no stylesheet reference"


if __name__ == "__main__":
    failures = list(violations(sys.argv[1]))
    if failures:
        sys.exit("\n".join(failures))
    print("UI change checks PASS")
