"""Offline tests for the Mac release job. No VPS, keys or Docker required."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import release
import watch

SHA = "a" * 40
CONFIG = {"project": "tef", "server": "host", "workflow": "watch", "runner": "runner"}


class MigrationNoticeTests(unittest.TestCase):
    def test_matching_tree_has_no_notice(self):
        config = {**CONFIG, "approvedAlembicTree": "same"}
        with (
            patch.object(release, "output", return_value="same"),
            patch("builtins.print") as printed,
        ):
            notice = release.check_migrations(config, Path("checkout"), SHA)
        self.assertIsNone(notice)
        printed.assert_not_called()

    def test_mismatch_is_auto_approved_by_default(self):
        config = {**CONFIG, "approvedAlembicTree": "approved"}
        with (
            patch.object(release, "output", return_value="actual"),
            patch("builtins.print") as printed,
        ):
            notice = release.check_migrations(config, Path("checkout"), SHA)
        self.assertIsNotNone(notice)
        self.assertEqual(notice["tag"], "migration-review:" + SHA[:12])
        self.assertEqual(notice["sha"], SHA)
        self.assertEqual(notice["tree"], "actual")
        self.assertEqual(notice["approvedTree"], "approved")
        self.assertEqual(notice["status"], "pending")
        self.assertTrue(notice["autoApproved"])
        self.assertIn("[MIGRATION NOTICE]", printed.call_args.args[0])

    def test_missing_approved_tree_is_auto_approved(self):
        with (
            patch.object(release, "output", return_value="actual"),
            patch("builtins.print"),
        ):
            notice = release.check_migrations(CONFIG, Path("checkout"), SHA)
        self.assertIsNone(notice["approvedTree"])
        self.assertTrue(notice["autoApproved"])

    def test_strict_mode_blocks_mismatch(self):
        config = {
            **CONFIG,
            "approvedAlembicTree": "approved",
            "autoApproveMigrations": False,
        }
        with (
            patch.object(release, "output", return_value="actual"),
            self.assertRaisesRegex(RuntimeError, "Unverified Alembic migration set"),
        ):
            release.check_migrations(config, Path("checkout"), SHA)


class TriggerTests(unittest.TestCase):
    def setUp(self):
        self.job = {"id": "job", "status": "success", "runnerId": "runner"}
        self.run = {
            "workflowId": "watch",
            "status": "success",
            "eventName": "schedule",
            "number": 12,
            "jobs": [self.job],
        }
        self.result = {"complete": True, "events": [{"message": f"TEF_MAIN={SHA}\n"}]}
        self.client = Mock()
        self.client.call.side_effect = lambda tool, **kw: (
            [self.run] if tool == "get_actions_runs" else self.result
        )

    def test_only_successful_trusted_schedule(self):
        self.assertEqual(watch.candidate(self.client, CONFIG), (SHA, 12))
        for key, value in [
            ("eventName", "pull_request"),
            ("eventName", "workflow_dispatch"),
            ("status", "failure"),
            ("untrusted", True),
            ("workflowId", "another"),
        ]:
            with patch.dict(self.run, {key: value}):
                self.assertIsNone(watch.candidate(self.client, CONFIG))
        self.job["runnerId"] = "unknown"
        self.assertIsNone(watch.candidate(self.client, CONFIG))

    def test_ambiguous_or_invalid_revision(self):
        self.result["events"] *= 2
        self.assertIsNone(watch.candidate(self.client, CONFIG))
        self.result["events"] = [{"message": "TEF_MAIN=main"}]
        self.assertIsNone(watch.candidate(self.client, CONFIG))

    def test_stale_then_duplicate(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(watch, "ROOT", Path(folder)),
            patch.object(watch, "Desktop", return_value=self.client),
            patch.object(watch, "head", side_effect=["b" * 40, SHA]),
            patch.object(watch, "release", return_value=None) as promote,
        ):
            config = {**CONFIG, "organization": "workspace"}
            watch.check(config)
            promote.assert_not_called()
            watch.check(config)
            watch.check(config)
            promote.assert_called_once()

    def test_migration_notice_is_recorded_and_cleared(self):
        notice = {"tag": "migration-review:" + SHA[:12], "sha": SHA}
        next_sha = "b" * 40
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(watch, "ROOT", Path(folder)),
            patch.object(watch, "candidate", side_effect=[(SHA, 12), (next_sha, 13)]),
            patch.object(watch, "Desktop", return_value=self.client),
            patch.object(watch, "head", side_effect=[SHA, next_sha]),
            patch.object(watch, "release", side_effect=[notice, None]) as promote,
        ):
            config = {**CONFIG, "organization": "workspace"}
            watch.check(config)
            state_path = Path(folder) / "state.json"
            state = json.loads(state_path.read_text())
            self.assertEqual(state["pendingMigrationReview"], notice)
            self.assertEqual(state["deployed"], SHA)
            watch.check(config)
            state = json.loads(state_path.read_text())
            self.assertNotIn("pendingMigrationReview", state)
            self.assertEqual(state["deployed"], next_sha)
        self.assertEqual(promote.call_count, 2)


class RolloutTests(unittest.TestCase):
    def test_failure_restores_the_previous_digests_only_for_application_services(self):
        images = {s: "old" for s in release.SERVICES}
        outcomes = iter(["failed", "ready"])

        def call(tool, **args):
            if tool == "get_projects_by_id_services":
                return {
                    "services": [
                        {"name": s, "id": s, "image": image}
                        for s, image in images.items()
                    ]
                }
            if tool.startswith("patch_projects"):
                self.assertIn(args["serviceId"], release.SERVICES)
                images[args["serviceId"]] = args["body"]["image"]
                return {}
            if tool == "post_deployments_build_access":
                self.assertCountEqual(args["body"]["serviceIds"], release.SERVICES)
                return {"deployment_id": "test"}
            if tool == "get_deployments_by_id":
                return {"status": next(outcomes)}
            self.assertEqual(tool, "get_projects_by_id_services_containers")
            return {
                "containers": [
                    {
                        "serviceName": s,
                        "imageRef": image,
                        "health": "healthy",
                        "duplicates": [],
                    }
                    for s, image in images.items()
                ]
            }

        client = Mock()
        client.call.side_effect = call
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(release, "ROOT", Path(folder)),
            patch.object(release, "head", return_value=SHA),
            patch("release.time.sleep"),
            patch("release.subprocess.run", return_value=Mock(returncode=0)),
            self.assertRaisesRegex(RuntimeError, "Restored previous"),
        ):
            release.deploy(client, CONFIG, SHA, dict.fromkeys(images, "new"))
        self.assertEqual(set(images.values()), {"old"})
