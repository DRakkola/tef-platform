# AI speaking operations

## Before release

1. Finish existing live AI calls before switching the API and browser client. Historical reports remain readable. The new audio handler needs a session snapshot and consent. It does not resume an old live socket.
2. Test Alembic revision `0066_speaking_studio` on staging, then migrate the target database before starting the new API and worker. A database downgrade to the old required score columns cannot represent unassessed skills. Preserve the migrated database if reverting the app.
3. Enable the existing Google integration and private object storage. Check access to the models configured by `GEMINI_LIVE_MODEL`, `GEMINI_TTS_MODEL`, `SPEAKING_STT_MODEL`, `SPEAKING_BATCH_MODEL` and `GEMINI_EVAL_MODEL`. Run Celery worker and beat. The feedback job runs every 15 seconds. The deletion sweep runs every five minutes.
4. Route the authenticated WebSocket upgrade to FastAPI. The approved exception permits WSS for AI speech. Human sessions use WebRTC media and signaling only over the socket. In production the WSS origin must receive the HttpOnly access cookie and the web origin must be allowed by the API. Check both in staging.
5. In **Administration → Expression orale**, import previous scenarios as drafts if applicable. Review the converted facts, conditions and objections. Each import handles up to 50 records and leaves existing revisions intact. Publish personas and shared rubrics before using them. Assign a scenario to A, B or free practice, then publish it. Publish an A/B pair in **Simulations TEF** to enable full simulations. The system never invents a pairing when none is available.
6. Exercise a real microphone on desktop and mobile, with headphones and speakers. Test quiet answers, overlap, a short acknowledgment, a genuine interruption, a pause, reconnection, preparation expiry, early finish and both consent choices. Confirm the ledger and private storage with staging data.

## How a session works

Published versions are selected at creation. Simulations rotate through approved pairs, oldest attempt first after exhaustion. A and B allow 300 and 600 seconds. The existing preparation interval lasts at most 60 seconds. Only connected time consumes minutes. The server reserves seconds at connection and settles elapsed usage when the socket closes.

The server transcribes French microphone audio independently from the examiner. Interim captions can change. A real interruption stops queued playback. The next reply receives the interruption and heard history. Acknowledgments and explicit policy matches use normalized phrases. Author conditions accept alternatives separated by `|`. The examiner improvises within a stage. A clear blocked request triggers a redirect, then a warning, then termination. The review log contains a short transcript excerpt. Test new rules for false positives and paraphrases before publishing.

The voice sample uses tagged TTS. The live examiner uses native expressive audio with persona instructions. For the synthetic comparison use `PYTHONPATH=. uv run python scripts/benchmark_speaking.py /path/to/synthetic-fr.wav` from `apps/api`. This sends the synthetic file to Google and prints transcript samples. Use 16 kHz mono PCM16. The TTS measurement starts with an already written reply and excludes dialogue generation.

## Evidence and retention

Student audio is processed only with consent. Without replay, the worker deletes temporary clips after grading. Failed and abandoned temporary clips are swept using session state and a 24-hour fallback. Replay access expires 30 days after consent or on revocation. Issued links last up to two minutes, bounded by expiry. New links stop 62 seconds before expiry to allow for the storage provider's minimum link lifetime and signing time. Physical deletion depends on worker health and storage availability. The text report and review log are separate from the recording.

The worker checks the original transcript against a second verbatim pass. It retains uncertain passages for review and excludes them from ratings and adjustments. Long sessions keep verified text and cap inline audio for multimodal grading at 16 MB of encoded audio per section. Only turns with audio attached can support pronunciation and fluency ratings. A section estimate requires at least two confirmed turns, 40 words and four supported ratings. For a full simulation both sections need sufficient evidence. Language estimates are formative and uncalibrated. Local bonuses and penalties have their own total.

## References

The [TEF Canada test format](https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/passation/) informs the timed tasks. The implementation uses [Google Live Transcribe](https://aistudio.google.com/docs/live-api/live-transcribe), [native Live audio](https://ai.google.dev/gemini-api/docs/live-guide) and [speech generation](https://aistudio.google.com/docs/speech-generation) for previews. The session components adapt [ChatCN Voice Session](https://chatcn.dev/docs/components/voice-session).
