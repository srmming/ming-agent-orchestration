#!/usr/bin/env python3
"""Build a self-contained HTML report from findings.json and its screenshots.

Usage: python3 make_report.py <report-dir>
       (reads <report-dir>/findings.json, writes <report-dir>/report.html)

Both v1 and v2 findings.json render. A PASS requires preflight.json from
preflight.sh, platform (macos/ios/web), access_level (1 real clicks,
2 scripted UI, 3 static), demo_data_proof, and coverage with evidence.
Report metadata: app, build, commit, tested_at, legacy platforms, mode, summary,
access_note. Coverage rows: screen, look, interact, states, variants, note,
evidence (paths to screenshots or videos captured after interaction).
Task rows: task, result (done/stuck/failed), steps (count), note, screenshot.
User view rows: screen, first_glance, actual, understood, next_step_clear,
confusing (list), suggestion, screenshot.
Findings: severity (serious/minor/suggestion), status (new/still/fixed),
basis (universal/goal/standard/design/previous), screen, title, steps (list),
expected, actual, repro_count, screenshot, video, boxes. Each box has x, y,
w, h as fractions of the screenshot dimensions, plus an optional label.
Screens checked: screens (name, screenshot, ok, note), not_tested (list).
"""
import base64
import html
import json
import mimetypes
import re
import sys
from pathlib import Path
from urllib.parse import quote

SEVERITY = {
    "serious": ("严重 / Serious", "#b42318"),
    "minor": ("轻微 / Minor", "#855700"),
    "suggestion": ("建议 / Suggestion", "#175ca8"),
}
STATUS = {
    "new": "新增 / New",
    "still": "仍存在 / Still",
    "fixed": "已修复 / Fixed",
}
BASIS = {
    "universal": "通用 / Universal",
    "goal": "目标 / Goal",
    "standard": "标准 / Standard",
    "design": "设计 / Design",
    "previous": "此前发现 / Previous",
}
TASK_RESULT = {
    "done": "完成 / Done",
    "stuck": "卡住 / Stuck",
    "failed": "失败 / Failed",
}
ACCESS = {
    1: "真实窗口交互 / Real-window interaction",
    2: "脚本化交互 / Scripted interaction",
    3: "仅静态查看 / Static only",
}
VERDICT_LABEL = {"PASS": "通过", "SERIOUS": "严重", "INCOMPLETE": "未完成"}
OUTSIDE_REPORT = "outside report folder, not embedded"


def esc(value) -> str:
    return html.escape("" if value is None else str(value))


def rows(record, key, item_type) -> list:
    items = record.get(key)
    if items is None:
        return []
    if not isinstance(items, list) or any(not isinstance(item, item_type) for item in items):
        raise ValueError(f"{key} must be a list of {item_type.__name__} values")
    return items


def finding_status(finding) -> str:
    return finding.get("status") or "new"


def count_screens(count: int) -> str:
    return f"{count} screen{'s' if count != 1 else ''}"


def verdict(findings, blockers, has_demo_proof: bool, total: int) -> tuple[str, str]:
    serious = sum(
        f.get("severity") == "serious" and finding_status(f) in ("new", "still")
        for f in findings
    )
    if has_demo_proof and serious:
        return "SERIOUS", f"{serious} serious"
    if blockers:
        return "INCOMPLETE", " / ".join(blockers)
    return "PASS", f"all {count_screens(total)} clicked"


def path_in_report(base: Path, value: str):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid file path")
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", value.lstrip()) or value.startswith("//"):
        return None
    path = (base / value).resolve()
    return path if path.is_relative_to(base) else None


def read_preflight_level(base: Path, platform):
    try:
        path = path_in_report(base, "preflight.json")
    except (OSError, RuntimeError, ValueError) as error:
        raise ValueError("preflight.json unreadable") from error
    if path is None:
        raise ValueError("preflight.json outside report folder")
    try:
        preflight = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError("preflight.json missing") from error
    except (OSError, ValueError) as error:
        raise ValueError("preflight.json unreadable") from error
    if platform is None:
        return None
    try:
        level = preflight["platforms"][platform]["level"]
    except (KeyError, TypeError):
        level = None
    if type(level) is not int or level not in ACCESS:
        raise ValueError(f"preflight.json {platform} level missing or invalid")
    return level


