# Privacy Architecture & Data Classification Map

This document records data categories, access boundaries, and target retention and
deletion policies. Review date is 15 December 2026. Verify deployment settings,
provider terms, and scheduled cleanup before treating a policy target as enforced
behavior. Outstanding verification is tracked in the
[technical debt register](TECHNICAL_DEBT.md).

---

## 1. Data Classification Inventory

| Data Category | Specific Elements | Purpose | Storage Location | Retention Horizon | Access Restriction | Deletion / Anonymization Policy |
|:---|:---|:---|:---|:---|:---|:---|
| **Account Credentials** | Email, Argon2id password hash, role, active status | Identity, authentication, and RBAC | PostgreSQL (`users`) | Duration of account lifecycle | Account owner, Admin | **Anonymized**: Email replaced with `deleted_{uuid}@anonymized.local`, hash cleared |
| **Student Profile** | Target CEFR/NCLC level, exam target date | Study planning and personalization | PostgreSQL (`student_profiles`) | Duration of account lifecycle | Account owner, assigned teachers | **Hard Delete** upon account deletion |
| **Assessment Attempts** | Selected answers, section timestamps, calculated scores | Skill assessment & diagnostic testing | PostgreSQL (`attempts`, `attempt_answers`, `attempt_scores`) | Account lifecycle | Student, Admin | Delete owned attempts and dependent answers and scores on erasure |
| **Writing Drafts & Revisions** | In-progress draft revisions, autosave timestamps | Exam resilience and stale-write defense | PostgreSQL (`writing_draft_revisions`) | 7 days from revision creation | Student | General retention worker deletes revisions older than seven days |
| **Writing Submissions** | Submitted essay text, word counts, timestamps | Teacher/AI correction and evaluation | MinIO (`writing/{id}.txt`) & PostgreSQL (`writing_submissions`) | Account lifecycle | Student, assigned Teacher, Evaluator | Delete submissions, draft text and corrections. Queue removal of private files |
| **AI speaking recordings** | Candidate audio clips | Verification, pronunciation and optional replay | Private object storage | Temporary processing or 30-day opt-in replay | Candidate and authorized processors | Delete after grading or consent expiry. Queue remaining keys on erasure |
| **Audio transcripts and evaluations** | Speaking turns, ratings, corrections and feedback | Reports and coaching | PostgreSQL | Account lifecycle | Owner and authorized processors | Delete on account erasure |
| **Learning profile** | Verified observations, declared levels, skills, corrections, state changes, priorities and outcomes | Learning and spaced retrieval | PostgreSQL | Account lifecycle | Student owner and authorized application services | Include in paged export and remove on erasure |
| **File erasures** | Private object key | Retry deletion after database commit | PostgreSQL | Until successful deletion | Worker | Delete queue entry after storage acknowledges removal |
| **Teacher Bookings** | Slot start/end, timezone, meeting URL | Scheduling 1-on-1 speaking coaching | PostgreSQL (`teacher_bookings`) | 1 year (for dispute resolution) | Booking Student, Teacher, Admin | Student reference anonymized |
| **Billing & Financial Ledger**| Cents amounts, ledger type, provider transaction ID, order number | Double-entry accounting & tax compliance | PostgreSQL (`orders`, `billing_ledger_entries`, `teacher_earnings`) | Policy target of 7 years, confirm applicable obligations | Financial Admin, Auditor | Preserve immutable ledger rows under the approved retention policy and anonymize user references |
| **Security Audit Logs** | IP address, user agent, actor ID, action type | Tamper detection, forensic security audits | PostgreSQL (`audit_events`) | **1 year** | Security Admin | IP addresses truncated/anonymized after 90 days |

---

## 2. Audio Minimization & Strict Retention

1. **AI speaking audio** follows recording consent. Grading purges temporary files. Celery schedules expiry and queued private-file removal every five minutes. Check worker availability, provider deletion behavior and backlog in each deployed environment. Replay is separately authorized at request time.
2. **Audio-Only Principle**: Video tracks are rejected at the WebRTC signaling negotiation layer; zero video files or camera data are ever ingested or stored.

---

## 3. Account Deletion Workflow (GDPR "Right to be Forgotten")

When a student executes an account deletion request via `DELETE /api/v1/students/me`:

1. **Authentication Re-Verification**: Student must provide their current password to confirm authorization.
2. **PII Scrubbing**:
   - `users.email` is scrambled to `deleted_<uuid>@anonymized.local`.
   - Password verification uses the identity provider. Check the provider’s separate account lifecycle and erasure process.
   - `users.is_active` is set to `False`.
   - Application refresh sessions are revoked and inactive accounts are denied API access.
3. **Data Deletion**:
   - `student_profiles` row is hard-deleted.
   - Learning records and personal corrections are deleted transactionally. A durable queue retries private audio and writing file removal after commit.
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
