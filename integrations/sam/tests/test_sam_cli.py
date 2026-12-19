"""SAM CLI and container checks. These never run implicitly.

They need the SAM CLI, a running container runtime with an already cached
public.ecr.aws/lambda/python:3.12-x86_64 image, and VIRASAT_SAM_CONTAINER=1.
They use --skip-pull-image to skip image refreshes.
"""
import json
import os
import shutil
import subprocess
import unittest

from _support import SAM, REPO

import prepare

OPT_IN = os.environ.get("VIRASAT_SAM_CONTAINER") == "1"
SAM_CLI = shutil.which("sam")
REASON = ("SAM CLI not found on PATH" if not SAM_CLI else
          "set VIRASAT_SAM_CONTAINER=1 to run container checks (needs a cached Python 3.12 image)")


@unittest.skipUnless(SAM_CLI and OPT_IN, REASON)
class SamLocalInvoke(unittest.TestCase):
    def test_health_and_validation_in_container(self):
        prepare.stage()
        clean = {k: v for k, v in os.environ.items() if not k.upper().startswith("AWS_")}
        env = dict(clean, SAM_CLI_TELEMETRY="0", AWS_EC2_METADATA_DISABLED="true",
                   AWS_CONFIG_FILE=os.devnull, AWS_SHARED_CREDENTIALS_FILE=os.devnull,
                   AWS_DEFAULT_REGION="us-east-1", AWS_REGION="us-east-1")
        build = SAM / ".aws-sam" / "build"
        common = ["--template", str(SAM / "template.yaml")]
        subprocess.run([SAM_CLI, "build", *common, "--build-dir", str(build)],
                       cwd=REPO, env=env, check=True, timeout=600)
        for name, status in (("health", 200), ("validate-consistent", 200),
                             ("validate-inconsistent", 422), ("check-photo", 503)):
            with self.subTest(name):
                proc = subprocess.run([SAM_CLI, "local", "invoke", "VirasatLocalFunction",
                                       "--template", str(build / "template.yaml"),
                                       "--event", str(SAM / "events" / f"{name}.json"),
                                       "--skip-pull-image"],
                                      cwd=REPO, env=env, capture_output=True, text=True, timeout=300)
                self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
                last = [line for line in proc.stdout.splitlines() if line.strip().startswith("{")][-1]
                self.assertEqual(json.loads(last)["statusCode"], status)
        # Sprint 12 planner: the event must be fresh because plans expire.
        import tempfile
        import time
        now = int(time.time())
        req = {"version": 1, "jobId": "L" * 22, "operation": "check", "mode": None, "language": None,
               "size": 512, "seconds": None, "nonce": "m" * 43, "issuedAt": now, "expiresAt": now + 300}
        event = {"version": "2.0", "rawPath": "/api/local-jobs/plan", "rawQueryString": "",
                 "requestContext": {"http": {"method": "POST"}},
                 "headers": {"content-type": "application/json", "x-virasat": "1"},
                 "body": json.dumps(req), "isBase64Encoded": False}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "plan.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(event, f)
            proc = subprocess.run([SAM_CLI, "local", "invoke", "VirasatLocalFunction",
                                   "--template", str(build / "template.yaml"), "--event", path,
                                   "--skip-pull-image"],
                                  cwd=REPO, env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        last = json.loads([line for line in proc.stdout.splitlines() if line.strip().startswith("{")][-1])
        self.assertEqual(last["statusCode"], 200)
        self.assertEqual(json.loads(last["body"])["issuer"]["function"], "VirasatLocalFunction")


if __name__ == "__main__":
    unittest.main()
