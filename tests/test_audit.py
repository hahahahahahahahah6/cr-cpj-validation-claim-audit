import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cr_cpj_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        self.assertEqual(claims("We validate the Costa Rican CPJ."), (True, False))
        self.assertEqual(claims("CPJ validation is supported."), (True, False))
        self.assertEqual(
            claims("We check the Cédula de Persona Jurídica."),
            (True, False))
        self.assertEqual(claims("It does not validate CPJ numbers."), (False, True))
        self.assertEqual(claims("No CPJ checking is performed."), (False, True))
        self.assertEqual(
            claims("Does not validate cpj; verify cpj number."), (True, True))
        self.assertEqual(claims(prose("```\nvalidate cpj\n```")), (False, False))
        self.assertEqual(claims("Unrelated prose."), (False, False))

    def test_evidence(self):
        for source in (
            "import stdnum.cr.cpj\nstdnum.cr.cpj.validate(x)",
            "from stdnum.cr import cpj as card\ncard.is_valid(x)",
            "from stdnum.cr.cpj import validate as check\ncheck(x)",
            "from custom import is_valid_cpj\nis_valid_cpj(x)",
            "obj.check_costa_rican_tax_number(x)",
        ):
            self.assertTrue(evidence(source), source)
        for source in (
            "from stdnum.cr.cpj import validate\nvalidate = other\nvalidate(x)",
            "from stdnum.cr import cpj\ncpj = other\ncpj.validate(x)",
            "def validate(x): pass\nvalidate(x)",
            "broken !",
        ):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("We validate CPJ numbers.\n")
            (root / "tests").mkdir()
            (root / "tests/test_sample.py").write_text(
                "from stdnum.cr.cpj import validate\nvalidate(x)\n")
            self.assertEqual(audit(root)["findings"][0]["severity"], "MEDIUM")
            cmd = [sys.executable, "-m", "cr_cpj_validation_claim_audit",
                   "audit", temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))

            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True,
                                      capture_output=True)

            finding = "documented-cr-cpj-validation-claim-false"
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run("--fail-on", finding).returncode, 1)
            self.assertEqual(run("--ignore", finding).returncode, 0)
            self.assertEqual(
                json.loads(run("--json", "--verbose").stdout)["findings"][0]["id"],
                finding)
            (root / "app.py").write_text(
                "from stdnum.cr.cpj import is_valid\nis_valid(x)\n")
            (root / "README.md").write_text("It does not validate CPJ.\n")
            self.assertEqual(audit(root)["findings"][0]["id"],
                             "documented-no-cr-cpj-validation-claim-false")
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run("--bad").returncode, 1)
            self.assertEqual(run(str(root / "missing")).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)["findings"])
        self.assertEqual(
            claims(prose((ROOT / "README.md").read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        result = subprocess.run(
            [sys.executable, "-m", "cr_cpj_validation_claim_audit", "--version"],
            env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "0.1.0"))


@unittest.skipUnless(importlib.util.find_spec("stdnum"),
                     "python-stdnum not installed")
class LiveFacts(unittest.TestCase):
    def test_cpj(self):
        from stdnum.cr import cpj
        from stdnum.exceptions import (
            InvalidComponent, InvalidFormat, InvalidLength)
        for name in ("validate", "is_valid", "compact", "format"):
            self.assertTrue(callable(getattr(cpj, name)), name)
        for name in ("split", "mask", "info", "checksum", "calc_check_digit"):
            self.assertFalse(hasattr(cpj, name), name)
        self.assertEqual(cpj.validate("3-101-999999"), "3101999999")
        self.assertEqual(cpj.validate("4 000 042138"), "4000042138")
        self.assertEqual(cpj.validate("2100123456"), "2100123456")
        self.assertEqual(cpj.validate("2200000001"), "2200000001")
        self.assertEqual(cpj.validate("5001123456"), "5001123456")
        self.assertEqual(cpj.validate(" 3-101-999999 "), "3101999999")
        self.assertEqual(cpj.compact(" 3-101-999999 "), "3101999999")
        self.assertEqual(cpj.format("3101999999"), "3-101-999999")
        self.assertEqual(cpj.format("4000042138"), "4-000-042138")
        self.assertTrue(cpj.is_valid("3101999999"))
        cases = (
            (InvalidLength, ("310132541", "31013254123", "")),
            (InvalidFormat, ("310132541A",)),
            (InvalidComponent, ("1101325412", "6101325412", "3534123559",
                                "2101123456", "4001123456", "5002123456")),
        )
        for exception, values in cases:
            for value in values:
                with self.subTest(value=value), self.assertRaises(exception):
                    cpj.validate(value)
                self.assertFalse(cpj.is_valid(value))


if __name__ == "__main__":
    unittest.main()
