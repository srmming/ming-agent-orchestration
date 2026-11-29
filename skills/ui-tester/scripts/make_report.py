#!/usr/bin/env python3
"""Build a self-contained HTML report from findings.json and its screenshots.

Usage: python3 make_report.py <report-dir>
       (reads <report-dir>/findings.json, writes <report-dir>/report.html)

Both v1 and v2 findings.json render. A PASS requires preflight.json from
preflight.sh, platform (macos/ios/web or a list), access_level (1 real clicks,
2 scripted UI, 3 static), demo_data_proof, and coverage with evidence. With a
platform list, tag each coverage row and finding with its platform. Access
level, demo data proof and access note can be shared or keyed by platform.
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
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import html
import json
import mimetypes
import os
import re
import sys
from pathlib import Path
from typing import Optional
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
VERDICT_RANK = ("PASS", "INCOMPLETE", "SERIOUS")
PLATFORMS = ("macos", "ios", "web")
IMAGE_SIGNATURES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}
VIDEO_SUFFIXES = (".mp4", ".mov")
OUTSIDE_REPORT = "outside report folder, not embedded"


@dataclass
class PlatformResult:
    verdict: str
    reason: str
    level: Optional[int]
    clicked: int
    total: int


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


def serious_count(findings) -> int:
    return sum(
        f.get("severity") == "serious" and finding_status(f) in ("new", "still")
        for f in findings
    )


def path_in_report(base: Path, value: str):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid file path")
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", value.lstrip()) or value.startswith("//"):
        return None
    path = (base / value).resolve()
    return path if path.is_relative_to(base) else None


def read_preflight(base: Path):
    try:
        path = path_in_report(base, "preflight.json")
    except (OSError, RuntimeError, ValueError) as error:
        raise ValueError("preflight.json unreadable") from error
    if path is None:
        raise ValueError("preflight.json outside report folder")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError("preflight.json missing") from error
    except (OSError, ValueError) as error:
        raise ValueError("preflight.json unreadable") from error


def preflight_level(preflight, platform) -> int:
    try:
        level = preflight["platforms"][platform]["level"]
    except (KeyError, TypeError):
        level = None
    if type(level) is not int or level not in ACCESS:
        raise ValueError(f"preflight.json {platform} level missing or invalid")
    return level


def platform_value(data, key, platform):
    value = data.get(key)
    return value.get(platform) if isinstance(value, dict) else value


def summarize_platform(data, platform, findings, interactions, preflight, preflight_error, blockers=()):
    blockers = list(blockers)
    level = platform_value(data, "access_level", platform)
    if type(level) is not int or level not in ACCESS:
        blockers.append("access_level missing or invalid")
        level = None
    cap_note = ""
    if preflight_error:
        blockers.append(preflight_error)
    elif platform is not None:
        try:
            available = preflight_level(preflight, platform)
        except ValueError as error:
            blockers.append(str(error))
        else:
            # Level 1 is strongest, so a capability cap increases the number.
            if level is not None and level < available:
                cap_note = f"capped {platform} access level {level} to {available}"
                level = available
    if level == 3:
        blockers.append("access level 3")
    proof = platform_value(data, "demo_data_proof", platform)
    if not isinstance(proof, str) or not proof.strip():
        blockers.append("demo_data_proof missing")

    total = len(interactions)
    clicked = interactions.count("clicked")
    if not total:
        blockers.append("no coverage recorded")
    elif clicked < total:
        reason = f"{count_screens(total - clicked)} not clicked"
        for status, description in (
            ("invalid", "missing or invalid interaction evidence"),
            ("reused", "reused interaction evidence"),
        ):
            count = interactions.count(status)
            if count:
                reason += f" ({count} with {description})"
        blockers.append(reason)

    serious = serious_count(findings)
    if serious:
        verdict, reason = "SERIOUS", f"{serious} serious"
    elif blockers:
        verdict, reason = "INCOMPLETE", " / ".join(blockers)
    else:
        verdict, reason = "PASS", f"all {count_screens(total)} clicked"
    if cap_note:
        reason += f" / {cap_note}"
    return PlatformResult(verdict, reason, level, clicked, total)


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


def valid_media_header(file, suffix: str) -> bool:
    header = file.read(4096)
    if suffix in IMAGE_SIGNATURES:
        return header.startswith(IMAGE_SIGNATURES[suffix])
    if suffix in VIDEO_SUFFIXES:
        # ftyp needs a major brand and a minor version after the box header.
        box_size = int.from_bytes(header[:4], "big")
        return header[4:8] == b"ftyp" and 16 <= box_size <= os.fstat(file.fileno()).st_size
    if suffix == ".webm":
        return header.startswith(b"\x1a\x45\xdf\xa3") and b"\x42\x82\x84webm" in header
    return False


def finding_video(base: Path, value: str) -> str:
    if not value:
        return ""
    path, message = media_file(base, value, "录像缺失 / Video not found")
    if path is None:
        return message
    suffix = path.suffix.lower()
    if suffix in (*VIDEO_SUFFIXES, ".webm"):
        try:
            with path.open("rb") as file:
                if valid_media_header(file, suffix):
                    return video_link(base, path)
        except OSError:
            pass
    return '<p class="missing">Invalid video file</p>'


def evidence_digest(path):
    suffix = path.suffix.lower()
    if suffix not in IMAGE_SIGNATURES and suffix not in VIDEO_SUFFIXES:
        return None
    try:
        with path.open("rb") as file:
            if not valid_media_header(file, suffix):
                return None
            file.seek(0)
            digest = hashlib.sha256()
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
            return digest.digest()
    except OSError:
        return None


def interaction_evidence(base: Path, values) -> tuple[bool, set, str]:
    if not isinstance(values, list) or not values:
        return False, set(), ""
    valid = True
    digests = set()
    sources = []
    for value in values:
        path, message = media_file(base, value, "凭据缺失 / Evidence not found")
        digest = evidence_digest(path) if path else None
        if digest is None:
            valid = False
            sources.append(message or '<p class="missing">Invalid evidence media type</p>')
        else:
            digests.add(digest)
            if path.suffix.lower() in IMAGE_SIGNATURES:
                sources.append(image(path))
            else:
                sources.append(video_link(base, path))
    return valid, digests, "".join(sources)


def finding_card(base, finding, platform) -> str:
    name, color = SEVERITY.get(finding.get("severity"), ("备注 / Note", "#5f6368"))
    status = finding_status(finding)
    basis = finding.get("basis")
    repro = finding.get("repro_count")
    steps = "".join(f"<li>{esc(step)}</li>" for step in rows(finding, "steps", str))
    return f"""
