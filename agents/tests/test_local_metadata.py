import unittest
from unittest.mock import patch
from importlib.util import find_spec
from agents.ollama_local import preflight, settings


@unittest.skipUnless(find_spec("httpx"), "requires agent dependencies")
class LocalMetadataTests(unittest.TestCase):
    @patch("httpx.Client")
    def test_raw_model_metadata(self, client):
        post = client.return_value.__enter__.return_value.post
        response = post.return_value
        response.status_code = 200
        cfg = settings()
        local = {"capabilities": ["vision"]}
        for metadata in (None, {}, {"capabilities": ["completion"]},
                         dict(local, remote_model="remote"),
                         dict(local, remote_host="https://example.invalid")):
            response.json.return_value = metadata
            with self.subTest(metadata=metadata), self.assertRaises(RuntimeError):
                preflight(cfg)
        response.json.return_value = local
        preflight(cfg)
        self.assertFalse(client.call_args.kwargs["trust_env"])
        self.assertFalse(client.call_args.kwargs["follow_redirects"])
        post.assert_called_with(cfg["host"] + "/api/show", json={"model": cfg["model_id"]})
