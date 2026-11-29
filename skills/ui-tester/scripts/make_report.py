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
Task rows: platform, task, result (done/stuck/failed), steps (count), note, screenshot.
User view rows: screen, first_glance, actual, understood, next_step_clear,
confusing (list), suggestion, screenshot, platform.
Findings: severity (serious/minor/suggestion), status (new/still/fixed),
basis (universal/goal/standard/design/previous), screen, title, steps (list),
expected, actual, repro_count, screenshot, video, boxes. Each box has x, y,
w, h as fractions of the screenshot dimensions, plus an optional label.
Screens checked: screens (name, screenshot, ok, note), not_tested (list).
"""
import base64
from collections import defaultdict
from dataclasses import dataclass, field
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


@dataclass
class ScreenCoverage:
    platform: Optional[str]
    name: str
    rows: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    status: str = "not clicked"


@dataclass
class Report:
    findings: list
    finding_issues: list
    coverage: list
    coverage_issues: list
    reused_evidence: set
    platforms: list
    results: dict
    verdict: str
    reason: str


def esc(value) -> str:
    return html.escape("" if value is None else str(value))


def entries(record, key, item_type) -> tuple[list, list]:
    items = record.get(key)
    if items is None:
        return [], []
    if not isinstance(items, list):
        return [], [f"{key} must be a list of {item_type.__name__} values"]
    values, problems = [], []
    for index, item in enumerate(items):
        if isinstance(item, item_type):
            values.append(item)
        else:
            problems.append(f"{key}[{index}] must be a {item_type.__name__} value")
    return values, problems


def placeholder(warnings, problem):
    warnings.append(problem)
    return f'<p class="missing">{esc(problem)}</p>'


def placeholders(warnings, problems):
    return "".join(placeholder(warnings, problem) for problem in problems)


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
            return None, OUTSIDE_REPORT
        if path.is_file():
            return path, ""
    except (OSError, RuntimeError, ValueError):
        pass
    return None, f"{missing} · {value}"


def mime_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or ""


def image(path: Path, warnings, boxes=(), color="#5f6368") -> str:
    mime = mime_type(path) or "image/png"
    try:
        data = path.read_bytes()
    except OSError:
        data = b""
    signature = IMAGE_SIGNATURES.get(path.suffix.lower(), b"")
    if not data or not data.startswith(signature) or not mime.startswith("image/"):
        return placeholder(warnings, f"截图无法读取 / Screenshot unreadable · {path.name}")
    src = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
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


def shot(base: Path, rel: str, warnings, boxes=(), color="#5f6368") -> str:
    if rel is None or rel == "":
        return ""
    path, message = media_file(base, rel, "截图缺失 / Screenshot not found")
    return image(path, warnings, boxes, color) if path else placeholder(warnings, message)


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


def finding_video(base: Path, value: str, warnings) -> str:
    if not value:
        return ""
    path, message = media_file(base, value, "录像缺失 / Video not found")
    if path is None:
        return placeholder(warnings, message)
    suffix = path.suffix.lower()
    if suffix in (*VIDEO_SUFFIXES, ".webm"):
        try:
            with path.open("rb") as file:
                if valid_media_header(file, suffix):
                    return video_link(base, path)
        except OSError:
            pass
    return placeholder(warnings, f"Invalid video file · {path.name}")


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


def interaction_evidence(base: Path, values) -> tuple[set, dict, bool]:
    if values is None or values == []:
        return set(), {}, False
    if not isinstance(values, list):
        return set(), {"": (None, "evidence must be a list of paths", None)}, False
    digests, sources = set(), {}
    valid = True
    for value in values:
        path, message = media_file(base, value, "凭据缺失 / Evidence not found")
        digest = evidence_digest(path) if path else None
        if digest is None:
            valid = False
            problem = message or f"Invalid evidence media type · {path.name}"
            sources[str(value)] = (None, problem, None)
        else:
            digests.add(digest)
            sources[str(value)] = (path, "", digest)
    return digests, sources, valid


def finding_card(base, finding, platform, warnings) -> str:
    name, color = SEVERITY.get(finding.get("severity"), ("备注 / Note", "#5f6368"))
    status = finding_status(finding)
    basis = finding.get("basis")
    repro = finding.get("repro_count")
    step_rows, step_problems = entries(finding, "steps", str)
    boxes, box_problems = entries(finding, "boxes", dict)
    steps = "".join(f"<li>{esc(step)}</li>" for step in step_rows)
    return f"""
