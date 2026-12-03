#!/usr/bin/env python3
"""Search Codex JSONL session history without copying raw transcripts."""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Iterable, Iterator

try:
    import zstandard as zstd
except ImportError:
    zstd = None


def normalize_path(value: str) -> str:
    return os.path.normcase(os.path.normpath(value))


def path_is_within(candidate: str, root: str) -> bool:
    candidate_norm = normalize_path(candidate)
    root_norm = normalize_path(root)
    return candidate_norm == root_norm or candidate_norm.startswith(root_norm + os.sep)


def iter_session_lines(path: Path) -> Iterator[str]:
    if path.suffix == ".zst":
        if zstd is None:
            raise RuntimeError("zstandard is required to read .jsonl.zst sessions: python -m pip install --user zstandard")
        with path.open("rb") as handle:
            with zstd.ZstdDecompressor().stream_reader(handle) as reader:
                with io.TextIOWrapper(reader, encoding="utf-8", errors="replace") as text:
                    for line in text:
                        yield line
    else:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                yield line


def content_text(payload: dict) -> str:
    content = payload.get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for item in content:
        if isinstance(item, dict):
            text = item.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "\n".join(parts)


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def snippet(text: str, terms: list[str], size: int) -> str:
    normalized = collapse(text)
    folded = normalized.casefold()
    positions = [folded.find(term) for term in terms if folded.find(term) >= 0]
    if not positions:
        return normalized[:size]
    center = min(positions)
    start = max(0, center - size // 3)
    end = min(len(normalized), start + size)
    prefix = "..." if start else ""
    suffix = "..." if end < len(normalized) else ""
    return prefix + normalized[start:end].strip() + suffix


def read_session(path: Path, project_root: str | None, since_epoch: float | None) -> tuple[dict, list[dict]]:
    meta: dict = {}
    messages: list[dict] = []
    try:
        for line in iter_session_lines(path):
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            obj_type = obj.get("type")
            payload = obj.get("payload") or {}
            if obj_type == "session_meta" and not meta:
                meta = {
                    "session_id": payload.get("session_id") or payload.get("id") or "",
                    "timestamp": payload.get("timestamp") or obj.get("timestamp") or "",
                    "cwd": payload.get("cwd") or "",
                }
                if since_epoch is not None:
                    try:
                        from datetime import datetime
                        stamp = meta["timestamp"].replace("Z", "+00:00")
                        if datetime.fromisoformat(stamp).timestamp() < since_epoch:
                            return meta, []
                    except (ValueError, TypeError):
                        pass
                if project_root and meta["cwd"] and not path_is_within(meta["cwd"], project_root):
                    return meta, []
            if obj_type != "response_item" or payload.get("type") != "message":
                continue
            role = payload.get("role")
            if role not in {"user", "assistant"}:
                continue
            text = content_text(payload)
            if not text or text.lstrip().startswith("<environment_context>"):
                continue
            messages.append(
                {
                    "role": role,
                    "timestamp": obj.get("timestamp", ""),
                    "text": text,
                }
            )
    except (OSError, RuntimeError, json.JSONDecodeError):
        return meta, []
    return meta, messages


def search(sessions_dir: Path, project_root: str | None, query: str, limit: int, snippet_size: int, since_epoch: float | None) -> list[dict]:
    terms = [term.casefold() for term in query.split() if term]
    if not terms:
        raise ValueError("query must not be empty")
    results = []
    paths = sorted(sessions_dir.rglob("*.jsonl")) + sorted(sessions_dir.rglob("*.jsonl.zst"))
    for path in paths:
        meta, messages = read_session(path, project_root, since_epoch)
        for message in messages:
            folded = message["text"].casefold()
            if all(term in folded for term in terms):
                results.append(
                    {
                        "session_id": meta.get("session_id") or path.stem,
                        "project": meta.get("cwd") or "",
                        "timestamp": message.get("timestamp") or meta.get("timestamp") or "",
                        "role": message["role"],
                        "file": str(path),
                        "snippet": snippet(message["text"], terms, snippet_size),
                    }
                )
                if len(results) >= limit:
                    return results
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Search raw Codex session history.")
    parser.add_argument("--query", required=True, help="all whitespace-separated terms must match")
    parser.add_argument("--project", help="limit to sessions whose cwd is inside this project")
    parser.add_argument("--sessions-dir", default=str(Path.home() / ".codex" / "sessions"))
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--snippet-size", type=int, default=500)
    parser.add_argument("--since", help="ISO date, for example 2026-01-01")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    since_epoch = None
    if args.since:
        try:
            from datetime import datetime, timezone
            since_epoch = datetime.fromisoformat(args.since).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            print(f"ERROR: invalid --since date: {args.since}", file=sys.stderr)
            return 2
    sessions_dir = Path(args.sessions_dir).expanduser()
    if not sessions_dir.is_dir():
        print(f"ERROR: sessions directory not found: {sessions_dir}", file=sys.stderr)
        return 2
    try:
        results = search(sessions_dir, args.project, args.query, max(1, args.limit), max(120, args.snippet_size), since_epoch)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    if not results:
        print("No matching user/assistant messages found.")
        if zstd is None:
            print("Note: compressed .jsonl.zst sessions were skipped; install zstandard to search them.", file=sys.stderr)
        return 0
    for index, item in enumerate(results, 1):
        print(f"## Match {index}")
        print(f"- time: {item['timestamp']}")
        print(f"- role: {item['role']}")
        print(f"- session: {item['session_id']}")
        if item["project"]:
            print(f"- project: {item['project']}")
        print(f"- file: {item['file']}")
        print("")
        print(f"> {item['snippet']}")
        print("")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())