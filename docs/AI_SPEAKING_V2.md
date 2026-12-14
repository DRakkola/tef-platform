# AI speaking operations

## Before release

1. Finish existing live AI calls before switching the API and browser client. Historical reports remain readable. The new audio handler needs a session snapshot and consent. It does not resume an old live socket.
2. Test through Alembic revision `0067_speaking_incidents` on staging, then migrate the target database before starting the new API and worker. The migration moves recent incident metadata out of revisions, discards old incident excerpts and removes expired events. Back up first. A schema downgrade drops the new incident table. Use the catalog rollback below to revert content while keeping review history.
3. Enable the existing Google integration and private object storage. Check access to the models configured by `GEMINI_LIVE_MODEL`, `GEMINI_TTS_MODEL`, `SPEAKING_STT_MODEL`, `SPEAKING_BATCH_MODEL` and `GEMINI_EVAL_MODEL`. Run Celery worker and beat. The feedback job runs every 15 seconds. The deletion sweep runs every five minutes.
4. Route the authenticated WebSocket upgrade to FastAPI. The approved exception permits WSS for AI speech. Human sessions use WebRTC media and signaling only over the socket. In production the WSS origin must receive the HttpOnly access cookie and the web origin must be allowed by the API. Check both in staging.
5. For the Canada edition, follow the release procedure below. Keep the complete review file and JSON private. They include reserved exam topics, hidden facts and grading instructions.
6. Exercise a real microphone on desktop and mobile, with headphones and speakers. Test quiet answers, overlap, a short acknowledgment, a genuine interruption, a pause, reconnection, preparation expiry, early finish and both consent choices. Confirm the ledger and private storage with staging data.

## Canada library release

The source of truth for edition `canada-fr-1` is `apps/api/app/modules/speaking/library_fr.py`. The importer is separate from startup seeding. No publication takes place on application startup or migration. Keep the edition in review until the owner approves the authored material and results.

From `apps/api` on an isolated review database, set `ADMIN_ID` to an active administrator UUID and check the configured database before using the importer.

```sh
uv run alembic upgrade head
uv run python -m app.cli.speaking_library draft --admin "$ADMIN_ID"
```

There are 46 assets. Review eight voices, three rubrics, the global policy, 28 scenarios and six pairs. A repeated identical import creates no additional revisions. Review conflicting local edits before proceeding. Avoid publishing individual assets during review.

After final owner approval, use `uv run python -m app.cli.speaking_library activate --admin "$ADMIN_ID"` on the intended target. One transaction publishes the assets and selects the edition for new sessions. Check for exactly 16 standalone choices (six A, six B, four free). Verify that the other 12 scenarios are accessible only through the six approved pairs. Older work stays in the studio and existing session snapshots keep their content.

To restore the previous selection and policy, run `uv run python -m app.cli.speaking_library rollback --admin "$ADMIN_ID"`. Check the earlier practice list and pairs. Published revisions and student history remain available.

## How a session works

Published versions are selected at creation. Simulations rotate through approved pairs, oldest attempt first after exhaustion. A and B allow 300 and 600 seconds. The existing preparation interval lasts at most 60 seconds. Only connected time consumes minutes. The server reserves seconds at connection and settles elapsed usage when the socket closes.

The server transcribes French microphone audio independently from the examiner. Interim captions can change. A real interruption stops queued playback. The next reply receives the interruption and heard history. Acknowledgments and explicit policy matches use normalized phrases. Author conditions accept alternatives separated by `|`. Unfamiliar phrasing can trigger a bounded semantic check. On timeout, local conditions and prior state remain available. The examiner may need clarification. Check paraphrases with each role before release.

In A, each contact has 12 facts and can answer in any order. In B, the friend acknowledges arguments and raises one outstanding concern at a time. A single nudge follows 10, 8 or 6 seconds of silence depending on difficulty. The B1, B2 and C1 labels are editorial difficulty choices. Training adjustments have separate totals and require confirmed evidence. Counting questions or obtaining agreement earns no points.

Free practice lasts up to 15 minutes. The first eligible report establishes the baseline. Later reports compare it with the preceding eligible attempt and the previous attempt on that task. By default a skill below 75/100 on the current attempt and at least one other of the last five eligible attempts is recurring. This is a coaching heuristic. The student can change up to two priorities. Help requests and recognized repetitions of supplied phrases are excluded from independent evidence.

