# Trello Weekly Report Pipeline

Turn two Trello board JSON exports from different points in time into a concise
weekly work record.

This repository is intentionally generic. It does not include real board data,
team names, customer names, PDFs, or examples from a private organization.

## What It Produces

The pipeline helps produce a weekly report that answers:

- What changed this week?
- Which high-priority work items moved forward?
- Who is directly responsible for the next action?
- What is blocked, stale, overdue, or missing ownership?
- What needs a meeting decision?
- What is the rough timeline for active work?

## Core Concepts

You can map these concepts to your own Trello lists:

- **Focus / Sprint**: high-leverage work. Items are priority-ordered by Trello
  card position; the top card is the highest priority.
- **Operations**: recurring or small work that keeps the team, product, or
  organization running.
- **Backlog / Todo**: work that is not active yet but should be considered.
- **Done**: newly completed work in this reporting period.
- **Archived**: old completed work moved out of active reporting.

By default the extractor recognizes common list names such as `Sprint`,
`Operation`, `To-do`, `Done`, and `Archived`. You can override names from the
command line.

## Repository Contents

- `scripts/extract_trello_delta.py` - turns two Trello JSON exports into a
  factual delta packet.
- `prompts/pm-synthesis.md` - prompt for turning the delta packet into a
  management-oriented weekly report.
- `templates/weekly-report-template.md` - generic report template.
- `docs/pipeline.md` - process and quality rules.

## Quick Start

1. Export two Trello JSON snapshots from the same board.

2. Generate a factual delta packet:

   ```bash
   python3 scripts/extract_trello_delta.py \
     --old "/path/to/older-board-export.json" \
     --new "/path/to/newer-board-export.json" \
     --out "outputs/weekly-delta.md"
   ```

3. Feed `outputs/weekly-delta.md` into an LLM together with
   `prompts/pm-synthesis.md`.

4. Use `templates/weekly-report-template.md` as the target shape.

5. Render the accepted Markdown into PDF using your preferred PDF tool.

## Optional List Mapping

If your board uses custom list names:

```bash
python3 scripts/extract_trello_delta.py \
  --old older.json \
  --new newer.json \
  --out outputs/weekly-delta.md \
  --focus-list "This Week" \
  --operation-list "Ops" \
  --todo-list "Backlog" \
  --done-list "Done" \
  --archive-list "Archive"
```

## Safety Rules

- Do not commit raw Trello exports.
- Do not commit generated reports that contain private team or customer data.
- Keep real names, client names, grants, finance, legal, account, and internal
  project details out of public examples.
- Redact output before sharing it outside your organization.

## License

MIT
