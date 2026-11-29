#!/usr/bin/env python3
"""Build a self-contained HTML report from findings.json and its screenshots.

Usage: python3 make_report.py <report-dir>
       (reads <report-dir>/findings.json, writes <report-dir>/report.html)

findings.json:
{
  "app": "My App", "build": "abc123", "tested_at": "2026-11-29 14:00",
  "platforms": ["macOS 27", "iPhone 17 Pro Simulator"],
  "summary": "One paragraph for the human.",
  "not_tested": ["Voice input: no microphone permission"],
  "screens": [ {"name": "Home", "screenshot": "shots/home.png", "ok": true, "note": ""} ],
  "findings": [ {
      "severity": "serious" | "minor" | "suggestion",
      "screen": "Home", "title": "Total is cut off",
      "steps": ["Open Home", "Switch to large text"],
      "expected": "...", "actual": "...",
      "screenshot": "shots/home-large-text.png",
      "boxes": [ {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.08, "label": "cut off"} ]
  } ]
}
Box coordinates are fractions (0-1) of the screenshot's width and height.
Images are embedded, so report.html can be moved or sent on its own.
"""
import base64
import html
import json
import mimetypes
import sys
from pathlib import Path

SEVERITY = {
    "serious": ("Serious", "#d93025"),
    "minor": ("Minor", "#e8a200"),
    "suggestion": ("Suggestion", "#1a73e8"),
}


def embed(base: Path, rel: str) -> str:
    if not rel:
        return ""
    path = (base / rel).resolve()
    if not path.is_file():
        return ""
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def esc(value) -> str:
    return html.escape(str(value or ""))


def shot(base: Path, rel: str, boxes, color: str) -> str:
    src = embed(base, rel)
    if not src:
        return f'<p class="missing">Screenshot not found: {esc(rel)}</p>' if rel else ""
    marks = []
    for i, b in enumerate(boxes or [], 1):
        try:
            x, y, w, h = (float(b[k]) * 100 for k in ("x", "y", "w", "h"))
        except (KeyError, TypeError, ValueError):
            continue
        label = esc(b.get("label") or str(i))
        marks.append(
            f'<div class="box" style="left:{x:.2f}%;top:{y:.2f}%;width:{w:.2f}%;height:{h:.2f}%;border-color:{color}">'
            f'<span style="background:{color}">{label}</span></div>'
        )
    return f'<div class="shot"><img src="{src}" alt="">{"".join(marks)}</div>'


def build(report_dir: Path) -> Path:
    data = json.loads((report_dir / "findings.json").read_text(encoding="utf-8"))
    findings = data.get("findings") or []
    order = {"serious": 0, "minor": 1, "suggestion": 2}
    findings.sort(key=lambda f: order.get(f.get("severity"), 3))
    counts = {k: sum(1 for f in findings if f.get("severity") == k) for k in SEVERITY}

    cards = []
    for n, f in enumerate(findings, 1):
        name, color = SEVERITY.get(f.get("severity"), ("Note", "#5f6368"))
        steps = "".join(f"<li>{esc(s)}</li>" for s in f.get("steps") or [])
        cards.append(f"""
<article class="card" style="border-left-color:{color}">
  <header><span class="sev" style="background:{color}">{name}</span>
  <b>#{n} {esc(f.get('title'))}</b> <span class="screen">{esc(f.get('screen'))}</span></header>
  {'<ol class="steps">' + steps + '</ol>' if steps else ''}
  <p><b>Expected:</b> {esc(f.get('expected'))}</p>
  <p><b>Actual:</b> {esc(f.get('actual'))}</p>
  {shot(report_dir, f.get('screenshot'), f.get('boxes'), color)}
</article>""")

    screens = []
    for s in data.get("screens") or []:
        mark = "✅" if s.get("ok") else "⚠️"
        screens.append(
            f'<figure class="thumb">{shot(report_dir, s.get("screenshot"), [], "#5f6368")}'
            f'<figcaption>{mark} {esc(s.get("name"))}<br><small>{esc(s.get("note"))}</small></figcaption></figure>'
        )

    not_tested = "".join(f"<li>{esc(x)}</li>" for x in data.get("not_tested") or [])
    platforms = " · ".join(esc(p) for p in data.get("platforms") or [])
    page = f"""<!doctype html><html><head><meta charset="utf-8">
<title>UI test · {esc(data.get('app'))}</title>
<style>
body{{font-family:-apple-system,"PingFang SC","Segoe UI",sans-serif;margin:32px auto;max-width:1100px;padding:0 20px;color:#1d1d1f;background:#f6f6f7}}
h1{{margin:0}} .meta{{color:#6e6e73;font-size:13px;margin:4px 0 16px}}
.counts span{{display:inline-block;margin-right:8px;padding:3px 10px;border-radius:10px;color:#fff;font-size:13px}}
.card{{background:#fff;border-radius:10px;border-left:5px solid;padding:14px 18px;margin:16px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.card header{{margin-bottom:8px}} .sev{{color:#fff;font-size:12px;padding:2px 8px;border-radius:6px;margin-right:6px}}
.screen{{color:#6e6e73;font-size:13px;margin-left:6px}} .card p{{margin:4px 0;font-size:14px}} .steps{{font-size:14px;margin:4px 0}}
.shot{{position:relative;display:inline-block;margin-top:10px;max-width:100%}} .shot img{{max-width:100%;display:block;border:1px solid #ddd;border-radius:6px}}
.box{{position:absolute;border:3px solid;border-radius:4px;box-sizing:border-box}}
.box span{{position:absolute;top:-22px;left:-3px;color:#fff;font-size:12px;padding:1px 6px;border-radius:4px;white-space:nowrap}}
.thumbs{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}}
.thumb{{margin:0;background:#fff;border-radius:8px;padding:8px}} .thumb figcaption{{font-size:13px;margin-top:6px}}
.missing{{color:#d93025;font-size:13px}}
</style></head><body>
<h1>UI test · {esc(data.get('app'))}</h1>
<div class="meta">{esc(data.get('tested_at'))} · {esc(data.get('build'))} · {platforms}</div>
<div class="counts">{''.join(f'<span style="background:{SEVERITY[k][1]}">{SEVERITY[k][0]}: {counts[k]}</span>' for k in SEVERITY)}</div>
<p>{esc(data.get('summary'))}</p>
{'<h2>Not tested</h2><ul>' + not_tested + '</ul>' if not_tested else ''}
<h2>Findings</h2>
{''.join(cards) or '<p>No problems found.</p>'}
<h2>Screens checked</h2>
<div class="thumbs">{''.join(screens) or '<p>(none listed)</p>'}</div>
</body></html>"""
    out = report_dir / "report.html"
    out.write_text(page, encoding="utf-8")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    result = build(Path(sys.argv[1]).expanduser())
    print(result)