<article class="card" style="border-left-color:{color}">
  <header><span class="sev" style="background:{color}">{name}</span>
    <span class="chip">{esc(STATUS.get(status, status))}</span>
    <b>{esc(finding.get('title'))}</b> <span class="screen">{esc(finding.get('screen'))}</span>
    {f'<span class="chip">{esc(platform)}</span>' if platform else ""}</header>
  {f"<p><b>依据 / Basis</b> {esc(BASIS.get(basis, basis))}</p>" if basis else ""}
  {f"<p><b>复现次数 / Repro count</b> {esc(repro)}</p>" if repro is not None else ""}
  {f'<ol class="steps">{steps}</ol>' if steps else ""}
  <p><b>预期 / Expected</b> {esc(finding.get('expected'))}</p>
  <p><b>实际 / Actual</b> {esc(finding.get('actual'))}</p>
  {finding_video(base, finding.get('video'))}
  {shot(base, finding.get('screenshot'), rows(finding, 'boxes', dict), color)}
</article>"""


def report_platforms(value) -> tuple[list, list]:
    candidates = value if isinstance(value, list) else [value]
    platforms = list(dict.fromkeys(name for name in candidates if name in PLATFORMS))
    valid = bool(platforms) and all(name in PLATFORMS for name in candidates)
    return platforms, [] if valid else ["platform missing or invalid"]


def coverage_summary(base, coverage, platforms):
    screens_by_digest = defaultdict(set)
    inspected = []
    for row, platform in zip(coverage, platforms):
        screen = row.get("screen")
        screen = screen.strip() if isinstance(screen, str) else ""
        claimed = row.get("interact") is True
        valid, digests, evidence_html = interaction_evidence(base, row.get("evidence"))
        identity = (platform, screen)
        if claimed and screen:
            for digest in digests:
                screens_by_digest[digest].add(identity)
        inspected.append((row, platform, claimed, valid and bool(screen), digests, evidence_html))

    reused = {digest for digest, screens in screens_by_digest.items() if len(screens) > 1}
    interactions = defaultdict(list)
    coverage_rows = []
    for row, platform, claimed, valid, digests, evidence_html in inspected:
        if not claimed:
            status = "not clicked"
        elif digests & reused:
            status = "reused"
            evidence_html += '<p class="missing">Reused interaction evidence</p>'
        elif not valid:
            status = "invalid"
        else:
            status = "clicked"
        interactions[platform].append(status)
        checks = "".join(f"<td>{checkmark(value)}</td>" for value in (
            row.get("look"), status == "clicked", row.get("states"), row.get("variants"),
        ))
        coverage_rows.append(
            f"<tr><th scope='row'>{esc(row.get('screen'))}</th>{checks}"
            f"<td>{esc(row.get('note'))}</td><td>{evidence_html}</td><td>{esc(platform)}</td></tr>"
        )
    return interactions, coverage_rows


def overall_result(results, blockers, unassigned_serious):
    if unassigned_serious:
        return "SERIOUS", f"{unassigned_serious} serious without a declared platform"
    worst = max((result.verdict for result in results.values()), key=VERDICT_RANK.index)
    if blockers and worst != "SERIOUS":
        reasons = list(blockers)
        reasons.extend(f"{name}: {test.reason}" for name, test in results.items()
                       if test.verdict == "INCOMPLETE")
        return "INCOMPLETE", " / ".join(reasons)
    if len(results) == 1:
        return worst, next(iter(results.values())).reason
    return worst, " / ".join(f"{name}: {test.reason}" for name, test in results.items()
                             if test.verdict == worst)


def access_details(data, platform, result, show_platform):
    title = ""
    if show_platform:
        title = (f"<h3>{esc(platform)} · {result.verdict}</h3><p>{esc(result.reason)}</p>"
                 f"<p>clicked {result.clicked} of {result.total} screens</p>")
    access_note = platform_value(data, "access_note", platform)
    note = f"<p><b>备注 / Note</b> {esc(access_note)}</p>" if access_note else ""
    proof = esc(platform_value(data, "demo_data_proof", platform)) or "未记录 / Unrecorded"
    return f"""{title}
