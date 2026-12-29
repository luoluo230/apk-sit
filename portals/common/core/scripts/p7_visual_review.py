"""Compare approved P7 screens with unmodified Chrome captures and publish a local review."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

from PIL import Image, ImageChops, ImageStat

HERE = Path(__file__).resolve().parent
REFERENCES = HERE.parents[3] / "docs/design_assets/p7"
GROUPS = {
    "admin": ("01-projects", "01-projects-empty", "01-wizard-1-game", "01-wizard-2-service",
              "01-wizard-3-build", "01-wizard-4-review", "02-pipeline-loading", "02-pipeline-retry",
              "02-pipeline-acceptance"),
    "gm": ("03-gm-players", "03-gm-confirm", "03-gm-paused"),
    "player": ("04-mobile-detail", "04-mobile-download", "04-mobile-retry"),
}
SOURCES = {"admin": "admin", "gm": "gm", "standalone": "gm", "player": "player", "combined": "player"}


def pairs():
    for folder, section in SOURCES.items():
        for name in GROUPS[section]:
            actual = "gm-1440" if name == "03-gm-players" else name
            if name.startswith("01-wizard-"):
                actual = name.rsplit("-", 1)[0]
            yield folder, name + ".png", actual + ".png"


def _starts(length, step):
    end = max(0, length - step)
    return [*range(0, end, max(step // 2, 1)), end]


def _layout_checks(original, browser, standalone, modal):
    # The independent BaaS shell has its own navigation. Compare shared panels
    # at their specified positions, without changing the raw screenshot report.
    if not standalone:
        regions = [("全屏", (0, 0, *original.size), 0)]
    elif modal:
        regions = [("确认框", (428, 152, 1012, 748), 0),
                   ("遮罩左侧", (264, 96, 392, 864), -116),
                   ("遮罩右侧", (1164, 96, 1408, 864), -116)]
    else:
        regions = [("独立工作区", (264, 96, 1408, 864), -116)]
    checks = []
    for label, (x, y, right, bottom), dx in regions:
        size = max(1, (right-x)//6), max(1, (bottom-y)//6)
        target = original.crop((x, y, right, bottom)).resize(size, Image.Resampling.BOX)
        actual = browser.crop((x+dx, y, right+dx, bottom)).resize(size, Image.Resampling.BOX)
        r, g, b = ImageChops.difference(target, actual).split()
        distance = ImageChops.lighter(ImageChops.lighter(r, g), b)
        mean = ImageStat.Stat(distance).mean[0]
        worst, wx, wy = max(
            (ImageStat.Stat(distance.crop((i, j, min(i+16, size[0]), min(j+16, size[1])))).mean[0], i, j)
            for j in _starts(size[1], 16) for i in _starts(size[0], 16)
        )
        checks.append(dict(region=label, mean=round(mean, 3), worst=round(worst, 3),
                           location=[x+dx+wx*6, y+wy*6], passed=mean <= 3 and worst <= 16))
    return checks


def compare(reference, capture, mode=""):
    result = {}
    for kind, path in (("reference", reference), ("capture", capture)):
        if not path.is_file():
            return {"error": f"缺少文件 {path.name}"}
        result[kind + "_sha256"] = sha256(path.read_bytes()).hexdigest()
    with Image.open(reference) as original, Image.open(capture) as browser:
        if original.size != browser.size:
            return {"error": f"尺寸不符 {original.size} / {browser.size}"}
        width, height = original.size
        original, browser = original.convert("RGB"), browser.convert("RGB")
        result["checks"] = _layout_checks(original, browser, mode == "standalone", reference.name == "03-gm-confirm.png")
        r, g, b = ImageChops.difference(original, browser).split()
    delta = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = delta.histogram()
    regions = {"导航": (0, 0, 232, height), "顶栏": (232, 0, width, 64), "内容": (232, 64, width, height)}
    if width <= 232 or height < 64:
        regions = {"内容": (0, 0, width, height)}
    elif width == 390 and height >= 760:
        regions = {"顶部": (0, 0, width, 64), "内容": (0, 64, width, 760), "底栏": (0, 760, width, height)}
    result.update(size=[width, height], changed=width * height - hist[0], bbox=delta.getbbox(),
                  max_channel_delta=max(i for i, count in enumerate(hist) if count),
                  regions={k: sum(delta.crop(box).histogram()[1:]) for k, box in regions.items()})
    return result


def review(root):
    dest = root / "reference"
    dest.mkdir(parents=True, exist_ok=True)
    rows = []
    for folder, name, actual in pairs():
        ref = REFERENCES / name
        capture = root / folder / actual
        try:
            metrics = compare(ref, capture, folder)
            if ref.is_file():
                shutil.copyfile(ref, dest / name)
        except OSError as error:
            metrics = {"error": f"{name} 无法读取 {type(error).__name__}"}
        rows.append(dict(mode=folder, name=name, actual=actual, **metrics))
    commit = os.getenv("GITHUB_SHA") or subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    report = dict(commit=commit, timestamp=datetime.now(timezone.utc).isoformat(), screens=rows)
    data = json.dumps(report, indent=2, ensure_ascii=False)
    (root / "visual-review.json").write_text(data, encoding="utf8")
    template = (HERE / "p7_visual_review.html").read_text("utf8")
    (root / "visual-review.html").write_text(template.replace("null /*REPORT*/", data.replace("<", r"\u003c")), encoding="utf8")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--require-exact", action="store_true")
    args = parser.parse_args()
    rows = review(args.root)
    drift = [row for row in rows if row.get("changed")]
    errors = [row["error"] for row in rows if "error" in row]
    print(f"Compared {len(rows)} captures, {len(drift)} with differing pixels, {len(errors)} invalid")
    for error in errors:
        print(error)
    failures = [(row["mode"], row["name"], c) for row in rows for c in row.get("checks", []) if not c["passed"]]
    for failure in failures:
        print("Visual mismatch", *failure)
    if errors or failures or (args.require_exact and drift):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