<article class="card" style="border-left-color:{color}">
  <header><span class="sev" style="background:{color}">{name}</span>
    <span class="chip">{esc(STATUS.get(status, status))}</span>
    <b>{esc(finding.get('title'))}</b> <span class="screen">{esc(finding.get('screen'))}</span>
    {f'<span class="chip">{esc(platform)}</span>' if platform else ""}</header>
  {f"<p><b>依据 / Basis</b> {esc(BASIS.get(basis, basis))}</p>" if basis else ""}
  {f"<p><b>复现次数 / Repro count</b> {esc(repro)}</p>" if repro is not None else ""}
  {f'<ol class="steps">{steps}</ol>' if steps else ""}
  {placeholders(warnings, step_problems)}
  <p><b>预期 / Expected</b> {esc(finding.get('expected'))}</p>
  <p><b>实际 / Actual</b> {esc(finding.get('actual'))}</p>
  {finding_video(base, finding.get('video'), warnings)}
  {shot(base, finding.get('screenshot'), warnings, boxes, color)}
  {placeholders(warnings, box_problems)}
</article>"""


def report_platforms(value) -> tuple[list, list]:
    candidates = value if isinstance(value, list) else [value]
    platforms = list(dict.fromkeys(name for name in candidates if name in PLATFORMS))
    valid = bool(platforms) and all(name in PLATFORMS for name in candidates)
    return platforms, [] if valid else ["platform missing or invalid"]


def coverage_summary(base, coverage, platforms):
    screens_by_digest = defaultdict(set)
    groups = {}
    inspected = []
    for row, platform in zip(coverage, platforms):
        screen = row.get("screen")
        screen = screen.strip() if isinstance(screen, str) else ""
        claimed = row.get("interact") is True
        digests, sources, valid = interaction_evidence(base, row.get("evidence"))
        identity = (platform, screen.casefold())
        if identity not in groups:
            groups[identity] = ScreenCoverage(platform, screen)
        group = groups[identity]
        group.rows.append(row)
        group.evidence.update(sources)
        if claimed and screen:
            for digest in digests:
                screens_by_digest[digest].add(identity)
        inspected.append((group, claimed, valid and bool(screen), digests))

    reused = {digest for digest, screens in screens_by_digest.items() if len(screens) > 1}
    status_rank = ("not clicked", "invalid", "reused", "clicked")
    for group, claimed, valid, digests in inspected:
        if not claimed:
            status = "not clicked"
        elif digests & reused:
            status = "reused"
        elif not valid:
            status = "invalid"
        else:
            status = "clicked"
        if status_rank.index(status) > status_rank.index(group.status):
            group.status = status
    return list(groups.values()), reused


def render_coverage(base, coverage, reused, problems, warnings):
    coverage_rows = []
    for group in coverage:
        visible = tuple(any(row.get(key) is True for row in group.rows)
                        for key in ("look", "states", "variants"))
        checks = "".join(f"<td>{checkmark(value)}</td>" for value in (
            visible[0], group.status == "clicked", visible[1], visible[2],
        ))
        notes = dict.fromkeys(str(row["note"]) for row in group.rows if row.get("note"))
        evidence = []
        for path, problem, digest in group.evidence.values():
            if problem:
                evidence.append(placeholder(warnings, problem))
            elif digest in reused:
                evidence.append(placeholder(warnings, "Reused interaction evidence"))
            elif path.suffix.lower() in IMAGE_SIGNATURES:
                evidence.append(image(path, warnings))
            else:
                evidence.append(video_link(base, path))
        coverage_rows.append(
            f"<tr><th scope='row'>{esc(group.name)}</th>{checks}"
            f"<td>{'<br>'.join(esc(note) for note in notes)}</td>"
            f"<td>{''.join(evidence)}</td><td>{esc(group.platform)}</td></tr>"
        )
    for problem in problems:
        coverage_rows.append(f'<tr><td colspan="8">{placeholder(warnings, problem)}</td></tr>')
    return "".join(coverage_rows)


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


def platform_chip(platform):
    return f'<span class="chip">{esc(platform)}</span>' if platform else ""


def task_card(base, task, platform, warnings) -> str:
    result = task.get("result")
    steps = task.get("steps")
    return f"""
<article class="card">
  <header><b>{esc(task.get('task'))}</b>
    {platform_chip(platform)}
    <span class="chip">{esc(TASK_RESULT.get(result, result)) or "未记录 / Unrecorded"}</span></header>
  {f"<p><b>步数 / Steps</b> {esc(steps)}</p>" if steps is not None else ""}
  <p>{esc(task.get('note'))}</p>
  {shot(base, task.get('screenshot'), warnings)}
