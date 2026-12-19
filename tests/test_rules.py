import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from concilia.matching import reconcile
from concilia.records import Entry, parse_cents, parse_day, read_csv


def entry(identifier, day=1, value=100, text="Pix Ipê", ref=""):
    return Entry(identifier, date(2026, 1, day), text, value, ref)


class RulesTests(unittest.TestCase):
    def test_amount_formats(self):
        for text in ["-4.210,09", "-4210.09", "R$ -4.210,09", "-R$ 4210,09"]:
            self.assertEqual(parse_cents(text), -421009)
        self.assertEqual(parse_cents("0,1"), 10)
        self.assertEqual(parse_cents("+100"), 10000)
        self.assertEqual(parse_cents("-0,01"), -1)

    def test_amount_invalid(self):
        for bad in ["1.200", "1,234", "1e3", "NaN", "2.5,90", ".2", "1 2", "(1,00)"]:
            with self.assertRaises(ValueError, msg=bad):
                parse_cents(bad)

    def test_invalid_date(self):
        with self.assertRaises(ValueError):
            parse_day("29/02/2025")
        self.assertEqual(parse_day("29/02/2024"), parse_day("2024-02-29"))

    def test_csv_bom_quoting_delimiter(self):
        with TemporaryDirectory() as path:
            file = Path(path) / "x.csv"
            for sep in [",", ";", "\t"]:
                data = sep.join(["ID", "Data", "Descrição", "Valor"]) + "\n"
                data += sep.join(["001", "01/01/2026", '"Pix, Ipê; Matriz"', '"1,00"'])
                file.write_text(data, encoding="utf-8-sig")
                self.assertEqual(read_csv(file), [entry("001", text="Pix, Ipê; Matriz")])

    def test_csv_fails_with_context(self):
        good = "id;data;descricao;valor\n01;01/01/2026;Ipê;1,00\n"
        with TemporaryDirectory() as path:
            file = Path(path) / "erros.csv"
            for row in ["01;02/01/2026;Item;4", "02;;;4", "02;01/01/2026;Extra;1;2"]:
                file.write_text(good + row, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, r"erros.csv, linha 3"):
                    read_csv(file)

    def test_strict_sign_and_zero(self):
        for amount in [-1, 0]:
            rows = reconcile([entry("a")], [entry("b", value=amount)], cents=200)
            self.assertEqual([x.status for x in rows], ["sem_par", "sem_par"])
        [zero] = reconcile([entry("a", value=0)], [entry("b", value=0)])
        self.assertEqual(zero.delta, 0)

    def test_ref_filter(self):
        rows = reconcile([entry("x", ref="A")], [entry("y", ref="b"), entry("z", ref="a")])
        self.assertEqual(rows[0].ledger.id, "z")
        self.assertEqual(rows[0].cost.total, 0)
        self.assertEqual(rows[1].status, "sem_par")

    def test_words_and_dates(self):
        [row] = reconcile([entry("x")], [entry("z", day=2, text="IPE • PIX!")])
        self.assertEqual(row.cost.similarity, 100)
        self.assertEqual(row.status, "sugerido")
        [row] = reconcile([entry("x")], [entry("z", day=4, text="IPE")])
        self.assertEqual(len(row.reasons), 2)
        self.assertEqual(row.cost.total, 180)

    def test_boundaries(self):
        a, b = [entry("x")], [entry("z", day=3, value=102)]
        for days, cents in [(1, 2), (2, 1)]:
            self.assertEqual(len(reconcile(a, b, days, cents)), 2)
        [row] = reconcile(a, b, 2, 2)
        self.assertEqual(row.delta, -2)
        self.assertEqual(row.status, "revisar")
        for days, cents in [(32, 0), (-1, 0), (1, -1), (1, 100001)]:
            with self.assertRaises(ValueError):
                reconcile(a, b, days, cents)

    def test_selected_costlier_option(self):
        a, b = entry("A", day=2), entry("B", day=1)
        x, y = entry("X", day=2), entry("Y", day=3)
        rows = reconcile([a, b], [x, y], days=1)
        self.assertEqual([row.ledger for row in rows], [y, x])
        self.assertEqual(rows[0].status, "revisar")
        self.assertIn("global", rows[0].reasons[0])

    def test_one_sided_and_empty(self):
        self.assertEqual(reconcile([], []), [])
        [row] = reconcile([], [entry("x")])
        self.assertEqual(row.status, "sem_par")
        self.assertIsNone(row.bank)

    def test_ambiguous_unbalanced_rows(self):
        rows = reconcile([entry("X"), entry("Y")], [entry("Z")])
        self.assertEqual({x.status for x in rows}, {"sem_par", "revisar"})
        self.assertEqual(sum(r.tied for r in rows), 1)
        self.assertEqual(rows[0].options, rows[1].options)
