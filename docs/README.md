# Docs

| Doc | Written | Source |
| --- | --- | --- |
| [IMPLEMENTATION.md](IMPLEMENTATION.md) — Implementation Guide | Nov 27, 2026 | https://claude.ai/artifact/EmKnVEqGTeyiyJJXWiE2UP |
| [ADR.md](ADR.md) — Architecture Decision Records | Nov 26, 2026 | https://claude.ai/artifact/1H41jj2s7czQy8vKxYxqPD |
| [PRD.md](PRD.md) — PRD and Architecture | Nov 24, 2026 | https://claude.ai/artifact/Sv4pUKV3n8AFkrN3jMpgrq |

## Precedence

The docs were written in the order PRD → ADR → Implementation Guide. When they conflict, the most recent one wins:

1. **IMPLEMENTATION.md** — ultimate source of truth
2. **ADR.md**
3. **PRD.md**

Known PRD conflicts are listed in IMPLEMENTATION.md §7. Superseded PRD and ADR text is kept, with a dated note beside it.

## Canonical copies

Since Dec 1, 2026 these files are the canonical copies: edit them here. The Claude Docs originals linked above are frozen.

- The files were exported from Claude Docs on Nov 27, 2026.
- The export dropped four pending suggestions on ADR-005. They were accepted both here and in the Claude Docs original.
- Links between the docs are relative. The Claude Docs links appear only in the table above.
- The PRD's architecture diagram didn't survive the export. It was redrawn in Mermaid to show the current architecture. The original drawing, which shows the superseded design, is still in the Claude Docs PRD.

`contracts/` holds prose specs that sit beside the JSON schemas in `/schemas` (IMPLEMENTATION.md §2).

[measurements.md](measurements.md) defines each per-track measurement and the offline track convention (F4).

[findings.md](findings.md) defines the octave regions, masking, the reference relation, the finding rules, keys, ranking and the report size budget (F5). The synthetic-fault suite that gates them is in [`tests/faults/`](../tests/faults/README.md).

[mcp.md](mcp.md) covers the MCP service: running the daemon, connecting Claude Code and Claude Desktop, the tools, the prompt and the validator (F6).
