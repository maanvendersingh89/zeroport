import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    import guide
except ImportError:
    guide = None


@unittest.skipIf(guide is None, "PySide6 is not installed")
class GuideTests(unittest.TestCase):
    def test_every_provider_changes_nameservers_not_records(self):
        for name in guide.PROVIDERS:
            text = guide.nameserver_text(name)
            self.assertIn("two that Cloudflare gave you", text)
            self.assertNotIn("cfargotunnel", text)
