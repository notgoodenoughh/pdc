import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test import SimpleTestCase
from .backup_status import backup_status
from .monitor import power_history, services


class MonitorTests(SimpleTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.now = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)

    def test_ranges(self):
        f = self.folder / "power-week.json"
        t = int(self.now.timestamp())
        f.write_text(json.dumps([[t-604800, 1, 23], [t-400, 51, 30], [t-60, 55, 32.5],
                                 [t+10, 90, 50], [t, 101, 2]]))
        report = power_history(self.folder, self.now, timezone.utc)
        self.assertEqual(report["rows"], [("31.12 11:00", "51–55", "30–32,5")])
        self.assertEqual(report["temperature"], 32.5)
        f.write_text(json.dumps([[t-910, 51, 30]]))
        self.assertIsNone(power_history(self.folder, self.now, timezone.utc)["temperature"])
        f.write_text("{")
        self.assertIsNone(power_history(self.folder, self.now, timezone.utc))

    @patch("core.monitor.shutil.which", return_value="sv")
    @patch("core.monitor.subprocess.run")
    def test_status(self, run, which):
        def fake(args, **kw):
            return type("Response", (), {"stdout": f"run: {args[2]}: pid\ndown: {args[3]}: stopped"})
        run.side_effect = fake
        result = services(self.folder, self.now)
        self.assertEqual([s[1] for s in result[:3]], ["ok", "down", "warn"])
        run.side_effect = OSError
        self.assertTrue(all(s[1] == "warn" for s in services(self.folder, self.now)))

    def test_verified(self):
        with self.settings(VAULT_STATE=self.folder):
            state = dict(name="20261231T110000Z-"+"a"*64+".age", sha256="b"*64,
                         snapshot_bytes=1234, verified_at="2026-12-31T11:04:00+00:00")
            path = self.folder / "success.json"
            path.write_text(json.dumps(state))
            status = backup_status(self.now, "UTC")
            self.assertIn("11:04", status["sent"])
            self.assertEqual(status["snapshot_bytes"], 1234)
            state.update(snapshot_bytes=-1, verified_at="unknown")
            path.write_text(json.dumps(state))
            self.assertNotIn("sent", backup_status(self.now, "UTC"))
