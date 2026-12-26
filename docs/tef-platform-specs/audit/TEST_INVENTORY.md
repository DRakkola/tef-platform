# Backend regression inventory

Observed results of the 1,231-case supplementary Windows run in [the verification log](VERIFICATION_LOG.md). Test fixtures include emulated Redis and SQLite. Each name maps to `apps/api/tests/<name>.py`. The mandatory full gate stopped at collection. This inventory excludes that one non-portable module. The separate PostgreSQL run and retests are reported independently.

| Module | Passed | Failed | Skipped |
|---|---:|---:|---:|
| test_admin_diagnostic_setup | 8 | 0 | 0 |
| test_ai_duplicate_detection | 15 | 0 | 0 |
| test_ai_exercise_generation | 13 | 0 | 0 |
| test_ai_generation_jobs | 18 | 0 | 0 |
| test_ai_jobs_console | 3 | 0 | 0 |
| test_ai_question_batch_generation | 16 | 0 | 0 |
| test_ai_question_generation | 23 | 0 | 0 |
| test_ai_sandbox | 8 | 0 | 0 |
| test_analytics_engine | 5 | 0 | 0 |
| test_api_database_boundary_postgres | 0 | 0 | 2 |
| test_assessment_management | 8 | 0 | 0 |
| test_assessment_management_migrations | 3 | 0 | 0 |
| test_assessment_management_security | 4 | 0 | 0 |
| test_assessment_targeted_drills | 0 | 3 | 0 |
| test_assessments | 9 | 4 | 0 |
| test_audio_runtime | 6 | 0 | 0 |
| test_audit_safety_remediations | 5 | 0 | 0 |
| test_auth | 14 | 0 | 0 |
| test_bank_import_scoring | 21 | 0 | 0 |
| test_bank_importer | 24 | 0 | 0 |
| test_beta_operations | 10 | 0 | 0 |
| test_billing | 19 | 0 | 0 |
| test_bookings | 11 | 0 | 0 |
| test_bulk_question_operations | 17 | 0 | 0 |
| test_canonical_tagging | 20 | 2 | 0 |
| test_celery | 3 | 1 | 0 |
| test_celery_tls | 4 | 0 | 0 |
| test_content_studio | 9 | 2 | 0 |
| test_dashboard | 5 | 0 | 0 |
| test_db | 1 | 0 | 0 |
| test_diagnostic_exercise_rollout | 4 | 0 | 0 |
| test_diagnostic_reading | 13 | 1 | 0 |
| test_diagnostic_report | 6 | 0 | 0 |
| test_diagnostic_rollout | 10 | 0 | 0 |
| test_diagnostic_taxonomy | 20 | 1 | 0 |
| test_enum_native_schema | 2 | 0 | 0 |
| test_evaluation_skill_mapping | 4 | 0 | 0 |
| test_evidence_persistence_integration | 1 | 6 | 0 |
| test_exercise_drills_phase1 | 11 | 0 | 0 |
| test_exercise_evaluator | 19 | 0 | 0 |
| test_exercise_import_deletion | 7 | 0 | 0 |
| test_exercise_import_phase1 | 21 | 0 | 0 |
| test_exercise_import_phase2 | 15 | 0 | 0 |
| test_exercise_import_phase3 | 19 | 0 | 0 |
| test_experiments_engine | 3 | 0 | 0 |
| test_f03_taxonomy_unification | 6 | 0 | 0 |
| test_feature_flags | 3 | 2 | 0 |
| test_generation_format_catalog | 7 | 0 | 0 |
| test_glps_evidence_contracts | 30 | 0 | 0 |
| test_group_candidate_compatibility | 1 | 0 | 0 |
| test_guest_claim | 11 | 11 | 0 |
| test_guest_concurrency_postgres | 0 | 0 | 7 |
| test_guest_diagnostic | 36 | 4 | 0 |
| test_guest_session_cleanup | 3 | 0 | 0 |
| test_guest_sessions_schema | 19 | 0 | 1 |
| test_health | 4 | 0 | 0 |
| test_learning | 4 | 5 | 0 |
| test_learning_access | 12 | 0 | 0 |
| test_learning_journey | 4 | 0 | 0 |
| test_learning_journey_migration | 1 | 0 | 0 |
| test_learning_pipeline_v2 | 14 | 0 | 0 |
| test_learning_production | 5 | 0 | 0 |
| test_learning_projections_and_retention | 6 | 0 | 0 |
| test_listening_authoring | 17 | 0 | 0 |
| test_listening_bank_contract | 8 | 0 | 0 |
| test_listening_provider | 15 | 0 | 0 |
| test_live_signup_policy | 3 | 0 | 0 |
| test_modules_smoke | 4 | 0 | 0 |
| test_operations | 9 | 0 | 0 |
| test_operations_and_onboarding | 4 | 0 | 0 |
| test_pending_listening_import | 4 | 0 | 0 |
| test_practice_pool | 23 | 0 | 0 |
| test_pricing_v2 | 9 | 0 | 0 |
| test_privacy | 5 | 0 | 0 |
| test_production_readiness | 7 | 5 | 0 |
| test_profile_reconciliation | 3 | 0 | 0 |
| test_question_bank_foundation | 29 | 0 | 0 |
| test_question_bank_migration | 6 | 0 | 0 |
| test_question_formats_registry | 37 | 0 | 0 |
| test_question_lifecycle | 18 | 1 | 0 |
| test_question_tef_sections | 2 | 0 | 0 |
| test_question_v2_contract | 7 | 0 | 0 |
| test_question_v2_db_migration | 4 | 0 | 0 |
| test_question_v2_scoring | 24 | 0 | 0 |
| test_question_validation_engine | 14 | 1 | 0 |
| test_rbac | 8 | 0 | 0 |
| test_readiness_api | 10 | 0 | 0 |
| test_readiness_engine | 8 | 0 | 0 |
| test_reading_question_bank_tagging | 3 | 1 | 0 |
| test_reading_taxonomy_integrity | 14 | 0 | 0 |
| test_reassessment_gate | 6 | 0 | 0 |
| test_recommendations_v2_canonical | 9 | 0 | 0 |
| test_redis | 2 | 0 | 0 |
| test_security_hardening | 20 | 0 | 0 |
| test_speaking | 16 | 0 | 0 |
| test_speaking_audio_regression | 2 | 0 | 0 |
| test_speaking_evidence | 5 | 0 | 0 |
| test_speaking_exam | 5 | 0 | 0 |
| test_speaking_library | 32 | 0 | 0 |
| test_speaking_scenarios | 4 | 0 | 0 |
| test_speaking_v2 | 19 | 0 | 0 |
| test_storage | 1 | 0 | 0 |
| test_student_assessment_flow | 7 | 3 | 0 |
| test_student_assessment_management_flow | 5 | 0 | 0 |
| test_student_practice_simulations | 4 | 0 | 0 |
| test_student_progress_intelligence | 8 | 0 | 0 |
| test_studio | 1 | 0 | 0 |
| test_studio_engine | 6 | 0 | 0 |
| test_studio_migration | 1 | 0 | 0 |
| test_taxonomy_unification | 14 | 0 | 0 |
| test_taxonomy_v1_seed | 16 | 0 | 0 |
| test_taxonomy_v2 | 10 | 0 | 0 |
| test_taxonomy_v2_metadata_relationships | 6 | 0 | 0 |
| test_taxonomy_v2_versioning_and_integrity | 8 | 0 | 0 |
| test_unified_profile | 11 | 0 | 0 |
| test_v2_optimizations | 23 | 0 | 0 |
| test_writing | 9 | 0 | 0 |
| Total | 1168 | 53 | 10 |

