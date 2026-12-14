# Privacy Architecture & Data Classification Map

This document records data categories, access boundaries, and target retention and
deletion policies. Review date is 12 December 2026. Verify deployment settings,
provider terms, and scheduled cleanup before treating a policy target as enforced
behavior. Outstanding verification is tracked in the
[technical debt register](TECHNICAL_DEBT.md).

---

## 1. Data Classification Inventory

| Data Category | Specific Elements | Purpose | Storage Location | Retention Horizon | Access Restriction | Deletion / Anonymization Policy |
|:---|:---|:---|:---|:---|:---|:---|
| **Account Credentials** | Email, Argon2id password hash, role, active status | Identity, authentication, and RBAC | PostgreSQL (`users`) | Duration of account lifecycle | Account owner, Admin | **Anonymized**: Email replaced with `deleted_{uuid}@anonymized.local`, hash cleared |
| **Student Profile** | Target CEFR/NCLC level, exam target date | Study planning and personalization | PostgreSQL (`student_profiles`) | Duration of account lifecycle | Account owner, assigned teachers | **Hard Delete** upon account deletion |
| **Assessment Attempts** | Selected answers, section timestamps, calculated scores | Skill assessment & diagnostic testing | PostgreSQL (`attempts`, `attempt_answers`, `attempt_scores`) | Account lifecycle + 180 days | Student, Admin | Anonymized; aggregated scores preserved for curriculum calibration |
| **Writing Drafts & Revisions** | In-progress draft revisions, autosave timestamps | Exam resilience and stale-write defense | PostgreSQL (`writing_draft_revisions`) | 7 days from revision creation | Student | General retention worker deletes revisions older than seven days |
| **Writing Submissions** | Submitted essay text, word counts, timestamps | Teacher/AI correction and evaluation | MinIO (`writing/{id}.txt`) & PostgreSQL (`writing_submissions`) | Account lifecycle + 1 year | Student, assigned Teacher, Evaluator | **Hard Delete** from MinIO; DB row metadata retained anonymized |
| **Speaking Audio Recordings** | WebM/WAV student audio files | AI scoring and human teacher evaluation | MinIO (`audio/speaking/{id}.webm`) | **30 days** maximum post-session | Student, correcting Teacher | Target deletion after 30 days, automation requires verification |
| **Audio Transcripts** | STT transcription of speaking responses | Pedagogical feedback and error highlights | PostgreSQL (`speaking_evaluations`) | Account lifecycle + 90 days | Student, correcting Teacher | Anonymized on account deletion |
| **AI Evaluations** | LLM feedback tokens, subskill scores, recommendations | Formative feedback and learning roadmap | PostgreSQL (`writing_corrections`, `ai_usage_records`) | Account lifecycle + 180 days | Student, Admin | Disassociated from user UUID |
| **Teacher Bookings** | Slot start/end, timezone, meeting URL | Scheduling 1-on-1 speaking coaching | PostgreSQL (`teacher_bookings`) | 1 year (for dispute resolution) | Booking Student, Teacher, Admin | Student reference anonymized |
| **Billing & Financial Ledger**| Cents amounts, ledger type, provider transaction ID, order number | Double-entry accounting & tax compliance | PostgreSQL (`orders`, `billing_ledger_entries`, `teacher_earnings`) | Policy target of 7 years, confirm applicable obligations | Financial Admin, Auditor | Preserve immutable ledger rows under the approved retention policy and anonymize user references |
| **Security Audit Logs** | IP address, user agent, actor ID, action type | Tamper detection, forensic security audits | PostgreSQL (`audit_events`) | **1 year** | Security Admin | IP addresses truncated/anonymized after 90 days |

---

## 2. Audio Minimization & Strict Retention

1. **Audio retention target.** The target recorded here is 30 days for private
   speaking recordings. The inspected `cleanup_retention_artifacts_core` worker
   removes writing draft revisions older than seven days and redacts audit IPs
   older than 90 days. Verify a separate object lifecycle or cleanup mechanism for
   audio and confirm deletion of database references and private objects together.
2. **Audio-Only Principle**: Video tracks are rejected at the WebRTC signaling negotiation layer; zero video files or camera data are ever ingested or stored.

---

## 3. Account Deletion Workflow (GDPR "Right to be Forgotten")

When a student executes an account deletion request via `DELETE /api/v1/students/me`:

1. **Authentication Re-Verification**: Student must provide their current password to confirm authorization.
2. **PII Scrubbing**:
   - `users.email` is scrambled to `deleted_<uuid>@anonymized.local`.
   - `users.password_hash` is cleared.
   - `users.is_active` is set to `False`.
   - Refresh tokens and active session JWTs are immediately revoked.
3. **Data Deletion**:
   - `student_profiles` row is hard-deleted.
   - Stored audio files and writing text in MinIO are deleted.
   - Open bookings in the future are cancelled.
4. **Financial and audit retention**
   - Preserve `orders` and `billing_ledger_entries` with anonymized user references according to the approved retention policy.
   - Security `audit_events` rows are preserved without personal identifying text.

## 4. Additional data categories and provider review

Include beta invitation digests and identification prefixes, teacher verification
materials, analytics events, user feedback, and support messages in the data
inventory. Record their actual tables/object keys, access roles, retention owner,
and deletion mechanism when enabling the feature. Invitation cleartext should be
shown only at creation and excluded from logs. Anonymous practice payloads must
exclude participant identities and contact details.

For every active payment, identity, AI/STT, hosting, and storage provider, record
the data transmitted, processing location, retention/training terms, and applicable
agreement. Verify configured providers and contracts before claiming zero retention,
regional residency, encryption at rest, or sandbox isolation. Send only the data
required for the selected operation. Scrub credentials, cookies, tokens, submission
content, and contact information from logs and telemetry.

Guest-session retention and preservation of claimed attempts are documented in
[the diagnostic contract](DIAGNOSTIC_READING_FLOW.md#ownership-concurrency-and-retention).

## 5. Access requests and incidents

For a verified data-access request, inventory account/profile records, assessment
history, writing submissions and feedback, speaking evaluations, and their private
assets. Confirm requester ownership and provide an authorized export through the
available support or account workflow. Verify any promised export endpoint and
response time against the implementation and current operating process.

For deletion, verify session revocation, profile removal, object deletion, future
booking handling, and anonymized retention of required financial/audit records.
Track failed asynchronous deletions until they complete.

For a suspected privacy incident, contain access, rotate affected credentials,
preserve restricted audit evidence, determine affected users and providers, and
escalate to the privacy/security owner. Record applicable notification obligations
and deadlines with that owner and track required notifications to completion.
Use the [incident response guide](OPERATIONS.md) for operational handling.
