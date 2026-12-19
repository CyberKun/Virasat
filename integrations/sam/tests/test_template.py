"""Offline structural checks of template.yaml. This is not `sam validate`."""
import unittest

from _support import SAM

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


@unittest.skipIf(yaml is None, "PyYAML is not installed in this environment")
class Template(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (SAM / "template.yaml").read_text(encoding="utf-8")
        cls.doc = yaml.safe_load(cls.text)
        cls.fn = cls.doc["Resources"]["VirasatLocalFunction"]

    def test_runtime_and_handler(self):
        self.assertEqual(self.doc["Transform"], "AWS::Serverless-2016-10-31")
        glob = self.doc["Globals"]["Function"]
        self.assertEqual(glob["Runtime"], "python3.12")
        self.assertLessEqual(glob["Timeout"], 29)
        self.assertEqual(self.fn["Properties"]["Handler"], "app.handler")

    def test_code_uri_is_staged_package(self):
        uri = self.fn["Properties"]["CodeUri"].rstrip("/")
        self.assertEqual(uri, "build/package")
        self.assertNotIn(uri, ("", ".", "..", "../..", "../../"))

    def test_routes_and_payload_version(self):
        events = self.fn["Properties"]["Events"]
        routes = {(e["Properties"]["Method"], e["Properties"]["Path"]) for e in events.values()}
        # The original four Sprint 11 routes plus the Sprint 12 metadata-only planner.
        self.assertEqual(routes, {("GET", "/api/health"), ("POST", "/api/analyze"),
                                  ("POST", "/api/check"), ("POST", "/api/validate-evidence"),
                                  ("POST", "/api/local-jobs/plan")})
        for e in events.values():
            self.assertEqual(e["Type"], "HttpApi")
            self.assertEqual(e["Properties"]["PayloadFormatVersion"], "2.0")

    def test_offline_environment(self):
        env = self.doc["Globals"]["Function"]["Environment"]["Variables"]
        self.assertEqual(env, {"VIRASAT_ALLOW_CLOUD": "0", "AWS_EC2_METADATA_DISABLED": "true",
                               "HF_HUB_OFFLINE": "1", "OLLAMA_NO_CLOUD": "1", "VIRASAT_SAM_DEADLINE": "25"})

    def test_only_one_function_and_no_cloud_services(self):
        self.assertEqual(list(self.doc["Resources"]), ["VirasatLocalFunction"])
        self.assertNotIn("Outputs", self.doc)
        for word in ("S3", "DynamoDB", "Bedrock", "Policies", "Role", "LocalStack"):
            self.assertNotIn(word, self.text)

    def test_no_deployment_configuration(self):
        for name in ("samconfig.toml", "samconfig.yaml", "samconfig.yml"):
            self.assertFalse((SAM / name).exists(), name)
        script = (SAM / "sam-local.ps1").read_text(encoding="utf-8")
        self.assertNotIn("sam deploy", script)
        self.assertNotIn("sam sync", script)
        self.assertIn("--skip-pull-image", script)
        self.assertIn("SAM_CLI_TELEMETRY", script)
        self.assertIn("127.0.0.1", script)


if __name__ == "__main__":
    unittest.main()
