"""Exercise release ordering without touching Docker or production services."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class DeploymentScriptTests(unittest.TestCase):
    def run_release(self, fail_on=""):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            docker = root / "docker"
            docker.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$*" >> "$DEPLOY_TEST_LOG"\n'
                'if [ -n "$DEPLOY_TEST_FAIL" ]; then\n'
                '  case "$*" in *"$DEPLOY_TEST_FAIL"*) exit 1;; esac\n'
                'fi\n'
            )
            docker.chmod(0o755)
            log = root / "commands"
            result = subprocess.run(
                ["sh", str(Path(__file__).with_name("deploy.sh"))],
                env={
                    **os.environ,
                    "PATH": f"{root}:{os.environ['PATH']}",
                    "ENV_FILE": "release.env",
                    "DEPLOY_TEST_LOG": str(log),
                    "DEPLOY_TEST_FAIL": fail_on,
                },
                capture_output=True,
                text=True,
            )
            return result, log.read_text().splitlines()

    def test_release_order_and_persistent_services(self):
        result, commands = self.run_release()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(all("--env-file release.env -f prod.yml" in c for c in commands))
        joined = "\n".join(commands)
        self.assertNotIn(" down", joined)
        self.assertIn("stop nginx celery_beat celery_worker web", joined)
        self.assertLess(joined.index("check --deploy"), joined.index(" stop "))
        self.assertLess(joined.index("check_brevo_delivery"), joined.index(" stop "))
        self.assertLess(joined.index("--wait-timeout 300"), joined.index("--force-recreate nginx"))
        self.assertIn("migrate --check", commands[-1])

    def test_preflight_failure_does_not_stop_services(self):
        for failure in ("config -q", " build", "check --deploy", "check_brevo_delivery"):
            with self.subTest(failure=failure):
                result, commands = self.run_release(failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any(" stop " in command for command in commands))
                self.assertIn("Deployment failed", result.stderr)

    def test_startup_failure_is_not_reported_as_success(self):
        result, _ = self.run_release("--wait-timeout")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("completed successfully", result.stdout)


if __name__ == "__main__":
    unittest.main()