## Failed node IDs

```text
test_assessment_targeted_drills.py::test_attempt_results_filters_out_unsupported_or_unpublished_drills
test_assessment_targeted_drills.py::test_attempt_results_structured_weakness_honest_empty_state
test_assessment_targeted_drills.py::test_attempt_results_structured_weaknesses_links_published_drill
test_assessments.py::test_cannot_modify_submitted_attempt
test_assessments.py::test_concurrent_submissions
test_assessments.py::test_duplicate_submission_is_idempotent
test_assessments.py::test_successful_attempt_submission_and_scoring
test_canonical_tagging.py::test_create_question_with_canonical_skill_tags
test_canonical_tagging.py::test_create_question_with_task_type_id
test_celery.py::test_embedded_production_schedule
test_content_studio.py::test_assessment_fail_closed_validation
test_content_studio.py::test_assessment_publishing_and_snapshot_versioning
test_diagnostic_reading.py::test_diagnostic_attempt_flow
test_diagnostic_taxonomy.py::test_learning_ingests_frozen_weighted_items_once_without_blame_on_supporting_tags
test_evidence_persistence_integration.py::test_evidence_persistence_idempotent_on_retry
test_evidence_persistence_integration.py::test_incorrect_answer_persists_negative_evidence
test_evidence_persistence_integration.py::test_shadow_projection_rebuild_deterministic
test_evidence_persistence_integration.py::test_superseded_contribution_is_excluded
test_evidence_persistence_integration.py::test_unanswered_produces_no_contributions
test_evidence_persistence_integration.py::test_voided_contribution_yields_not_assessed
test_feature_flags.py::test_feature_flag_manager_defaults_and_toggle
test_feature_flags.py::test_public_system_flags_endpoint
test_guest_claim.py::test_account_completed_diagnostic_is_preserved
test_guest_claim.py::test_authenticated_submission_still_triggers_learning
test_guest_claim.py::test_claim_preserves_answers_and_delivered_items
test_guest_claim.py::test_claim_with_bearer_does_not_require_csrf
test_guest_claim.py::test_claimed_attempt_is_reachable_after_cookie_cleared
test_guest_claim.py::test_claimed_completed_diagnostic_creates_learning_records
test_guest_claim.py::test_completed_guest_attempt_score_is_preserved
test_guest_claim.py::test_guest_claims_its_completed_attempt
test_guest_claim.py::test_repeated_claim_does_not_duplicate_learning_records
test_guest_claim.py::test_repeated_claim_is_idempotent
test_guest_claim.py::test_repeated_claims_do_not_duplicate_processing
test_guest_diagnostic.py::test_authenticated_user_can_unlock_results_for_user_owned_attempt
test_guest_diagnostic.py::test_dashboard_uses_evidence_from_the_claimed_reading_report[False]
test_guest_diagnostic.py::test_dashboard_uses_evidence_from_the_claimed_reading_report[True]
test_guest_diagnostic.py::test_student_reselects_combined_format_after_reading_then_exhausts_retry
test_learning.py::test_assessment_submission_logs_mistakes_skills_and_recommendations
test_learning.py::test_recommendation_dismiss_and_complete
test_learning.py::test_repeated_mistakes_increment_error_count
test_learning.py::test_skill_assessment_snapshots_are_immutable
test_learning.py::test_student_data_isolation
test_production_readiness.py::test_alembic_metadata_contains_all_models
test_production_readiness.py::test_production_settings_rejects_default_minio_credentials
test_production_readiness.py::test_production_settings_rejects_default_redis_password
test_production_readiness.py::test_production_settings_rejects_localhost_cors
test_production_readiness.py::test_production_settings_succeeds_with_strong_credentials
test_question_lifecycle.py::test_attempt_pins_delivered_question_version
test_question_validation_engine.py::test_admin_validate_question_endpoint
test_reading_question_bank_tagging.py::test_reading_assessment_submission_generates_granular_evidence
test_student_assessment_flow.py::test_end_to_end_complete_student_lifecycle[active]
test_student_assessment_flow.py::test_end_to_end_complete_student_lifecycle[shadow]
test_student_assessment_flow.py::test_full_submission_mistakes_and_recommendations
```
