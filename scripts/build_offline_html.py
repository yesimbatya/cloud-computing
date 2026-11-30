"""Build the offline HTML copy of the dashboard: one file, real data inlined, no server needed.

    python -m scripts.build_offline_html                 # data as of the newest filing
    python -m scripts.build_offline_html --as-of 2008-10-15 --out dist/crisis.html
"""
from __future__ import annotations

import argparse
import base64
import json
import re
from pathlib import Path

from app.adil.data import META_FILE, build_view, load_bundle

WEB = Path(__file__).resolve().parents[1] / "app" / "adil" / "web"
ICONS = ["magnifying-glass", "sun-horizon", "squares-four", "list-bullets", "diamond", "plus", "check", "arrow-right", "arrow-left"]


def _icon(name: str) -> str:
    svg = (WEB / "icons" / f"{name}.svg").read_text()
    return svg.replace("<svg ", '<svg aria-hidden="true" ', 1)


def build(as_of=None) -> str:
    bundle = load_bundle()
    if as_of is None:  # the same default demo date as the Streamlit app
        as_of = json.loads(META_FILE.read_text()).get("_demo_date", {}).get(bundle.data_dir.name)
    view = build_view(bundle, as_of)
    css = (WEB / "charts.css").read_text()
    css = re.sub(r"url\(fonts/([^)]+)\)", lambda m: "url(data:font/woff2;base64," + base64.b64encode((WEB / "fonts" / m.group(1)).read_bytes()).decode() + ")", css)
    icons = {n: _icon(n) for n in ICONS}
    page = (WEB / "offline.html").read_text()
    for n in ICONS:
        page = page.replace(f"<!--I:{n}-->", f'<span class="ico">{icons[n]}</span>')
    js_safe = lambda s: s.replace("</script", "<\\/script")
    page = (page.replace("/*CHARTS_CSS*/", css).replace("/*APP_CSS*/", (WEB / "app.css").read_text())
            .replace("<!--LABEL-->", view["label"])
            .replace("/*VIEW*/", js_safe(json.dumps(view, separators=(",", ":"))))
            .replace("/*ICONS*/", json.dumps(icons))
            .replace("/*CHARTS_JS*/", js_safe((WEB / "charts.js").read_text()))
            .replace("/*APP_JS*/", js_safe((WEB / "app.js").read_text())))
    return page


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--as-of", default=None)
    p.add_argument("--out", type=Path, default=Path("dist/8k-impact-engine-offline.html"))
    a = p.parse_args(argv)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(build(a.as_of))
    print(f"wrote {a.out} ({a.out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
