# Release checklist

Record the target environment, commit/image identity, migration head, verification
results, rollback reference, and unresolved blockers for each release. Use the
[deployment guide](docs/DEPLOYMENT.md) and [operations guide](docs/OPERATIONS.md).

## Engineering gates

- [ ] Run required backend lint, format check, typing, tests, and security audits.
- [ ] Run frontend lint, typecheck, tests, and production build from `apps/web`.
- [ ] Verify container builds and secret scanning through CI.
- [ ] Review reversible Alembic migrations and required runtime role grants.
- [ ] Validate environment secrets, allowed origins, auth redirects, private storage, and providers.

## Product and security acceptance

- [ ] Check student, teacher, and admin authorization and ownership through normal entry points.
- [ ] Exercise guest diagnostic, safe sign-in return, claim, cooldown, and result gating.
- [ ] Exercise assessment save/resume, deadline rejection, navigation, grading, and pinned documents.
- [ ] Exercise writing autosave, submit/retry, queued correction, and provenance.
- [ ] Exercise speaking microphone recovery, room authorization, audio-only transport, and expiry.
- [ ] Exercise transactional teacher booking and timezone confirmation.
- [ ] Verify checkout/webhook idempotency, allowances, refunds, and subscription changes in the intended mode.
- [ ] Verify anonymous practice, disconnect recovery, reporting, and cleanup.
- [ ] Inspect affected routes and overlays at narrow/wide widths, keyboard access, themes, and reduced motion.
- [ ] Confirm estimates, confidence, and unassessed modalities use accurate wording.

## Operational acceptance

- [ ] Confirm health checks, worker queues, one scheduler, quotas, and feature controls.
- [ ] Verify a recoverable database/object backup and the matching restore procedure.
- [ ] Record actual performance, provider quality/cost, and retention evidence where required.
- [ ] Confirm a compatible rollback path and incident owner.
- [ ] Report skipped, failed, fixture-only, and live-unverified checks accurately.
- [ ] Update the project tracker with status, evidence, and blockers.
