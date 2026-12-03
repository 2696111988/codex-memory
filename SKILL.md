---
name: engineering-memory
description: 建立和维护单一、可跨对话、可跨 Agent 的工程持久记忆。用于项目开始或继续工作时读取记忆，工作结束时保存项目事实/决策/排障/任务交接/会话摘要，把稳定通用技巧写入用户级 AGENTS.md，以及检索 Codex 原始会话历史。用户提到记住、继续上次工作、接手、交接、查以前对话、整理记忆或跨对话上下文时使用。
---

# Engineering Memory

## Core model

Use one write path and one source of truth:

- User-level reusable memory: `~/.codex/AGENTS.md`
- Project memory: `<project>/.agent-memory/`
- Project entry: `<project>/AGENTS.md`
- Raw conversation history: Codex-managed session files, searched read-only

Do not create a second memory system, copy raw transcripts into the repository, or duplicate the same fact across `AGENTS.md` and `.agent-memory`.

## Start substantial project work

Before acting on a non-trivial task:

1. Read the applicable user and project `AGENTS.md`.
2. If `<project>/.agent-memory/INDEX.md` exists, read it.
3. Read `.agent-memory/03-tasks/active.md` and `.agent-memory/03-tasks/HANDOFF.md`.
4. Open only the memory notes relevant to the current task.
5. If the memory does not exist and the work is likely to span sessions, initialize it.

Do not initialize project memory for a one-off question or a trivial edit.

## Initialize

From the project root:

```powershell
python -X utf8 "$env:USERPROFILE\.codex\skills\engineering-memory\scripts\memory.py" init --project "<project-root>"
```

This creates the category directories, `INDEX.md`, active task, handoff, project `AGENTS.md` integration, and the managed user-level block in `~/.codex/AGENTS.md`. It is idempotent.

## Route new knowledge

| Knowledge | Destination |
|---|---|
| Stable preference, reusable technique, tool note, universal rule | `~/.codex/AGENTS.md` |
| Project purpose, environment, paths, build/run commands, constraints | `.agent-memory/00-context/` |
| Architecture or technical decision and rationale | `.agent-memory/01-decisions/` |
| Bug symptom, root cause, failed attempts, verified fix | `.agent-memory/02-troubleshooting/` |
| Current task and progress | `.agent-memory/03-tasks/active.md` |
| Short continuation path for another agent | `.agent-memory/03-tasks/HANDOFF.md` |
| Meaningful session summary | `.agent-memory/04-sessions/` |
| Documentation, commands, links, external references | `.agent-memory/05-references/` |
| Superseded knowledge | `.agent-memory/06-archive/` |

Use `global-add` only for durable cross-project knowledge:

```powershell
python -X utf8 "$env:USERPROFILE\.codex\skills\engineering-memory\scripts\memory.py" global-add `
  --category techniques `
  --text "Always run the smallest relevant tests before claiming completion."
```

Allowed categories: `preferences`, `techniques`, `tools`, `rules`.

Create a project note with the script, not by hand, so the index stays valid:

```powershell
python -X utf8 "$env:USERPROFILE\.codex\skills\engineering-memory\scripts\memory.py" add `
  --project "<project-root>" `
  --category troubleshooting `
  --title "PCIe clock missing causes NVMe detection failure" `
  --summary "The SSD was absent because the reference clock was not connected." `
  --body-file "<temporary-markdown-file>" `
  --status completed `
  --tag nvme `
  --tag pcie
```

Before adding a note, search `.agent-memory/INDEX.md`. If an existing note covers the same subject, update or replace it instead of making a near duplicate.

## Handoff contract

Keep `.agent-memory/03-tasks/HANDOFF.md` short and current:

- Current state
- Last verified result
- Next step
- Blockers
- Relevant files

A new Agent should be able to continue from `AGENTS.md` → `INDEX.md` → `HANDOFF.md` without reading old chats.

## Session checkpoint

At the end of meaningful work, save a curated session summary, not the transcript:

```powershell
python -X utf8 "$env:USERPROFILE\.codex\skills\engineering-memory\scripts\memory.py" checkpoint `
  --project "<project-root>" `
  --title "Implemented project memory layout" `
  --summary "Added the memory structure, index generator, and Codex session search." `
  --body-file "<temporary-markdown-file>" `
  --session-id "<optional Codex session id>"
```

The body should record objective, work completed, decisions, problems, verification, and next step. The script writes to `04-sessions/` and rebuilds the index.

## Search raw conversations

Codex keeps the raw session history. Search user and assistant messages without copying them into the repository:

```powershell
python -X utf8 "$env:USERPROFILE\.codex\skills\engineering-memory\scripts\search_sessions.py" `
  --project "<project-root>" `
  --query "PCIe NVMe clock" `
  --limit 20
```

For detailed problem reconstruction, first use the project index and session summaries, then search raw sessions by exact identifiers, error text, file path, command, or decision.

Compressed `.jsonl.zst` sessions require the `zstandard` Python package:

```powershell
python -m pip install --user zstandard
```

## Update rules

- Record verified decisions and outcomes, not speculation or transient plans.
- Include why the fact matters and the evidence/source.
- Update an existing note when correcting it; archive the old version when history matters.
- Keep notes small and retrievable. Do not paste large logs or code dumps.
- Keep `AGENTS.md` as a map and constraints file, not an encyclopedia.
- Do not store passwords, tokens, private keys, cookies, recovery codes, or sensitive personal data.
- Keep raw sessions and machine-local paths out of Git; only curated notes belong in the repository.
- Rebuild the index after manual edits:

```powershell
python -X utf8 "$env:USERPROFILE\.codex\skills\engineering-memory\scripts\memory.py" index --project "<project-root>"
```

Read `references/MEMORY_FORMAT.md` for the complete directory and note contract.