def verify_access(base: Path, data: dict, blockers: list):
    platform = data.get("platform")
    if platform not in ("macos", "ios", "web"):
        blockers.append("platform missing or invalid")
        platform = None
    level = data.get("access_level")
    if type(level) is not int or level not in ACCESS:
        blockers.append("access_level missing or invalid")
        level = None
    cap_note = ""
    try:
        available = read_preflight_level(base, platform)
    except ValueError as error:
        blockers.append(str(error))
    else:
        # Level 1 is strongest, so a capability cap increases the number.
        if level is not None and available is not None and level < available:
            cap_note = f"capped {platform} access level {level} to {available}"
            level = available
    if level == 3:
        blockers.append("access level 3")
    return level, cap_note


def media_file(base: Path, value: str, missing: str):
    try:
        path = path_in_report(base, value)
        if path is None:
            return None, f'<p class="missing">{OUTSIDE_REPORT}</p>'
        if path.is_file():
            return path, ""
    except (OSError, RuntimeError, ValueError):
        pass
    return None, f'<p class="missing">{missing} · {esc(value)}</p>'


def mime_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or ""


def image(path: Path, boxes=(), color="#5f6368") -> str:
    mime = mime_type(path) or "image/png"
    src = f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"
    marks = []
    for i, box in enumerate(boxes, 1):
        try:
            x, y, w, h = (float(box[k]) * 100 for k in ("x", "y", "w", "h"))
        except (KeyError, OverflowError, TypeError, ValueError):
            continue
        label = esc(box.get("label") or i)
        marks.append(
            f'<div class="box" style="left:{x:.2f}%;top:{y:.2f}%;width:{w:.2f}%;height:{h:.2f}%;border-color:{color}">'
            f'<span style="background:{color}">{label}</span></div>'
        )
    return f'<div class="shot"><img src="{esc(src)}" alt="截图 / Screenshot">{"".join(marks)}</div>'


def shot(base: Path, rel: str, boxes=(), color="#5f6368") -> str:
    if not rel:
        return ""
    path, message = media_file(base, rel, "截图缺失 / Screenshot not found")
    return image(path, boxes, color) if path else message


def checkmark(value) -> str:
    if value is True:
        return '<span class="yes" role="img" aria-label="是 / Yes">✓</span>'
    return '<span class="no" role="img" aria-label="否 / No">✗</span>'


def video_link(base: Path, path: Path) -> str:
    url = quote(path.relative_to(base).as_posix())
    return f'<p><a href="{esc(url)}">录像 / Video</a></p>'


def finding_video(base: Path, value: str) -> str:
    if not value:
        return ""
    path, message = media_file(base, value, "录像缺失 / Video not found")
    return video_link(base, path) if path else message


def interaction_evidence(base: Path, values) -> tuple[bool, str]:
    if not isinstance(values, list) or not values:
        return False, ""
    valid = True
    sources = []
    for value in values:
        path, message = media_file(base, value, "凭据缺失 / Evidence not found")
        mime = mime_type(path) if path else ""
        if mime.startswith("image/"):
            sources.append(image(path))
        elif mime.startswith("video/"):
            sources.append(video_link(base, path))
        else:
            valid = False
            sources.append(message or '<p class="missing">Invalid evidence media type</p>')
    return valid, "".join(sources)


def finding_card(base, finding) -> str:
    name, color = SEVERITY.get(finding.get("severity"), ("备注 / Note", "#5f6368"))
    status = finding_status(finding)
    basis = finding.get("basis")
    repro = finding.get("repro_count")
    steps = "".join(f"<li>{esc(step)}</li>" for step in rows(finding, "steps", str))
    return f"""
<article class="card" style="border-left-color:{color}">
  <header><span class="sev" style="background:{color}">{name}</span>
    <span class="chip">{esc(STATUS.get(status, status))}</span>
    <b>{esc(finding.get('title'))}</b> <span class="screen">{esc(finding.get('screen'))}</span></header>
  {f"<p><b>依据 / Basis</b> {esc(BASIS.get(basis, basis))}</p>" if basis else ""}
  {f"<p><b>复现次数 / Repro count</b> {esc(repro)}</p>" if repro is not None else ""}
  {f'<ol class="steps">{steps}</ol>' if steps else ""}
  <p><b>预期 / Expected</b> {esc(finding.get('expected'))}</p>
  <p><b>实际 / Actual</b> {esc(finding.get('actual'))}</p>
  {finding_video(base, finding.get('video'))}
  {shot(base, finding.get('screenshot'), rows(finding, 'boxes', dict), color)}
</article>"""


def task_card(base, task) -> str:
    result = task.get("result")
    steps = task.get("steps")
    return f"""
<article class="card">
  <header><b>{esc(task.get('task'))}</b>
    <span class="chip">{esc(TASK_RESULT.get(result, result)) or "未记录 / Unrecorded"}</span></header>
  {f"<p><b>步数 / Steps</b> {esc(steps)}</p>" if steps is not None else ""}
  <p>{esc(task.get('note'))}</p>
  {shot(base, task.get('screenshot'))}
</article>"""


