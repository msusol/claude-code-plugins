import http.client
import importlib.util
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path


class HostCheck(unittest.TestCase):
    """The Host header must name a loopback address (DNS-rebinding guard)."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "serve_hub", Path(__file__).resolve().parents[1] / "plugins/docs-hub/scripts/serve_hub.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), cls.mod.MultiHandler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def status(self, host):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.putrequest("GET", "/", skip_host=True)
        if host is not None:
            c.putheader("Host", host)
        c.endheaders()
        code = c.getresponse().status
        c.close()
        return code

    def test_bad_host_is_403(self):
        for h in ("evil.example", "evil.example:8781", "127.0.0.1.evil.example", None):
            self.assertEqual(self.status(h), 403, h)

    def test_loopback_hosts_pass(self):
        for h in ("127.0.0.1", "127.0.0.1:8781", "localhost:8781", "[::1]:8781"):
            self.assertNotEqual(self.status(h), 403, h)

    def test_host_allowed_unit(self):
        a = self.mod.host_allowed
        self.assertTrue(a("[::1]:80", "127.0.0.1"))
        self.assertFalse(a("", "127.0.0.1"))
        self.assertFalse(a("10.0.0.5", "127.0.0.1"))


if __name__ == "__main__":
    unittest.main()
