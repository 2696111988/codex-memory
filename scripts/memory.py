#!/usr/bin/env python3
"""Deterministic file layout and index maintenance for engineering memory."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

CATEGORY_DIRS = {
    "context": "00-context",
    "decision": "01-decisions",
    "troubleshooting": "02-troubleshooting",
    "task": "03-tasks",
    "session": "04-sessions",
    "reference": "05-references",
    "archive": "06-archive",
}
CATEGORY_LABELS = {
    "context": "Context",
    "decision": "Decisions",
    "troubleshooting": "Troubleshooting",
    "task": "Tasks",
    "session": "Sessions",
    "reference": "References",
    "archive": "Archive",
}
VALID_STATUS = {"active", "in_progress", "blocked", "completed", "superseded", "archived"}
GLOBAL_SECTIONS = {
    "preferences": "User Preferences",
    "techniques": "Reusable Techniques",
    "tools": "Tool Notes",
    "rules": "Stable Rules",
}
PROJECT_MARKER = "engineering-memory:project"
USER_MARKER = "engineering-memory:user"
BEGIN_SUFFIX = ":begin"
END_SUFFIX = ":end"


def now_local() -> datetime:
    return datetime.now().astimezone()


def now_iso() -> str:
    return now_local().isoformat(timespec="seconds")


def today() -> str:
    return now_local().date().isoformat()


def die(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def find_project_root(start: str | None) -> Path:
    candidate = Path(start or os.getcwd()).expanduser().resolve()
    if not candidate.is_dir():
        die(f"project directory does not exist: {candidate}")
    try:
        result = subprocess.run(
            ["git", "-C", str(candidate), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return Path(result.stdout.strip()).resolve()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return candidate


def slugify(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", value.strip())
    value = re.sub(r"\s+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-. ")
    return (value[:72].rstrip("-.") or "memory")


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def yaml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def frontmatter(title: str, category: str, summary: str, status: str = "active", tags: list[str] | None = None, **extra: str) -> str:
    tags = tags or []
    lines = [
        "---",
        f"title: {yaml_string(title)}",
        f"category: {yaml_string(category)}",
        f"summary: {yaml_string(summary.replace(chr(10), ' ').strip())}",
        f"status: {yaml_string(status)}",
        f"created: {yaml_string(extra.pop('created', now_iso()))}",
        f"updated: {yaml_string(extra.pop('updated', now_iso()))}",
        f"tags: {json.dumps(tags, ensure_ascii=False)}",
    ]
    for key, value in extra.items():
        lines.append(f"{key}: {yaml_string(str(value))}")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def parse_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return {}, text
    lines = text.splitlines()
    try:
        end = lines.index("---", 1)
    except ValueError:
        return {}, text
    data: dict[str, object] = {}
    for line in lines[1:end]:
        if ":" not in line:
            continue
        key, raw = line.split(":", 1)
        raw = raw.strip()
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            value = raw.strip('"\'')
        data[key.strip()] = value
    body = "\n".join(lines[end + 1 :]).lstrip("\r\n")
    return data, body


def first_heading_and_paragraph(body: str) -> tuple[str, str]:
    title = ""
    summary = ""
    for line in body.splitlines():
        stripped = line.strip()
        if not title and stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            continue
        if stripped and not stripped.startswith("#") and not stripped.startswith("```"):
            summary = stripped
            break
    return title, summary


def managed_block(marker: str, heading: str, body_lines: list[str]) -> str:
    return "\n".join(
        [f"<!-- {marker}{BEGIN_SUFFIX} -->", heading, *body_lines, f"<!-- {marker}{END_SUFFIX} -->"]
    )


def replace_managed_block(text: str, marker: str, block: str) -> str:
    begin = f"<!-- {marker}{BEGIN_SUFFIX} -->"
    end = f"<!-- {marker}{END_SUFFIX} -->"
    if begin in text and end in text:
        start = text.index(begin)
        finish = text.index(end, start) + len(end)
        return text[:start].rstrip() + "\n\n" + block.rstrip() + "\n" + text[finish:].lstrip()
    prefix = text.rstrip()
    return (prefix + "\n\n" if prefix else "") + block.rstrip() + "\n"


def ensure_project_agents(project: Path) -> Path:
    agents = project / "AGENTS.md"
    text = agents.read_text(encoding="utf-8", errors="replace") if agents.exists() else "# Project Agent Guide\n"
    script = Path(__file__).resolve()
    block = managed_block(
        PROJECT_MARKER,
        "## Persistent project memory",
        [
            "Before non-trivial work, read `.agent-memory/INDEX.md`, `.agent-memory/03-tasks/HANDOFF.md`, and the notes relevant to the task.",
            "After meaningful work, update `.agent-memory/03-tasks/active.md`, `.agent-memory/03-tasks/HANDOFF.md`, and any durable context, decision, troubleshooting, session, or reference note.",
            "Keep project-specific knowledge in `.agent-memory`; keep universal preferences and reusable techniques in the user-level `~/.codex/AGENTS.md`.",
            "Never store passwords, tokens, private keys, cookies, or other secrets in memory. Do not copy raw transcripts into the repository.",
            f'Rebuild the index with: `python "{script}" index --project "{project}"`',
        ],
    )
    atomic_write(agents, replace_managed_block(text, PROJECT_MARKER, block))
    return agents


def initial_global_block() -> str:
    sections = []
    for key, label in GLOBAL_SECTIONS.items():
        sections.extend([f"### {label}", "- None recorded.", ""])
    return managed_block(
        USER_MARKER,
        "## Engineering Memory Protocol",
        [
            "At the start of substantial project work, read the project `AGENTS.md` and, if present, `.agent-memory/INDEX.md` plus `.agent-memory/03-tasks/HANDOFF.md`.",
            "Keep only stable, reusable user preferences, techniques, tool notes, and rules in this file. Put project-specific facts in that project's `.agent-memory`.",
            "When meaningful work changes durable knowledge, update the project memory and rebuild its index. Do not record transient chatter or secrets.",
            "",
            *sections,
        ],
    ).rstrip()


def ensure_global_agents(agents_file: Path) -> Path:
    text = agents_file.read_text(encoding="utf-8", errors="replace") if agents_file.exists() else ""
    if f"<!-- {USER_MARKER}{BEGIN_SUFFIX} -->" not in text:
        text = replace_managed_block(text, USER_MARKER, initial_global_block())
        atomic_write(agents_file, text.rstrip() + "\n")
    return agents_file


def section_bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    target = f"### {heading}"
    for index, line in enumerate(lines):
        if line.strip() == target:
            end = len(lines)
            for probe in range(index + 1, len(lines)):
                if lines[probe].startswith("### "):
                    end = probe
                    break
            return index, end
    return None


def global_add(agents_file: Path, category: str, text: str) -> bool:
    ensure_global_agents(agents_file)
    raw = agents_file.read_text(encoding="utf-8")
    begin = f"<!-- {USER_MARKER}{BEGIN_SUFFIX} -->"
    end = f"<!-- {USER_MARKER}{END_SUFFIX} -->"
    start = raw.index(begin)
    finish = raw.index(end, start) + len(end)
    block_lines = raw[start:finish].splitlines()
    bounds = section_bounds(block_lines, GLOBAL_SECTIONS[category])
    if not bounds:
        die(f"cannot find global memory section: {category}")
    heading_index, section_end = bounds
    section = block_lines[heading_index + 1 : section_end]
    section = [line for line in section if line.strip() != "- None recorded." and line.strip()]
    entry = f"- [{today()}] {text.strip()}"
    normalized = re.sub(r"^-\s*(?:\[[^\]]+\]\s*)?", "", entry).strip().casefold()
    for line in section:
        existing = re.sub(r"^-\s*(?:\[[^\]]+\]\s*)?", "", line).strip().casefold()
        if existing == normalized:
            print("UNCHANGED: entry already exists")
            return False
    section.append(entry)
    new_block_lines = block_lines[: heading_index + 1] + section + [""] + block_lines[section_end:]
    new_block = "\n".join(new_block_lines).rstrip()
    updated = raw[:start] + new_block + raw[finish:]
    backup = agents_file.with_name(agents_file.name + ".engineering-memory.bak")
    if agents_file.exists() and agents_file.read_text(encoding="utf-8", errors="replace") != updated:
        atomic_write(backup, agents_file.read_text(encoding="utf-8", errors="replace"))
    atomic_write(agents_file, updated.rstrip() + "\n")
    print(f"ADDED: [{category}] {text.strip()}")
    return True


def base_project_files(project: Path) -> dict[str, str]:
    stamp = now_iso()
    return {
        ".agent-memory/00-context/project.md": frontmatter(
            "Project Context",
            "context",
            "Stable project purpose, environment, paths, constraints, and key commands.",
            created=stamp,
            updated=stamp,
        )
        + "# Project Context\n\n## Purpose\n\n## Key paths\n\n## Environment\n\n## Build and run\n\n## Constraints\n",
        ".agent-memory/03-tasks/active.md": frontmatter(
            "Active Work",
            "task",
            "Current task, scope, progress, and open questions.",
            status="in_progress",
            created=stamp,
            updated=stamp,
        )
        + "# Active Work\n\n## Current task\n\n## Scope\n\n## Progress\n\n## Open questions\n",
        ".agent-memory/03-tasks/HANDOFF.md": frontmatter(
            "Handoff",
            "task",
            "The shortest reliable path for another agent to continue this project.",
            status="active",
            created=stamp,
            updated=stamp,
        )
        + "# Handoff\n\n## Current state\n\n## Last verified result\n\n## Next step\n\n## Blockers\n\n## Relevant files\n",
        ".agent-memory/06-archive/.gitkeep": "",
    }


def init_memory(project: Path, update_global: bool = True, agents_file: Path | None = None) -> None:
    memory_root = project / ".agent-memory"
    for category_dir in CATEGORY_DIRS.values():
        (memory_root / category_dir).mkdir(parents=True, exist_ok=True)
    (memory_root / ".local").mkdir(parents=True, exist_ok=True)
    for relative, content in base_project_files(project).items():
        path = project / relative
        if not path.exists():
            atomic_write(path, content)
    ensure_gitignore(project, memory_root)
    agents = ensure_project_agents(project)
    if update_global:
        ensure_global_agents(agents_file or (Path.home() / ".codex" / "AGENTS.md"))
    rebuild_index(project)
    print(f"OK: engineering memory initialized")
    print(f"  project: {project}")
    print(f"  memory:  {memory_root}")
    print(f"  agents:  {agents}")
    if update_global:
        print(f"  user:    {agents_file or (Path.home() / '.codex' / 'AGENTS.md')}")


def ensure_gitignore(project: Path, memory_root: Path) -> None:
    try:
        result = subprocess.run(
            ["git", "-C", str(project), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return
        git_root = Path(result.stdout.strip()).resolve()
    except (OSError, subprocess.TimeoutExpired):
        return
    gitignore = git_root / ".gitignore"
    relative = os.path.relpath(memory_root / ".local", git_root).replace("\\", "/") + "/"
    lines = gitignore.read_text(encoding="utf-8", errors="replace").splitlines() if gitignore.exists() else []
    if relative not in {line.strip() for line in lines}:
        with gitignore.open("a", encoding="utf-8", newline="\n") as handle:
            if lines and lines[-1] != "":
                handle.write("\n")
            handle.write(relative + "\n")


def add_note(project: Path, category: str, title: str, summary: str, body: str, status: str = "active", tags: list[str] | None = None, source: str = "") -> Path:
    if category not in CATEGORY_DIRS or category == "archive":
        die(f"unsupported category: {category}")
    if status not in VALID_STATUS:
        die(f"unsupported status: {status}")
    category_dir = project / ".agent-memory" / CATEGORY_DIRS[category]
    category_dir.mkdir(parents=True, exist_ok=True)
    date_prefix = today()
    path = category_dir / f"{date_prefix}-{slugify(title)}.md"
    if path.exists():
        path = category_dir / f"{date_prefix}-{slugify(title)}-{now_local().strftime('%H%M%S')}.md"
    extra = {"source": source} if source else {}
    text = frontmatter(title, category, summary, status=status, tags=tags, **extra)
    text += f"# {title}\n\n{body.strip()}\n"
    atomic_write(path, text)
    rebuild_index(project)
    print(f"ADDED: {path}")
    return path


def note_metadata(path: Path) -> dict:
    data, body = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    heading, paragraph = first_heading_and_paragraph(body)
    return {
        "title": str(data.get("title") or heading or path.stem),
        "summary": str(data.get("summary") or paragraph or ""),
        "category": str(data.get("category") or ""),
        "status": str(data.get("status") or "active"),
        "updated": str(data.get("updated") or datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")),
        "path": path,
    }


def rebuild_index(project: Path) -> Path:
    memory_root = project / ".agent-memory"
    index_path = memory_root / "INDEX.md"
    entries = []
    for category, directory in CATEGORY_DIRS.items():
        root = memory_root / directory
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.md")):
            if path.name.startswith("."):
                continue
            meta = note_metadata(path)
            if not meta["category"]:
                meta["category"] = category
            meta["relative"] = path.relative_to(memory_root).as_posix()
            entries.append(meta)
    lines = [
        "# Engineering Memory Index",
        "",
        "> Generated by the `engineering-memory` skill. Read this file first, then open only relevant notes.",
        f"> Project root: `{project}`",
        f"> Updated: `{now_iso()}`",
        "",
        "## Start here",
        "",
    ]
    starts = [
        ("Project Context", "00-context/project.md"),
        ("Active Work", "03-tasks/active.md"),
        ("Handoff", "03-tasks/HANDOFF.md"),
    ]
    for label, relative in starts:
        if (memory_root / relative).exists():
            lines.append(f"- [{label}](<{relative}>)")
    sessions = sorted((memory_root / "04-sessions").glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True) if (memory_root / "04-sessions").exists() else []
    for path in sessions[:3]:
        lines.append(f"- [Recent session: {path.stem}](<04-sessions/{path.name}>)")
    lines.extend(["", "## Memory by category", ""])
    group_order = ["context", "decision", "troubleshooting", "task", "session", "reference"]
    for category in group_order:
        group = sorted((item for item in entries if item["category"] == category), key=lambda item: (item["updated"], item["title"]), reverse=True)
        if not group:
            continue
        lines.extend([f"### {CATEGORY_LABELS[category]}", "", "| Updated | Status | Title | Summary | File |", "|---|---|---|---|---|"])
        for item in group:
            summary = item["summary"].replace("|", "\\|").replace("\n", " ").strip()
            title = item["title"].replace("|", "\\|")
            updated = item["updated"][:10]
            lines.append(f"| {updated} | {item['status']} | {title} | {summary} | [open](<{item['relative']}>) |")
        lines.append("")
    lines.extend(
        [
            "## Raw conversation search",
            "",
            "Codex stores raw sessions outside the repository. Search them with:",
            "",
            "```powershell",
            'python "$CODEX_HOME\\skills\\engineering-memory\\scripts\\search_sessions.py" --project "<project>" --query "search terms"',
            "```",
            "",
            "Store only curated summaries and session IDs here; do not copy raw transcripts into Git.",
            "",
        ]
    )
    atomic_write(index_path, "\n".join(lines))
    return index_path


def checkpoint(project: Path, title: str, summary: str, body: str, session_id: str = "", status: str = "completed") -> Path:
    tags = ["session"] + ([f"session:{session_id}"] if session_id else [])
    return add_note(project, "session", title, summary, body, status=status, tags=tags, source=f"codex-session:{session_id}" if session_id else "codex-session")


def main() -> int:
    parser = argparse.ArgumentParser(description="Maintain a single, file-based engineering memory.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="initialize project memory and AGENTS.md")
    p_init.add_argument("--project", required=True)
    p_init.add_argument("--no-global", action="store_true")
    p_init.add_argument("--agents-file", default=str(Path.home() / ".codex" / "AGENTS.md"))

    p_global = sub.add_parser("global-ensure", help="ensure the managed user-level AGENTS.md block")
    p_global.add_argument("--agents-file", default=str(Path.home() / ".codex" / "AGENTS.md"))

    p_global_add = sub.add_parser("global-add", help="add a stable user-level memory")
    p_global_add.add_argument("--category", choices=sorted(GLOBAL_SECTIONS), required=True)
    p_global_add.add_argument("--text", required=True)
    p_global_add.add_argument("--agents-file", default=str(Path.home() / ".codex" / "AGENTS.md"))

    p_add = sub.add_parser("add", help="add a categorized note")
    p_add.add_argument("--project", required=True)
    p_add.add_argument("--category", choices=["context", "decision", "troubleshooting", "task", "session", "reference"], required=True)
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--summary", required=True)
    p_add.add_argument("--body", default="")
    p_add.add_argument("--body-file")
    p_add.add_argument("--status", default="active", choices=sorted(VALID_STATUS))
    p_add.add_argument("--tag", action="append", default=[])
    p_add.add_argument("--source", default="")

    p_checkpoint = sub.add_parser("checkpoint", help="store a curated session checkpoint")
    p_checkpoint.add_argument("--project", required=True)
    p_checkpoint.add_argument("--title", required=True)
    p_checkpoint.add_argument("--summary", required=True)
    p_checkpoint.add_argument("--body", default="")
    p_checkpoint.add_argument("--body-file")
    p_checkpoint.add_argument("--session-id", default="")
    p_checkpoint.add_argument("--status", default="completed", choices=sorted(VALID_STATUS))

    p_index = sub.add_parser("index", help="rebuild .agent-memory/INDEX.md")
    p_index.add_argument("--project", required=True)

    args = parser.parse_args()
    if args.command == "init":
        project = find_project_root(args.project)
        init_memory(project, update_global=not args.no_global, agents_file=Path(args.agents_file).expanduser())
        return 0
    if args.command == "global-ensure":
        path = ensure_global_agents(Path(args.agents_file).expanduser())
        print(f"OK: user-level memory block ensured: {path}")
        return 0
    if args.command == "global-add":
        global_add(Path(args.agents_file).expanduser(), args.category, args.text)
        return 0
    project = find_project_root(args.project)
    if args.command == "index":
        print(f"OK: index rebuilt: {rebuild_index(project)}")
        return 0
    body = args.body
    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
    if args.command == "add":
        add_note(project, args.category, args.title, args.summary, body, args.status, args.tag, args.source)
        return 0
    if args.command == "checkpoint":
        checkpoint(project, args.title, args.summary, body, args.session_id, args.status)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())