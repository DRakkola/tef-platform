# Prep Your TEF · Product vision

**A learner should leave each session knowing what improved, what remains uncertain and what to practise next.**

The goal is to help people preparing for TEF Canada develop specific French skills and use them under increasingly realistic conditions. Every activity should help someone practise a skill, demonstrate it in a new setting, or both. The platform connects those experiences through one learner profile.

This is a reading of the *TEF Platform Partner Briefing* for product, content and engineering teams. It describes the intended experience. The [domain specifications](README.md) define implementation details, and the [decision register](15_OPEN_DECISIONS_AND_CONFIG.md) records what still needs approval.

## One learner’s journey

Imagine a learner aiming for B2. The starting diagnostic suggests they can follow the main idea of a recording but sometimes miss why the speaker is making a request. The learner can see exactly what to work on.

1. **Establish a starting point.** The diagnostic gives provisional estimates for reading (CE) and listening (CO). Writing (EE) and speaking (EO) show **Not assessed** until the learner completes evaluated practice in each.
2. **Practise a specific skill.** The learner works on identifying speaker intent. Replaying a difficult recording can help them learn. Success on a familiar item tells us less about how they will handle a new one.
3. **Check transfer.** A flexible test mixes new recordings and several skills. Can the learner still recognise intent when the question gives no hint about what to listen for?
4. **Try exam conditions.** A complete timed listening section tests whether the learner can sustain that performance at exam pace. An early attempt can serve as a useful checkpoint whenever access allows.
5. **Choose the next activity.** The result changes the recommendation. If the learner understands new speakers but loses accuracy late in the section, the next session might focus on sustained listening. The platform should explain the observation behind that suggestion.

Writing and speaking are available throughout this journey. A first evaluated task gives a provisional estimate. Different prompts and feedback against a consistent rubric help the learner see whether progress holds across both task types. When there is enough evidence across all four sections, the platform can recommend a full simulation. Its results guide the next round of practice.

## What the learner should be able to trust

| Learner question | What the platform should communicate |
|---|---|
| What did I score? | Show the result for this attempt. Skill weights and target levels do not change the raw points for an objective answer. Flexible tests can differ in difficulty and coverage, so percentages alone can mislead. |
| What can I do consistently? | Show each skill at each CEFR target level, with the strength and variety of supporting evidence. Success at B1 leaves B2 open. Missing evidence carries no penalty. |
| Am I ready for a simulation? | Explain which complete tasks, timing conditions and sections the learner has demonstrated. A readiness recommendation guides the learner. Access depends on their plan. |
| What am I starting? | Show the activity type, sections, duration and credit use before the learner starts. A partial simulation contains complete sections. EE and EO each require tasks A and B. A full simulation covers all four sections. |
| Why did I earn XP? | Reward effort, consistency and improvement. Keep rewards independent of proficiency estimates. |
| Who can see my work? | Protect submissions, recordings and progress history. Explain who has access and how long recordings are retained. |

For educators, the same profile should make gaps in content coverage visible. Reviewed material, traceable revisions and intact groups of related questions, passages and audio help explain what a learner actually encountered. When the bank cannot support a complete simulation, the learner should see that limitation clearly.

## How the implementation steps serve the vision

The numbers below refer to the [implementation prompts](../tef_agent_implementation_prompts/README.md).

| Steps | Learner outcome |
|---|---|
| 01–04 · Foundations | A result can be traced to the content, task and skills the learner encountered. |
| 05–08 · Assessment and scoring | Learners can choose varied practice or realistic simulations, understand credit use, and trust timing and scoring. |
| 09–10 · Progress and productive skills | The profile shows how specific skills develop over time, including evaluated writing and speaking. |
| 11–12 · Readiness and recommendations | Learners can see why a drill, mixed test, section or full simulation would help now. |
| 13 · Engagement | Learners have reasons to return and practise consistently. |
| 14–16 · Student experience and operations | Learners can understand their progress, and staff can investigate and correct discrepancies. |

## How to judge a product change

Ask which learner decision the change improves, what evidence supports it and what happens when that evidence is missing. A learner who has only completed writing task A should be able to see what went well on A, understand why task B is still unknown and find a useful B prompt.

The platform provides preparation estimates and AI-assisted practice feedback. Only official assessment can certify a TEF result. A shared blueprint alone cannot establish equal difficulty across forms. The briefing’s proposed allowances, thresholds and recommendation policies remain subject to the decision register. This companion authorises no roadmap step or policy change.

## Briefing alignment

The references below connect each page of the 25 December 2026 briefing to the numbered specifications and selected [audit rows](audit/SPEC_COMPLIANCE_MATRIX.md). They identify where to check a requirement. The audit records a historical baseline.

| Page | Product intent | Specifications | Audit references |
|---|---|---|---|
| 1 | Connect practice, assessment and progress | [Overview](00_PLATFORM_OVERVIEW.md) | A01 |
| 2 | Give every activity a purpose in one learner profile | [Mastery](06_GLOBAL_PROGRESS_AND_MASTERY.md) | A01, I02 |
| 3 | Distinguish the learning experiences | [Assessments](01_ASSESSMENT_SYSTEM.md) | A07, D04 |
| 4 | Start with CE and CO, then adapt to the learner | [Guidance](09_RECOMMENDATION_ENGINE.md) | D01–D04, N01 |
| 5 | Separate flexible tests from complete simulations | [Assembly](04_LOFT_FORM_ASSEMBLY.md) | A07–A08, L05 |
| 6 | Reproduce section structure, pacing and navigation | [Timing](03_TIMING_AND_EXAM_SESSION_ENGINE.md) | T01, T04–T10 |
| 7 | Explain objective scores and evaluated feedback | [Scoring](05_SCORING_AND_FORMULAS.md) | E01–E03, P07 |
| 8 | Show skill, target level and strength of evidence | [Mastery](06_GLOBAL_PROGRESS_AND_MASTERY.md) | D03, I02 |
| 9 | Develop writing and speaking estimates across prompts | [Evaluation](07_EE_EO_EVALUATION.md) | P04–P08 |
| 10 | Assess readiness under realistic conditions | [Readiness](08_SECTION_READINESS.md) | R01–R06 |
| 11 | Explain the next activity and preserve learner choice | [Guidance](09_RECOMMENDATION_ENGINE.md) | N01–N05 |
| 12 | Reward meaningful participation independently of proficiency | [Engagement](11_GAMIFICATION.md) | X01–X05 |
| 13 | Explain allowances and the proposed free starting diagnostic | [Access](10_BILLING_AND_ENTITLEMENTS.md) | B01, B04–B05, B11 |
| 14 | Protect learner data and preserve reviewed content | [Data and events](12_DATA_MODEL_AND_EVENTS.md), [Assembly](04_LOFT_FORM_ASSEMBLY.md) | A04–A06, L01, P09 |
| 15 | Help educators review content and partners validate outcomes | [Roadmap and QA](14_IMPLEMENTATION_ROADMAP_AND_QA.md) | L07, Q04 |
| 16 | Turn results into the next useful action | [Learner interface](13_API_AND_FRONTEND_CONTRACTS.md) | I02, N04 |