<p><b>级别 / Level</b> {result.level or "?"} · {ACCESS.get(result.level, "未知 / Unknown")}</p>
<p><b>演示数据凭据 / Demo data proof</b> {proof}</p>
{note}"""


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


def build(report_dir: Path) -> tuple[Path, str, str]:
    data = json.loads((report_dir / "findings.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    order = {severity: rank for rank, severity in enumerate(SEVERITY)}
    findings = sorted(rows(data, "findings", dict), key=lambda f: order.get(f.get("severity"), len(order)))
    coverage = rows(data, "coverage", dict)
    base = report_dir.resolve()
    declared = data.get("platform")
    platforms, blockers = report_platforms(declared)
    default = declared if declared in PLATFORMS else None

    def assigned_platform(row):
        value = row.get("platform", default)
        return value if value in platforms else None

    findings_by_platform = defaultdict(list)
    for finding in findings:
        findings_by_platform[assigned_platform(finding)].append(finding)
    interactions, coverage_rows = coverage_summary(base, coverage, map(assigned_platform, coverage))
    preflight_error = ""
    try:
        preflight = read_preflight(base)
    except ValueError as error:
        preflight, preflight_error = None, str(error)

    if platforms:
        if None in interactions:
            blockers.append("coverage rows without a declared platform")
        if None in findings_by_platform:
            blockers.append("findings without a declared platform")
        results = {
            name: summarize_platform(data, name, findings_by_platform[name],
                                     interactions[name], preflight, preflight_error)
            for name in platforms
        }
        result, reason = overall_result(results, blockers, serious_count(findings_by_platform[None]))
    else:
        fallback = summarize_platform(data, None, findings, interactions[None],
                                      preflight, preflight_error, blockers)
        results = {None: fallback}
        result, reason = fallback.verdict, fallback.reason

    if len(results) == 1:
        only_result = next(iter(results.values()))
        access_summary = f", access level {only_result.level or '?'}"
    else:
        access_summary = ""
    clicked = sum(test.clicked for test in results.values())
    access_html = "".join(access_details(data, name, test, len(results) > 1)
                          for name, test in results.items())
    titles = [esc(f["title"]) for f in findings if f.get("title")]
    top_titles = " · ".join(titles[:3])
    counts = " ".join(
        f'<span class="sev" style="background:{color}">{name} · '
        f'{sum(f.get("severity") == severity for f in findings)}</span>'
        for severity, (name, color) in SEVERITY.items()
    )
    meta = [data.get(key) for key in ("tested_at", "build", "commit", "mode")]
    meta.extend(platforms)
    meta.extend(rows(data, "platforms", str))
    metadata = " · ".join(esc(value) for value in meta if value)

    tasks = "".join(task_card(base, task) for task in rows(data, "tasks", dict))
    views = sorted(rows(data, "user_views", dict), key=lambda view: view.get("understood") is True)
    views_html = "".join(user_view_card(base, view) for view in views)
    finding_cards = "".join(finding_card(base, finding, assigned_platform(finding)) for finding in findings)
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
  <p><b>覆盖 / Coverage</b> · clicked {clicked} of {len(coverage)} screens{access_summary}</p>
  <p><b>主要发现 / Top findings</b> · {top_titles or "无 / None"}</p>
</section>
<p>{esc(data.get('summary'))}</p>
<h2>访问 / Access</h2>
{access_html}
<h2>覆盖 / Coverage</h2>
<div class="table-wrap"><table>
<thead><tr><th scope="col">界面 / Screen</th><th scope="col">查看 / Look</th><th scope="col">交互 / Interact</th>
<th scope="col">状态 / States</th><th scope="col">变体 / Variants</th><th scope="col">备注 / Note</th>
<th scope="col">交互凭据 / Interaction evidence</th><th scope="col">平台 / Platform</th></tr></thead>
<tbody>{"".join(coverage_rows) or '<tr><td colspan="8">未记录 / None recorded</td></tr>'}</tbody>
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
    platform_line = " ".join(f"{name}={results[name].verdict}" for name in platforms)
    return out, f"VERDICT: {result} - {reason}", f"PLATFORMS: {platform_line}".rstrip()


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python3 make_report.py <report-dir>", file=sys.stderr)
        return 2
    try:
        out, verdict_line, platform_line = build(Path(sys.argv[1]).expanduser())
    except (OSError, TypeError, ValueError) as error:
        print(f"Could not build report from findings.json: {error}", file=sys.stderr)
        return 2
    print(verdict_line)
    print(platform_line)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
