import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import core


class TempConfig(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        patcher = mock.patch.multiple(
            core, CADDYFILE=self.dir / "Caddyfile", CF_CONFIG=self.dir / "config.yml",
            PID_FILE=self.dir / "pids.json")
        patcher.start()
        self.addCleanup(patcher.stop)


class CaddyfileTests(TempConfig):
    def test_paths_with_spaces_round_trip(self):
        roots = {8081: r"C:\Users\John Smith\Sites\a", 8082: "/tmp/it's `odd`"}
        core.write_caddyfile(roots)
        self.assertEqual(core.parse_caddyfile(), roots)

    def test_old_unquoted_path_is_repaired(self):
        core.CADDYFILE.write_text(":8081 {\n\troot * /srv/My Site\n\tfile_server\n}\n")
        core.write_caddyfile(core.parse_caddyfile())
        self.assertIn("root * `/srv/My Site`", core.CADDYFILE.read_text())

    def test_manual_edits_survive(self):
        core.CADDYFILE.write_text(
            "{\n\temail me@example.com\n}\n\n# my proxy\n:9000 {\n\treverse_proxy localhost:3000\n}\n\n"
            ":8081 {\n\troot * /srv/a\n\theader X-Test \"{http.request.uri}\"\n\tfile_server\n}\n")
        core.write_caddyfile({8081: "/srv/a", 8082: "/srv/b"})
        text = core.CADDYFILE.read_text()
        for kept in ("email me@example.com", "# my proxy", "reverse_proxy localhost:3000", "header X-Test"):
            self.assertIn(kept, text)
        core.write_caddyfile({8082: "/srv/b"})
        text = core.CADDYFILE.read_text()
        self.assertNotIn("/srv/a", text)
        self.assertIn("reverse_proxy localhost:3000", text)
        self.assertEqual(core.parse_caddyfile(), {8082: "/srv/b"})


CONFIG = """# my tunnel
tunnel: abc
credentials-file: /c/abc.json
protocol: http2

ingress:
  # the api
  - hostname: api.example.com
    service: https://localhost:8443
    originRequest:
      noTLSVerify: true
  - hostname: old.example.com
    service: http://127.0.0.1:8081
  - service: http_status:404
warp-routing:
  enabled: false
"""


class TunnelConfigTests(TempConfig):
    def test_custom_settings_survive_add_and_remove(self):
        core.CF_CONFIG.write_text(CONFIG)
        cf = core.parse_cf_config()
        self.assertEqual(cf["ingress"][0]["service"], "https://localhost:8443")
        routes = [r for r in cf["ingress"] if r.get("hostname") != "old.example.com" and r.get("hostname")]
        routes.append({"hostname": "new.example.com", "service": "http://127.0.0.1:3000"})
        core.write_cf_config(cf["tunnel"], cf["credentials_file"], routes)
        text = core.CF_CONFIG.read_text()
        for kept in ("# my tunnel", "protocol: http2", "# the api", "noTLSVerify: true", "warp-routing:\n  enabled: false"):
            self.assertIn(kept, text)
        self.assertNotIn("old.example.com", text)
        self.assertLess(text.index("new.example.com"), text.index("http_status:404"))
        self.assertEqual((self.dir / "config.yml.bak").read_text(), CONFIG)

    def test_new_file(self):
        core.write_cf_config("abc", "/c/abc.json", [])
        cf = core.parse_cf_config()
        self.assertEqual((cf["tunnel"], cf["ingress"]), ("abc", [{"service": "http_status:404"}]))


class InstallTests(TempConfig):
    def test_only_a_verified_download_is_installed(self):
        import io, tarfile
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tf:
            info = tarfile.TarInfo("caddy")
            info.size = 3
            tf.addfile(info, io.BytesIO(b"new"))
        data = buffer.getvalue()

        def download(url, dest, **kwargs):
            dest.write_bytes(data)

        bin_dir = self.dir / "bin"
        bin_dir.mkdir()
        with mock.patch.multiple(
                core, IS_WIN=False, IS_MAC=False, _download_file=download,
                ensure_dirs=lambda: None, get_bin_dir=lambda: bin_dir,
                set_auto_install_skipped=lambda *a: None,
                binary_info=lambda n: {"installed": True, "version": "v"}):
            for sha, installed in (("0" * 64, False), (hashlib.sha256(data).hexdigest(), True)):
                with mock.patch.object(core, "release_asset", return_value=("https://x/caddy.tar.gz", sha)):
                    self.assertEqual(core.install_binary("caddy")[0], installed)
                self.assertEqual((bin_dir / "caddy").exists(), installed)
        self.assertEqual([p.name for p in bin_dir.iterdir()], ["caddy"])


class DomainCheckTests(unittest.TestCase):
    def check(self, resolves=True, response=None, error=None):
        with mock.patch.object(core, "_resolves", side_effect=lambda h: resolves or h == "cloudflare.com"), \
                mock.patch.object(core, "_https_probe", return_value=response, side_effect=error):
            return core.check_domain("a.example.com")

    def test_states(self):
        cf = {"cf-ray": "x"}
        self.assertEqual(self.check(resolves=False), ("bad", "No DNS record"))
        self.assertEqual(self.check(response=(200, cf, ""))[0], "ok")
        self.assertIn("tunnel not connected", self.check(response=(530, cf, "error code: 1033"))[1])
        self.assertIn("app not responding", self.check(response=(502, cf, ""))[1])
        self.assertIn("outside Cloudflare", self.check(response=(200, {}, ""))[1])
        self.assertEqual(self.check(error=OSError("x"))[0], "warn")


class RouteOutputTests(unittest.TestCase):
    def test_record_created_in_another_domain_is_reported(self):
        line = "INF Added CNAME {} which will route to this tunnel tunnelID=x"
        self.assertEqual(core.wrong_record(line.format("b.com.a.com"), "b.com"), "b.com.a.com")
        self.assertIsNone(core.wrong_record(line.format("www.a.com"), "www.a.com"))


class CreateDnsTests(TempConfig):
    def test_needs_a_tunnel_then_routes(self):
        with mock.patch.object(core, "find_binary", return_value="cf"), \
                mock.patch.object(core, "run_cmd", return_value=(0, "", "")) as run:
            self.assertFalse(core.create_dns_record("a.com")[0])
            core.write_cf_config("abc", "/c.json", [])
            self.assertTrue(core.create_dns_record("a.com")[0])
            run.assert_called_once_with(["cf", "tunnel", "route", "dns", "abc", "a.com"])


class OtherTests(TempConfig):
    def test_apex(self):
        self.assertTrue(core.is_apex_domain("example.com"))
        self.assertTrue(core.is_apex_domain("example.co.in"))
        self.assertFalse(core.is_apex_domain("blog.example.com"))

    def test_checksum_mismatch_removes_file(self):
        path = self.dir / "f"
        path.write_bytes(b"abc")
        core.verify_sha256(path, hashlib.sha256(b"abc").hexdigest())
        with self.assertRaises(RuntimeError):
            core.verify_sha256(path, "0" * 64)
        self.assertFalse(path.exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "uses Linux process names")
    def test_running_process_is_found_again_and_stopped(self):
        proc = subprocess.Popen(["sleep", "30"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        core._save_pid("sleep", proc.pid)
        with mock.patch.dict(core._PROCS, clear=True), mock.patch.object(core, "IS_MAC", False):
            self.assertEqual(core.service_status("sleep")["pid"], proc.pid)
            self.assertTrue(core._stop_process("sleep"))
            self.assertFalse(core.service_status("sleep")["running"])


if __name__ == "__main__":
    unittest.main()
