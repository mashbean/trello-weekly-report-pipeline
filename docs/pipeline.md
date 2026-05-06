# Pipeline

```mermaid
flowchart LR
  A["Older Trello JSON"] --> C["extract_trello_delta.py"]
  B["Newer Trello JSON"] --> C
  C --> D["Factual delta packet"]
  D --> E["PM synthesis prompt"]
  E --> F["Weekly report Markdown"]
  F --> G["PDF / deck / meeting notes"]
```

## Step 1: Extract Facts

The extractor should remain factual:

- board metadata
- list counts
- focus/sprint order by Trello card position
- added cards
- moved cards
- completed cards
- archived cards
- changed assignees, labels, due dates, card names, and descriptions
- new comments
- overdue cards
- stale cards

It should not decide what the work means.

## Step 2: Synthesize Meaning

The PM synthesis step turns facts into meeting language:

- summarize comment meaning
- identify current phase
- define a completion standard
- propose the next stage
- identify the DRI
- separate collaborators from owners
- flag missing ownership
- flag work that is too large and needs milestones
- decide whether backlog items are schedulable

## Step 3: Produce the Report

The report should be useful for a manager or team lead in under five minutes.

Quality bar:

- active focus items stay in Trello order
- every active item has a DRI or an ownership warning
- large work is translated into weeks or milestones
- comments are synthesized into progress, not pasted as raw logs
- operations stay concise
- backlog is grouped by schedulability
- the final section makes decisions and risks obvious
- no implementation details from Trello leak into the final report

## Optional Timeline

A simple Gantt chart can help, but label it as a management estimate. It should
not be treated as a formal engineering schedule unless a project owner confirms
dates and dependencies.
