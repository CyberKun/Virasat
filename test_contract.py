import json
from contextlib import ExitStack
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch
import core
import server

class ContractTests(unittest.TestCase):
    def test_cloud_flag_cannot_select_metered_provider(self):
        from unittest.mock import Mock
        cloud = Mock()
        with patch.dict("os.environ", VIRASAT_ALLOW_CLOUD="1"), patch.dict(
            "sys.modules", {"agents.pipeline": cloud, "agents.local_pipeline": None}
        ):
            with self.assertRaises(RuntimeError):
                core.check({}, b"")
            with self.assertRaises(RuntimeError):
                core.analyze(None, None)
            self.assertEqual(cloud.mock_calls, [])

    def setUp(self):
        self.recipe = core.fixture("demo")
        self.recipe["sample"] = False
        self.obs = core.fixture("observations")

    def test_valid(self):
        core.validate(self.recipe,self.obs)
        for result in core.fixture("checks").values():
            core.validate_check(result)

    def test_evidence(self):
        for pos, change in [(0,{"text":"100 grams"}),(1,{"at":21}),(0,{"at":-1}),(1,{"source":"guess"})]:
            recipe = core.fixture("demo")
            recipe["sample"] = False
            recipe["steps"][1]["evidence"][pos].update(change)
            with self.assertRaises(ValueError):
                core.validate(recipe,self.obs)

    def test_missing(self):
        self.recipe["steps"][0]["evidence"] = []
        with self.assertRaises(ValueError):
            core.validate(self.recipe,self.obs)

    def test_api(self):
        with server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler) as api, ExitStack() as cleanup:
            threading.Thread(target=api.serve_forever, daemon=True).start()
            cleanup.callback(api.shutdown)
            def call(route, status, data=None, mime="video/mp4"):
                conn=HTTPConnection(*api.server_address,timeout=4)
                conn.request("POST" if data else "GET","/api/"+route,data,{"Content-Type":mime,"X-Virasat":"1"})
                response=conn.getresponse()
                self.assertEqual(response.status,status)
                result=json.loads(response.read())
                conn.close()
                return result
            self.assertTrue(call("demo",200)["sample"])
            self.assertEqual(call("demo/blur",200)["decision"],"uncertain")
            call("demo/unknown",404)
            call("analyze",415,b"a","text/plain")
            call("check",422,b"{}","application/json")
            with patch("core.analyze",side_effect=RuntimeError):
                call("analyze",503,b"a")
            with patch("core.analyze",return_value=self.recipe) as run:
                self.assertFalse(call("analyze",200,b"a")["sample"])
                self.assertFalse(run.call_args.args[0].exists())
