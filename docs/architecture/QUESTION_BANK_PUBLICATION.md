# Question validation and publication — 20 November 2026

The user requested validation and publication of the full 214-question bank, then
explicitly approved five versioned source corrections. Publication uses the normal
question lifecycle and its blocking validation gates. It is recorded as requested
automated publication, not independent pedagogical review or official TEF calibration.

**Result:** all 214 questions are published. No items were blocked or failed in the
final operation. The five approved corrections were saved before publication, and
every question has a current frozen published snapshot with its V2 skill assignments.

## Approved corrections

| Item | Change |
| --- | --- |
| B10 | Use `j’` before the blank and replace the competing `vais` distractor with `allais`; retain `irai` as the key. |
| B22 | Establish the past reporting frame with `La semaine dernière… le lendemain`; retain `viendrait` as the key. |
| B37 | Establish `café` as the uniquely compatible masculine singular beverage after `je bois un`. |
| B42 | Describe a clear, cloudless midday sky so `bleu` is unambiguous. |
| B62 | Send an invitation to invite friends to a birthday; replace the unrelated digital-technology tag with contextual lexical meaning. |

Each original working question revision is frozen before editing. The corrections
advance the five questions to v3 and revise four documents using the shared-document
authoring service. Stable option identities, portable answer keys, rich Markdown,
structured gap blocks, and reviewed weighted skill contexts stay synchronized.
Original imported records and existing document/question/group snapshots are retained.
The actor, reason, before/after content, and explicit user approval are audited.

## Shared-document gap validation

Twenty Section C questions deliberately have no separate prompt: each identifies a
blank in a shared document. The validator now derives its validation context from
that candidate-visible block only when the stimulus external ID, source revision,
block ID, and gap ID all match. The stored prompt stays unchanged. Missing or
incorrect references, private blocks, and genuinely empty questions remain blocked.

## Publication operation

```powershell
uv run python -m app.cli.publish_questions --actor-id <active-admin-uuid> --report <report.json>
```

This command performs the requested write operation. It requires an active admin,
validates every question, and invokes draft/rejected → review → approved → published
through `QuestionLifecycleService`. Invalid questions stay unpublished with a
persisted validation report. Archived questions are preserved. Already published
questions are revalidated without being published again.

Each question is processed in its own transaction. Question rows and their current
stimuli are locked during validation/publication. Content and old snapshot digests
are checked before commit. If a working revision is already frozen, a new revision
is allocated instead of overwriting it. The batch writes a resumable progress report
and records failures separately; rerunning does not duplicate published snapshots.

Publication does not change exercise content or rewrite student results. Existing
group versions and their pinned document/question revisions remain immutable;
selecting newer question revisions in a group is a separate authoring operation.

## Verification

The first read-only audit checked all 214 questions. It found 20 promptless shared
gaps and one missing answer key. The five approved corrections and all 20 gaps passed
a configured-database rehearsal, which rolled back and verified existing frozen
versions unchanged. The focused backend suite passed 78 tests covering lifecycle
gates, admin authorization, source-gap validation, immutable revisions, safe reruns,
blocked items, and rollback on unexpected content changes. Targeted Ruff, formatting,
and Bandit also pass.

Session artifacts are under `question-publication-2026-11-20/`: `preflight.json`,
`correction-rehearsal.json`, `corrections-applied.json`, `applied.json`, and protected
before/after verification reports. Nonblocking validation warnings (for example,
missing distractor rationales and repeated generic prompts on different documents)
are retained rather than suppressed.
