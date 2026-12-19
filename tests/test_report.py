import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from concilia.__main__ import main
from concilia.matching import reconcile
from concilia.records import Entry, read_csv
from concilia.report import csv_row, money, render


ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "examples/extrato.csv"
LEDGER = ROOT / "examples/razao.csv"


class ReportTests(unittest.TestCase):
    def test_cli_export(self):
        with tempfile.TemporaryDirectory() as path:
            target = Path(path) / "result"
            args = [str(BANK), str(LEDGER), "--centavos", "1", "-o", str(target)]
            with redirect_stdout(io.StringIO()):
                main(args)
            obj = json.loads((target / "conciliacao.json").read_text(encoding="utf-8"))
            info = obj["resumo"]
            self.assertEqual((info["sugerido"], info["revisar"], info["sem_par"]), (15, 4, 2))
            self.assertEqual(len(obj["resultados"]), 21)
            self.assertEqual(sum(r["empate_global"] for r in obj["resultados"]), 2)
            with (target / "conciliacao.csv").open(encoding="utf-8-sig", newline="") as file:
                csv_rows = list(csv.DictReader(file, delimiter=";"))
            self.assertEqual(len(csv_rows), 21)
            self.assertEqual(csv_rows[9]["diferenca"], "0,01")
            for field in ["id_extrato", "id_razao"]:
                keys = [x[field] for x in csv_rows if x[field]]
                self.assertEqual(len(keys), 20)
                self.assertEqual(len(set(keys)), 20)
            html = (target / "index.html").read_text(encoding="utf-8")
            self.assertIn("95%", html)
            self.assertIn("NUV-11", html)
            with self.assertRaises(SystemExit) as error, redirect_stderr(io.StringIO()):
                main(args)
            self.assertEqual(error.exception.code, 2)

    def test_invalid_data_not_written(self):
        with tempfile.TemporaryDirectory() as path:
            out = Path(path) / "report"
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                main([str(BANK), str(LEDGER), "--dias", "-1", "-o", str(out)])
            self.assertFalse(out.exists())

    def test_html_escaping_csv_formula_guard(self):
        payload = '"><script>alert("ok")</script>'
        item = Entry("@test", date(2025, 1, 1), payload, -100, '=B2;"!\n')
        [row] = reconcile([item], [])
        html = render([row], 0, 0)
        self.assertNotIn(payload, html)
        self.assertEqual(html.count("<script>"), 1)
        self.assertIn("&lt;script&gt;", html)
        [cols] = csv.reader(io.StringIO(csv_row(row)), delimiter=";")
        self.assertEqual(cols[1], "'@test")
        self.assertEqual(cols[3], payload)
        self.assertEqual(cols[4], "-1,00")
        self.assertEqual(cols[5], "'" + item.ref)
        self.assertEqual(row.as_dict()["extrato"]["referencia"], item.ref)

    def test_empty_report(self):
        html = render([], 0, 0)
        self.assertIn("Sem datas", html)
        self.assertIn("0%", html)

    def test_money(self):
        self.assertEqual(money(-123456789), "−R$ 1.234.567,89")
        self.assertEqual(money(0), "R$ 0,00")
        self.assertEqual(money(None), "—")

    def test_demo_matches_current_code(self):
        rows = reconcile(read_csv(BANK), read_csv(LEDGER), days=3, cents=1)
        self.assertEqual((ROOT / "docs/index.html").read_text(encoding="utf-8"), render(rows, 3, 1))
