# 11 — Gamification System

**Status:** MVP design  
**Principle:** Reward meaningful learning behaviors; never use gamification as a proficiency score.

## 1. Components

- XP ledger.
- Meaningful learning streaks.
- Weekly goals.
- Skill milestones.
- Badges/achievements.
- Dynamic learning missions.

## 2. XP defaults

| Verified event | XP |
|---|---:|
| Complete focused drill | 5 |
| Complete variable test | 15 |
| Complete partial simulation | 30 |
| Complete full simulation | 60 |
| Complete EE practice | 15 |
| Complete EO practice | 15 |
| First-time skill-level milestone | 25 bonus |
| Weekly mission completion | 20 bonus |

These are configurable pilot values. Award completion XP only after a valid completion event; do not award XP merely for opening an activity.

## 3. XP controls

- XP transaction is append-only with source event, reward code, points, policy version and idempotency key.
- Unique key: source event + reward code + learner.
- Repeated identical item attempts receive diminishing or zero completion XP after configured limits.
- Do not award duplicate milestone XP for the same skill-level achievement.
- Corrections use auditable adjustment transactions; do not delete ledger entries.
- XP never enters mastery, readiness or score calculations.

## 4. Streaks and weekly goals

A meaningful learning day requires a qualifying completed activity (drill, test, practice or simulation). Login-only activity does not count. Use learner timezone for day boundaries. Provide weekly goals and optional grace/rest days; never erase mastery or lifetime XP because a learner misses a day.

## 5. Missions

Missions are generated from recommendation priorities and have explicit steps/success conditions.

| Mission | Example sequence | Completion |
|---|---|---|
| Skill improvement | 2 drills → 1 mixed test | Checkpoint validates target skill and minimum coverage |
| Section preparation | Focused practice → partial simulation | Section readiness or completion target reached |
| Productive profile | EE sample + EO sample + follow-up practice | Both have provisional usable evidence |
| Consistency | 3 meaningful sessions in a week | Three distinct qualifying attempts |

Mission state is updated from verified server events. Client cannot mark a mission step complete by itself.

## 6. Achievements

Rule-driven/versioned examples:

- First CE/CO diagnostic.
- First EE evaluated submission.
- First EO evaluated session.
- First skill validated by mixed test.
- First partial simulation.
- First full simulation.
- Weekly consistency milestone.
- Skill mastered at a specific CEFR target (only after mastery gates).
- Improvement relative to the learner's own baseline.

Avoid leaderboards based only on XP if they encourage high-volume low-value activity. Prefer personal improvement and consistency.

## 7. Events and UI

Consume `AttemptFinalized`, `EvaluationFinalized`, `SkillProgressUpdated`, `MissionStepCompleted` and `AchievementAwarded`. Display XP source and achievement reason in history. Gamification events are separate from evidence events.

## 8. Feedback and improvement milestones

The writing mission on briefing p. 12 uses distinct Task A and Task B completions followed by review of feedback. Require server records for all steps. Reviewing feedback can complete a mission but adds no proficiency evidence. Personal improvement milestones compare compatible observations against the learner’s own history under 06 §12. With no comparable baseline, offer a first-sample goal. Never award a mastery badge from participation alone.