def user_view_card(base, view) -> str:
    chips = "".join(f'<span class="chip">{esc(word)}</span>' for word in rows(view, "confusing", str))
    return f"""
<article class="card">
  <header><b>{esc(view.get('screen'))}</b></header>
  <p><b>第一印象 / First glance</b> {esc(view.get('first_glance'))}</p>
  <p><b>实际用途 / Actual purpose</b> {esc(view.get('actual'))}</p>
  <p><b>看得懂 / Understood</b> {checkmark(view.get('understood'))}
     <b>下一步明确 / Next step clear</b> {checkmark(view.get('next_step_clear'))}</p>
  {f"<p><b>困惑用语 / Confusing words</b> {chips}</p>" if chips else ""}
  <p><b>建议 / Suggestion</b> {esc(view.get('suggestion'))}</p>
  {shot(base, view.get('screenshot'))}
</article>"""


def build(report_dir: Path) -> tuple[Path, str]:
    data = json.loads((report_dir / "findings.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    order = {severity: rank for rank, severity in enumerate(SEVERITY)}
    findings = sorted(rows(data, "findings", dict), key=lambda f: order.get(f.get("severity"), len(order)))
    coverage = rows(data, "coverage", dict)
    base = report_dir.resolve()
    blockers = []
    level, cap_note = verify_access(base, data, blockers)
    demo_proof = data.get("demo_data_proof")
    has_demo_proof = isinstance(demo_proof, str) and bool(demo_proof.strip())
    if not has_demo_proof:
        blockers.append("demo_data_proof missing")
    access_number = str(level) if level is not None else "?"
    titles = [esc(f["title"]) for f in findings if f.get("title")]
    top_titles = " · ".join(titles[:3])
    counts = " ".join(
        f'<span class="sev" style="background:{color}">{name} · '
        f'{sum(f.get("severity") == severity for f in findings)}</span>'
        for severity, (name, color) in SEVERITY.items()
    )
    meta = [data.get(key) for key in ("tested_at", "build", "commit", "mode", "platform")]
    meta.extend(rows(data, "platforms", str))
    metadata = " · ".join(esc(value) for value in meta if value)

    coverage_rows = []
    clicked = 0
    unsupported = 0
    for row in coverage:
        valid_evidence, evidence_html = interaction_evidence(base, row.get("evidence"))
        claimed = row.get("interact") is True
        interacted = claimed and valid_evidence
        clicked += interacted
        unsupported += claimed and not valid_evidence
        checks = "".join(f"<td>{checkmark(value)}</td>" for value in (
            row.get("look"), interacted, row.get("states"), row.get("variants"),
        ))
        coverage_rows.append(
            f"<tr><th scope='row'>{esc(row.get('screen'))}</th>{checks}"
            f"<td>{esc(row.get('note'))}</td><td>{evidence_html}</td></tr>"
        )
    if not coverage:
        blockers.append("no coverage recorded")
    elif clicked < len(coverage):
        reason = f"{count_screens(len(coverage) - clicked)} not clicked"
        if unsupported:
            reason += f" ({unsupported} with missing or invalid interaction evidence)"
        blockers.append(reason)
    result, reason = verdict(findings, blockers, has_demo_proof, len(coverage))
    if cap_note:
        reason += f" / {cap_note}"
    tasks = "".join(task_card(base, task) for task in rows(data, "tasks", dict))
    views = sorted(rows(data, "user_views", dict), key=lambda view: view.get("understood") is True)
    views_html = "".join(user_view_card(base, view) for view in views)
    finding_cards = "".join(finding_card(base, finding) for finding in findings)
    screens = []
    for screen in rows(data, "screens", dict):
        screens.append(
            f'<figure class="thumb">{shot(base, screen.get("screenshot"))}'
            f'<figcaption>{checkmark(screen.get("ok"))} {esc(screen.get("name"))}'
            f'<br><small>{esc(screen.get("note"))}</small></figcaption></figure>'
        )
    not_tested = "".join(f"<li>{esc(item)}</li>" for item in rows(data, "not_tested", str))
    empty = "<p>未记录 / None recorded</p>"

    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>界面测试 / UI test · {esc(data.get('app'))}</title>
<style>
body{{font-family:-apple-system,"PingFang SC","Segoe UI",sans-serif;margin:32px auto;max-width:1100px;padding:0 20px;color:#1d1d1f;background:#f6f6f7;overflow-wrap:anywhere}}
h1{{margin:0}} .meta{{color:#5f6368;font-size:13px;margin:4px 0 16px}}
.verdict{{border-left:5px solid;padding:12px 18px;border-radius:8px}}
.verdict p{{margin:4px 0}} .pass{{background:#e4f3e9;color:#15552d}}
.serious{{background:#fce8e6;color:#8e1b14}} .incomplete{{background:#e9eaec;color:#3c4043}}
.card{{background:#fff;border-radius:10px;border-left:5px solid #dadce0;padding:14px 18px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.card header{{margin-bottom:8px}} .sev,.chip{{display:inline-block;font-size:12px;padding:2px 8px;border-radius:6px;margin:2px 6px 2px 0}}
.sev{{color:#fff}} .chip{{background:#eef0f3;color:#3c4043}}
.screen{{color:#5f6368;font-size:13px;margin-left:6px}} .card p,.steps{{font-size:14px;margin:4px 0}}
.table-wrap{{overflow-x:auto}} table{{width:100%;border-collapse:collapse;background:#fff}}
th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid #dadce0}}
thead th{{background:#e9eaec}} .yes{{color:#146c43}} .no{{color:#b42318}}
.shot{{position:relative;display:inline-block;margin-top:10px;max-width:100%}}
.shot img{{max-width:100%;display:block;border-radius:6px;outline:1px solid #ddd}}
.box{{position:absolute;border:3px solid;border-radius:4px;box-sizing:border-box}}
.box span{{position:absolute;top:-22px;left:-3px;color:#fff;font-size:12px;padding:1px 6px;border-radius:4px;white-space:nowrap}}
.thumbs{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(220px,100%),1fr));gap:14px}}
.thumb{{margin:0;background:#fff;border-radius:8px;padding:8px}} .thumb figcaption{{font-size:13px;margin-top:6px}}
.missing{{color:#b42318;font-size:13px}}
</style></head><body>
<h1>界面测试 / UI test · {esc(data.get('app'))}</h1>
<div class="meta">{metadata}</div>
<section class="verdict {result.lower()}" aria-label="结论 / Verdict">
  <p><strong>{VERDICT_LABEL[result]} / {result}</strong> · {esc(reason)}</p>
  <p><b>覆盖 / Coverage</b> · clicked {clicked} of {len(coverage)} screens, access level {access_number}</p>
  <p><b>主要发现 / Top findings</b> · {top_titles or "无 / None"}</p>
</section>
<p>{esc(data.get('summary'))}</p>
<h2>访问 / Access</h2>
<p><b>级别 / Level</b> {access_number} · {ACCESS.get(level, "未知 / Unknown")}</p>
<p><b>演示数据凭据 / Demo data proof</b> {esc(data.get('demo_data_proof')) or "未记录 / Unrecorded"}</p>
{f"<p><b>备注 / Note</b> {esc(data['access_note'])}</p>" if data.get("access_note") else ""}
<h2>覆盖 / Coverage</h2>
<div class="table-wrap"><table>
<thead><tr><th scope="col">界面 / Screen</th><th scope="col">查看 / Look</th><th scope="col">交互 / Interact</th>
<th scope="col">状态 / States</th><th scope="col">变体 / Variants</th><th scope="col">备注 / Note</th>
<th scope="col">交互凭据 / Interaction evidence</th></tr></thead>
<tbody>{"".join(coverage_rows) or '<tr><td colspan="7">未记录 / None recorded</td></tr>'}</tbody>
</table></div>
<h2>用户任务 / User tasks</h2>
{tasks or empty}
<h2>用户看法 / User view</h2>
{views_html or empty}
<h2>发现 / Findings</h2>
{f"<p>{counts}</p>{finding_cards}" if findings else "<p>无发现 / No findings</p>"}
<h2>已检查界面 / Screens checked</h2>
<div class="thumbs">{"".join(screens) or empty}</div>
<h2>未测试 / Not tested</h2>
{f"<ul>{not_tested}</ul>" if not_tested else empty}
</body></html>"""
    out = report_dir / "report.html"
    out.write_text(page, encoding="utf-8")
    return out, f"VERDICT: {result} - {reason}"


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python3 make_report.py <report-dir>", file=sys.stderr)
        return 2
    try:
        out, verdict_line = build(Path(sys.argv[1]).expanduser())
    except (OSError, TypeError, ValueError) as error:
        print(f"Could not build report from findings.json: {error}", file=sys.stderr)
        return 2
    print(verdict_line)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
