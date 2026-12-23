import unittest
from unittest.mock import patch, call, ANY

from scripts import pilot_release as pilot


class PilotTests(unittest.TestCase):
    def test_capacity(self):
        checks = ["authenticated expected model release", "installed dependency consistency",
                  "anonymous rejected and private metrics hidden", "queue drains within bounds",
                  "expected bounded queue policy", "restart and exact model release recovery",
                  "Python advisory audit"]
        report = dict(status="LOCAL_CHECKS_PASSED_WITH_OPEN_GATES", image_scale=1,
                      release_manifest_sha256="hash", revision="rev", reference_sha256="ref",
                      containers={"soil-colour": {"image_id": "id"}}, carbon_release_id="soc",
                      checks=[dict(check=k, status="PASS") for k in checks],
                      rounds=[dict(concurrency=c, offered=max(20, c*2),
                                   status_counts={"200": 20, "503": max(0, c*2-20)})
                              for c in [1, 2, 4, 8, 16]])
        args = (dict(source_revision="rev", image_id="id"), "hash", "ref", "soc")
        pilot.validate(report, 1, *args)
        with self.assertRaises(ValueError):
            pilot.validate(report, 4, *args)
        report["rounds"][3]["status_counts"] = {"200": 19, "503": 1}
        with self.assertRaises(ValueError):
            pilot.validate(report, 1, *args)
        report.update(image_scale=4, rounds=report["rounds"][:-1])
        pilot.validate(report, 4, *args)
        report["revision"] = "stale"
        with self.assertRaises(ValueError):
            pilot.validate(report, 4, *args)

    @patch.object(pilot, "run")
    @patch.object(pilot, "switch", side_effect=[ValueError(), None])
    def test_rollback(self, switch, run):
        with self.assertRaises(ValueError):
            pilot.promote("tag", "candidate", "old")
        run.assert_called_once_with("docker", "tag", "old", ANY)
        self.assertEqual(switch.call_args_list,
                         [call("tag", "candidate"), call(run.call_args.args[-1], "old")])

    @patch.object(pilot, "run", return_value="other")
    def test_tag_drift(self, run):
        with self.assertRaises(ValueError):
            pilot.switch("tag", "candidate")
        self.assertEqual(run.call_count, 1)