</article>"""


def user_view_card(base, view, platform, warnings) -> str:
    confusing, problems = entries(view, "confusing", str)
    chips = "".join(f'<span class="chip">{esc(word)}</span>' for word in confusing)
    return f"""
<article class="card">
  <header><b>{esc(view.get('screen'))}</b> {platform_chip(platform)}</header>
  <p><b>第一印象 / First glance</b> {esc(view.get('first_glance'))}</p>
  <p><b>实际用途 / Actual purpose</b> {esc(view.get('actual'))}</p>
  <p><b>看得懂 / Understood</b> {checkmark(view.get('understood'))}
     <b>下一步明确 / Next step clear</b> {checkmark(view.get('next_step_clear'))}</p>
  {f"<p><b>困惑用语 / Confusing words</b> {chips}</p>" if chips else ""}
  <p><b>建议 / Suggestion</b> {esc(view.get('suggestion'))}</p>
  {shot(base, view.get('screenshot'), warnings)}
  {placeholders(warnings, problems)}
</article>"""


def assigned_platform(row, platforms, default=None):
    value = row.get("platform", default)
    return value if value in platforms else None


def evaluate(base: Path, data: dict) -> Report:
    findings, finding_issues = entries(data, "findings", dict)
    if finding_issues and not findings:
        candidate = data.get("findings")
        if isinstance(candidate, dict) and serious_count([candidate]):
            findings = [candidate]
        else:
            raise ValueError(finding_issues[0])
    coverage_rows, coverage_issues = entries(data, "coverage", dict)
    declared = data.get("platform")
    platforms, blockers = report_platforms(declared)
    default = declared if declared in PLATFORMS else None
    if finding_issues:
        blockers.append("malformed findings")
    if coverage_issues:
        blockers.append("malformed coverage")

    findings_by_platform = defaultdict(list)
    for finding in findings:
        findings_by_platform[assigned_platform(finding, platforms, default)].append(finding)
    coverage, reused = coverage_summary(
        base, coverage_rows, (assigned_platform(row, platforms, default) for row in coverage_rows),
    )
    interactions = defaultdict(list)
    for screen in coverage:
        interactions[screen.platform].append(screen.status)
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
    return Report(findings, finding_issues, coverage, coverage_issues, reused,
                  platforms, results, result, reason)


def render_cards(records, key, problems, warnings, render):
    cards = [placeholders(warnings, problems)]
    for record in records:
        try:
            cards.append(render(record))
        except (OSError, TypeError, ValueError, RuntimeError) as error:
            cards.append(placeholder(warnings, f"Could not render {key} entry: {error}"))
    return "".join(cards)


def screen_card(base, screen, warnings):
    return (
        f'<figure class="thumb">{shot(base, screen.get("screenshot"), warnings)}'
        f'<figcaption>{checkmark(screen.get("ok"))} {esc(screen.get("name"))}'
        f'<br><small>{esc(screen.get("note"))}</small></figcaption></figure>'
    )


def complete_array_entries(text, decoder):
    while text:
        try:
            item, end = decoder.raw_decode(text)
        except json.JSONDecodeError:
            break
        yield item
        text = text[end:].lstrip()
        if not text.startswith(","):
            break
        text = text[1:].lstrip()


def recover_report_prefix(text):
    # Read only complete values from the start of the document. Inside a
    # damaged findings array, a complete earlier record can still be serious.
    decoder = json.JSONDecoder()
    data = {}
    text = text.lstrip()
    if not text.startswith("{"):
        return data
    text = text[1:].lstrip()
    while text:
        try:
            key, end = decoder.raw_decode(text)
        except json.JSONDecodeError:
            break
        separator = text[end:].lstrip()
        if not isinstance(key, str) or not separator.startswith(":"):
            break
        value = separator[1:].lstrip()
        try:
            data[key], end = decoder.raw_decode(value)
        except json.JSONDecodeError:
            if key == "findings" and value.startswith("["):
                data[key] = list(complete_array_entries(value[1:].lstrip(), decoder))
            break
        text = value[end:].lstrip()
        if not text.startswith(","):
            break
        text = text[1:].lstrip()
    return data


def load_report_data(report_dir):
    source = (report_dir / "findings.json").read_text(encoding="utf-8")
    problems = []
    try:
        data = json.loads(source)
    except json.JSONDecodeError as error:
        data = recover_report_prefix(source)
        partial = data.get("findings")
        candidates = partial if isinstance(partial, list) else [partial]
        if not serious_count(finding for finding in candidates if isinstance(finding, dict)):
            raise
        problems.append(f"findings.json is invalid JSON · {error}")
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data, problems


def render_report(base: Path, data: dict, report: Report, warnings) -> str:
    results = report.results
    result, reason = report.verdict, report.reason
    order = {severity: rank for rank, severity in enumerate(SEVERITY)}
    findings = sorted(report.findings, key=lambda f: order.get(str(f.get("severity")), len(order)))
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
    legacy_platforms, legacy_problems = entries(data, "platforms", str)
    meta.extend(report.platforms)
    meta.extend(legacy_platforms)
    metadata = " · ".join(esc(value) for value in meta if value)

    coverage_rows = render_coverage(base, report.coverage, report.reused_evidence,
                                    report.coverage_issues, warnings)
    card_platforms = report.platforms if len(report.platforms) > 1 else []
    task_rows, task_problems = entries(data, "tasks", dict)
    tasks = render_cards(task_rows, "tasks", task_problems, warnings, lambda task: task_card(
        base, task, assigned_platform(task, card_platforms), warnings,
    ))
    view_rows, view_problems = entries(data, "user_views", dict)
    views = sorted(view_rows, key=lambda view: view.get("understood") is True)
    views_html = render_cards(views, "user_views", view_problems, warnings, lambda view: user_view_card(
        base, view, assigned_platform(view, card_platforms), warnings,
    ))
    finding_cards = render_cards(findings, "findings", report.finding_issues, warnings,
                                 lambda finding: finding_card(
        base, finding, assigned_platform(finding, report.platforms), warnings,
    ))
    screen_rows, screen_problems = entries(data, "screens", dict)
    screens = render_cards(screen_rows, "screens", screen_problems, warnings,
                           lambda screen: screen_card(base, screen, warnings))
    not_tested_rows, not_tested_problems = entries(data, "not_tested", str)
    not_tested = "".join(f"<li>{esc(item)}</li>" for item in not_tested_rows)
    empty = "<p>未记录 / None recorded</p>"

    return f"""<!doctype html>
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
{placeholders(warnings, legacy_problems)}
<section class="verdict {result.lower()}" aria-label="结论 / Verdict">
  <p><strong>{VERDICT_LABEL[result]} / {result}</strong> · {esc(reason)}</p>
  <p><b>覆盖 / Coverage</b> · clicked {clicked} of {len(report.coverage)} screens{access_summary}</p>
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
<tbody>{coverage_rows or '<tr><td colspan="8">未记录 / None recorded</td></tr>'}</tbody>
</table></div>
<h2>用户任务 / User tasks</h2>
{tasks or empty}
<h2>用户看法 / User view</h2>
{views_html or empty}
<h2>发现 / Findings</h2>
{f"<p>{counts}</p>{finding_cards}" if finding_cards else "<p>无发现 / No findings</p>"}
<h2>已检查界面 / Screens checked</h2>
<div class="thumbs">{screens or empty}</div>
<h2>未测试 / Not tested</h2>
{f"<ul>{not_tested}</ul>" if not_tested else empty}
{placeholders(warnings, not_tested_problems)}
</body></html>"""


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python3 make_report.py <report-dir>", file=sys.stderr)
        return 2
    report_dir = Path(sys.argv[1]).expanduser().absolute()
    try:
        data, input_problems = load_report_data(report_dir)
        base = report_dir.resolve()
        report = evaluate(base, data)
        report.finding_issues.extend(input_problems)
    except (OSError, TypeError, ValueError) as error:
        print(f"Could not read verdict from findings.json: {error}", file=sys.stderr)
        return 2

    platform_line = " ".join(f"{name}={report.results[name].verdict}" for name in report.platforms)
    print(f"VERDICT: {report.verdict} - {report.reason}", flush=True)
    print(f"PLATFORMS: {platform_line}".rstrip(), flush=True)

    warnings = []
    out = report_dir / "report.html"
    try:
        page = render_report(base, data, report, warnings)
        try:
            out.write_text(page, encoding="utf-8", errors="xmlcharrefreplace")
        except OSError as error:
            warnings.append(f"Could not write report: {error}")
    except Exception as error:
        warnings.append(f"Could not render report: {error}")
    print(out)
    if warnings:
        summary = " / ".join(dict.fromkeys(" ".join(problem.split()) for problem in warnings))
        print(f"RENDER WARNINGS: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
