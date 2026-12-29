"""Compare paired 1440×900 captures. No exclusions, rescaling or approval threshold."""
import argparse
import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from layout import OUT

SCREENS = dict(users=19, members=30, settings=16, approval=1, audit=2, tasks=34, messages=9,
               reports=13, analytics=None, docs=39, editor=18, ops=31, actions=20, diagnostics=27, governance=24)

DIFFERENCE = """async () => {
    const images = Array.from(document.images);
    await Promise.all(images.map(i => i.decode()));
    const pixels = images.map(img => {
        if(img.naturalWidth !== 1440 || img.naturalHeight !== 900) throw Error("Wrong viewport");
        const canvas = document.createElement("canvas");
        canvas.width = 1440;
        canvas.height = 900;
        const c = canvas.getContext("2d");
        c.drawImage(img, 0, 0);
        return new Uint32Array(c.getImageData(0, 0, 1440, 900).data.buffer);
    });
    const counts = {sidebar:0, header:0, body:0};
    for(let i = 0; i < pixels[0].length; i++){
        if(pixels[0][i] !== pixels[1][i]){
            const area = i%1440 < 232 ? "sidebar" : i < 1440*64 ? "header" : "body";
            counts[area]++;
        }
    }
    return counts;
}"""


def source(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def compare(matrix, analytics, target, populated=None):
    target.mkdir(parents=True, exist_ok=True)
    results = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 2904, "height": 952})
        captures = [(key, key, matrix / f"surface-{index}-1440.png" if index is not None else analytics)
                    for key, index in SCREENS.items()]
        for folder in populated or []:
            count = len(captures)
            for name, index in SCREENS.items():
                capture = folder / ("analytics-populated.png" if name == "analytics" else f"surface-{index}-1440.png")
                if capture.is_file():
                    if any(key == name + "-populated" for key, _, _ in captures):
                        raise ValueError(f"Duplicate supplemental capture for {name}")
                    captures.append((name + "-populated", name, capture))
            if len(captures) == count:
                raise ValueError(f"No supplemental captures found in {folder}")
        for key, reference, actual in captures:
            ref = OUT / f"p7-platform-{reference}-reference.png"
            board = target / f"{key}.html"
            board.write_text(
                '<!doctype html><meta charset="utf-8"><style>body{margin:0;display:flex;gap:24px;'
                'background:#162440;color:white;font:18px/52px Microsoft YaHei}img{display:block}</style>'
                f'<div>　设计稿　/　{key}<img src="{source(ref)}"></div>'
                f'<div>　Chrome 实测　/　{key}<img src="{source(actual)}"></div>', encoding="utf8")
            page.goto(board.resolve().as_uri())
            results[key] = page.evaluate(DIFFERENCE)
            page.screenshot(path=target / f"{key}.png")
        browser.close()
    (target / 'counts.json').write_text(json.dumps(results, indent=2), encoding="utf8")
    for name, counts in results.items():
        print(name, sum(counts.values()), "different pixels")
    return int(any(sum(counts.values()) for counts in results.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("matrix", type=Path)
    parser.add_argument("analytics", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--populated", type=Path, action="append", help="Also compare additional populated states at 1440x900")
    args = parser.parse_args()
    raise SystemExit(compare(args.matrix, args.analytics, args.target, args.populated))
