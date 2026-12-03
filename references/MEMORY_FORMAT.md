# Engineering Memory Format

## Directory contract

```text
<project>/
├── AGENTS.md
└── .agent-memory/
    ├── INDEX.md
    ├── 00-context/
    ├── 01-decisions/
    ├── 02-troubleshooting/
    ├── 03-tasks/
    │   ├── active.md
    │   └── HANDOFF.md
    ├── 04-sessions/
    ├── 05-references/
    ├── 06-archive/
    └── .local/
```

`INDEX.md` is generated. `06-archive` stores superseded notes. `.local/` is git-ignored and may contain machine-local references, but not secrets.

## Routing

| Knowledge | Destination |
|---|---|
| Stable cross-project preference, technique, tool note, or rule | User-level `~/.codex/AGENTS.md` |
| Project purpose, environment, paths, build/run, constraints | `00-context/` |
| Chosen architecture or design and rationale | `01-decisions/` |
| Symptom, root cause, failed attempts, verified fix | `02-troubleshooting/` |
| Current task, progress, blockers | `03-tasks/active.md` |
| Shortest continuation path for another agent | `03-tasks/HANDOFF.md` |
| Curated summary of a meaningful session | `04-sessions/` |
| Documentation, commands, external references | `05-references/` |
| Obsolete or replaced notes | `06-archive/` |

## Note minimum

Every durable note has frontmatter with `title`, `category`, `summary`, `status`, `created`, `updated`, and `tags`. Add `source` when useful.

Write only durable, verified knowledge. Record the reason and evidence, not a transcript. Never store passwords, tokens, private keys, cookies, or sensitive personal data.

## Maintenance

- Search the index before creating a note.
- Update an existing note when the same subject is being corrected or extended.
- Archive notes that are no longer true.
- Keep project-specific facts out of user-level `AGENTS.md`.
- Rebuild `.agent-memory/INDEX.md` after manual edits with the skill's `memory.py index` command.