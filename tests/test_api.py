import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from dify_sandbox.api import app

URL = "/v1/sandbox/run"
PAYLOAD = {"language": "python3", "code": "print(42)"}


@patch.dict(os.environ, API_KEY="test")
class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, headers={"X-Api-Key": "test"})

    def test_auth(self):
        self.assertEqual(self.client.get("/health").json(), "ok")
        self.assertEqual(TestClient(app).post(URL, json=PAYLOAD).status_code, 401)

    def test_policy(self):
        for option in (dict(enable_network=True), dict(preload="x"), dict(language="bash")):
            self.assertEqual(self.client.post(URL, json=PAYLOAD | option).status_code, 400)

    @patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError)
    def test_no_fallback(self, spawn):
        self.assertEqual(self.client.post(URL, json=PAYLOAD).status_code, 503)
        spawn.assert_called_once()
        args = spawn.call_args.args
        self.assertEqual(args[0], "docker")
        for flag in ("--runtime=runsc", "--network=none", "--read-only", "--cap-drop=ALL"):
            self.assertIn(flag, args)
        self.assertNotIn(PAYLOAD["code"], args)

    @patch("dify_sandbox.runner.run")
    def test_response(self, run):
        run.return_value = dict(stdout="42\n", stderr="log", error="", exit_code=0)
        data = self.client.post(URL, json=PAYLOAD).json()
        self.assertEqual(data, dict(code=0, message="success", data=run.return_value))

    @unittest.skipUnless(os.getenv("TEST_RUNSC") == "1", "requires Docker and runsc")
    def test_isolated_workers(self):
        for lang, source in [
            ("python3", "import os; assert os.getuid()==65534 and 'API_KEY' not in os.environ; print(42)"),
            ("nodejs", "console.log(42)"),
        ]:
            response = self.client.post(URL, json=dict(language=lang, code=source))
            self.assertEqual(response.json()["data"]["stdout"], "42\n")
        for source in ["open('/forbidden','w')", "while True: pass"]:
            response = self.client.post(URL, json=PAYLOAD | dict(code=source))
            self.assertNotEqual(response.json()["data"]["exit_code"], 0)
