"""Black-box tests for the recall-shelf CLI. / 记忆库命令行黑盒测试。"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/recall-shelf/scripts/shelf.py"
BODY = "月球温室\n\nUse a silverleaf canopy during the simulated eclipse."


class ShelfTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "shelf"
        self.cli("init")

    def cli(self, *args, stdin="", fail=False):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(SCRIPT), "--root", str(self.root), *args],
            input=stdin, capture_output=True, encoding="utf-8", timeout=15,
            cwd=self.root.parent,
        )
        if fail:
            self.assertNotEqual(result.returncode, 0, args)
            self.assertNotIn("silverleaf", result.stdout + result.stderr)
        else:
            self.assertEqual(result.returncode, 0, (args, result.stdout, result.stderr))
        return result.stdout

    def add(self, card_id, *options, body=BODY, fail=False):
        return self.cli(
            "add", "--id", card_id, "--kind", "decision", "--title", "Lunar greenhouse",
            "--source", "confirmed", "--tag", "lunar", "--tag", "botany", *options,
            stdin=body, fail=fail,
        )

    def find(self, *options):
        rows = json.loads(self.cli("find", "lunar", *options))
        self.assertIsInstance(rows, list)
        for row in rows:
            self.assertNotIn("body", row)
            self.assertNotIn("silverleaf", json.dumps(row))
        return [row["id"] for row in rows]

    def test_lifecycle(self):
        self.assertEqual(self.find(), [])
        self.add("canopy")
        self.assertEqual(self.find(), [])
        self.cli("read", "canopy", fail=True)
        self.assertEqual([r["id"] for r in json.loads(self.cli("review"))], ["canopy"])
        self.assertEqual(json.loads(self.cli("read", "canopy", "--draft"))["body"], BODY)
        self.cli("activate", "canopy")
        self.assertEqual(self.find(), ["canopy"])
        self.assertEqual(json.loads(self.cli("read", "canopy"))["body"].strip(), BODY)
        self.cli("retire", "canopy")
        self.assertEqual(self.find(), [])
        self.cli("read", "canopy", fail=True)
        self.cli("verify")

    def test_scope_and_expiry(self):
        self.add("common", "--confirmed")
        self.add("expired", "--confirmed", "--until", "2000-01-01")
        scope = ("--project", "dome")
        self.add("local", "--confirmed", *scope)
        self.assertEqual(self.find(), ["common"])
        self.assertEqual(self.find("--project", "dome-east"), ["common"])
        self.assertCountEqual(self.find(*scope), ["common", "local"])
        self.cli("read", "local", fail=True)
        self.cli("read", "local", "--project", "dome-east", fail=True)
        self.cli("read", "expired", fail=True)
        for card_id in ("local", "common"):
            self.assertEqual(json.loads(self.cli("read", card_id, *scope))["body"].strip(), BODY)

    def test_result_limits(self):
        for number in range(6):
            self.add(f"plot-{number}", "--confirmed")
        self.assertEqual(len(self.find("--limit", "1")), 1)
        self.assertEqual(len(set(self.find("--limit", "5"))), 5)
        for invalid in ("0", "6"):
            self.cli("find", "lunar", "--limit", invalid, fail=True)

    def test_invalid_writes_preserve_cards(self):
        self.add("canopy", "--confirmed")
        card = self.root / "cards/canopy.md"
        original = card.read_bytes()
        self.add("canopy", body="Replacement text", fail=True)
        self.add("../outside", fail=True)
        self.add("calendar", "--until", "2031-02-29", fail=True)
        self.assertFalse((self.root / "outside.md").exists())
        self.assertEqual(card.read_bytes(), original)
        self.cli("verify")

    def test_reindex_repairs_each_derived_file(self):
        self.add("canopy", "--confirmed")
        card = self.root / "cards/canopy.md"
        original = card.read_bytes()
        for filename in ("index.md", "manifest.json"):
            with self.subTest(filename=filename):
                (self.root / filename).write_text("{}\n", encoding="utf-8")
                self.cli("verify", fail=True)
                self.cli("reindex")
                self.cli("verify")
                self.assertEqual(self.find(), ["canopy"])
                self.assertEqual(card.read_bytes(), original)

    def test_audit_omits_queries_and_bodies(self):
        self.add("canopy", "--confirmed")
        self.cli("read", "canopy")
        self.cli("find", "quartzsprout")
        log = (self.root / "audit.jsonl").read_text(encoding="utf-8")
        records = [json.loads(line) for line in log.splitlines()]
        self.assertTrue(records)
        for marker in ("silverleaf", "quartzsprout"):
            self.assertNotIn(marker, json.dumps(records).lower())

    def test_store_boundaries(self):
        self.cli("init", fail=True)
        self.cli("verify")
        repo = self.root.parent / "sample-repo"
        (repo / ".git").mkdir(parents=True)
        self.root = repo / "shelf"
        self.cli("init", fail=True)
        self.assertFalse(self.root.exists())

    def test_credentials_and_inferences(self):
        self.add("secret", body="token=" + "silverleaf", fail=True)
        self.add("secret", body=json.dumps({"api_key": "silverleaf"}), fail=True)
        self.add("guess", "--source", "inferred")
        self.cli("activate", "guess", fail=True)
        self.assertFalse((self.root / "cards/secret.md").exists())
        self.assertEqual(self.find(), [])
        self.cli("verify")

    def test_private_review_and_tamper_detection(self):
        self.add("pending", "--project", "dome")
        self.assertEqual(json.loads(self.cli("review")), [])
        self.cli("read", "pending", "--draft", fail=True)
        self.assertEqual(len(json.loads(self.cli("review", "--project", "dome"))), 1)
        self.add("lamps", "--confirmed", "--tag", "夜灯")
        self.assertEqual(json.loads(self.cli("find", "夜灯"))[0]["id"], "lamps")
        card = self.root / "cards/lamps.md"
        with card.open("a", encoding="utf-8") as stream:
            stream.write("Changed off-line.")
        self.cli("read", "lamps", fail=True)
        self.cli("verify", fail=True)
        self.add("another", fail=True)

    def test_status_requires_exact_project(self):
        self.add("night", "--project", "lunar")
        self.add("shared")
        for command in ("activate", "retire"):
            self.cli(command, "night", fail=True)
            self.cli(command, "night", "--project", "mars", fail=True)
            self.cli(command, "shared", "--project", "lunar", fail=True)
            self.cli(command, "night", "--project", "lunar")
            self.cli(command, "shared")
        self.cli("verify")

    def test_tampered_scope_does_not_expose_metadata(self):
        self.add("night", "--project", "lunar", "--confirmed")
        manifest = self.root / "manifest.json"
        rows = json.loads(manifest.read_text(encoding="utf-8"))
        rows[0]["project"] = "mars"
        manifest.write_text(json.dumps(rows), encoding="utf-8")
        self.cli("find", "lunar", "--project", "mars", fail=True)
        self.cli("read", "night", "--project", "mars", fail=True)


if __name__ == "__main__":
    unittest.main()