## Incident review

Open **Administration → Expression orale → Incidents**. Review the session chronology and category (attempted override, disclosure, external task, harassment, persistent digression or privacy). Older migrated events may lack a category or excerpt. Check whether a statement was a quotation, clarification, hesitation or request for help before confirming a violation. A digression needs a gentle reminder before it can count. Three strikes across both sections and reconnects lead to redirection, warning and termination in that order.

Privacy interventions carry zero strikes and contain no excerpt. Use fictitious contact details. Detected sensitive turns are masked and excluded from replay, including later detections during verification. No audio is attached to cases. Redaction is heuristic and can miss unusual phrasing.

Record a short factual note without personal details and select confirmed, false positive or inconclusive. Choose inconclusive when evidence is insufficient. Corrections append a decision with reviewer and timestamp. Reload when another reviewer has saved a newer decision. Reviews do not change accounts or credits. The API hides excerpts at 30 days and cases at 90 days from occurrence. Monitor the periodic cleanup worker for physical deletion.

The voice sample uses tagged TTS. The live examiner uses native expressive audio with persona instructions. For the synthetic comparison use `PYTHONPATH=. uv run python scripts/benchmark_speaking.py /path/to/synthetic-fr.wav` from `apps/api`. This sends the synthetic file to Google and prints transcript samples. Use 16 kHz mono PCM16. The TTS measurement starts with an already written reply and excludes dialogue generation.

## Evidence and retention

Student audio is processed only with consent. Without replay, the worker deletes temporary clips after grading. Failed and abandoned temporary clips are swept using session state and a 24-hour fallback. Replay access expires 30 days after consent or on revocation. Issued links last up to two minutes, bounded by expiry. New links stop 62 seconds before expiry to allow for the storage provider's minimum link lifetime and signing time. Physical deletion depends on worker health and storage availability. The text report and review log are separate from the recording.

The worker checks the original transcript against a second verbatim pass. It retains uncertain passages for review and excludes them from ratings and adjustments. Long sessions keep verified text and cap inline audio for multimodal grading at 16 MB of encoded audio per section. Only turns with audio attached can support pronunciation and fluency ratings. A section estimate requires at least two confirmed turns, 40 words and four supported ratings. For a full simulation both sections need sufficient evidence. Language estimates are formative and uncalibrated. Local bonuses and penalties have their own total.

## Verification on 14 December 2026

- 90 targeted API tests and 38 frontend tests passed. Included all 28 authored conversations with simulated inputs, access control, rotation, privacy, retention, progress and rollback. API tests used the repository default `LEARNING_PAID_PACKAGES_ENABLED=false`.
- A disposable PostgreSQL 17 instance passed migration up, down and up, grant checks, import, catalog selection and rollback. No production data was used.
- Both browser suites passed with fixtures in light and dark themes at 390, 768, 1024 and 1440 px. Checked overflow, keyboard controls, coaching choices, report and review flows. The standalone review opened at phone and desktop widths, with 28 expandable topics and eight playable generated samples.
- Eight synthetic French text turns sent to the live voice provider produced first audio in 1.36–1.89 seconds. This excludes microphone capture and transcription. The first run exposed an incorrect driving-school notice period and an incorrect rain contingency. After adding paraphrases and tightening the instructions, the repeat returned 48 hours and indoor sorting. A separate intent probe hit a provider 503 and a timeout. Test unfamiliar wording, interruptions, accents, hesitations and real microphone latency in staging. Verify both consent paths, replay expiry and credit settlement before release.
- Scoped Ruff, web lint and production build completed. The web build has chunk-size warnings. Broader checks remain open. Four API modules cannot collect due to a missing SubSkill import, six frontend tests outside speaking failed, mypy reported 99 errors, Bandit flagged three existing provider assertions and the dependency audit reported 75 findings in seven packages.

## References

The [TEF Canada test format](https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/passation/) informs the timed tasks. The implementation uses [Google Live Transcribe](https://aistudio.google.com/docs/live-api/live-transcribe), [native Live audio](https://ai.google.dev/gemini-api/docs/live-guide) and [speech generation](https://aistudio.google.com/docs/speech-generation) for previews. The session components adapt [ChatCN Voice Session](https://chatcn.dev/docs/components/voice-session).
