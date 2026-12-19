"""Parse the two files into the same strict transaction model."""

import csv
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from unicodedata import normalize


@dataclass(frozen=True, slots=True)
class Entry:
    id: str
    day: date
    description: str
    cents: int
    ref: str = ""

    def as_dict(self):
        return {
            "id": self.id,
            "data": self.day.isoformat(),
            "descricao": self.description,
            "centavos": self.cents,
            "referencia": self.ref,
        }


def fold(text: str) -> str:
    return "".join(c for c in normalize("NFD", text.casefold()) if not "\u0300" <= c <= "\u036f")


def parse_cents(raw: str) -> int:
    """Reject ambiguous thousands, exponents and fractions below one cent."""
    value = raw.strip()
    if value.startswith("-R$"):
        value = "-" + value[3:].lstrip()
    else:
        value = value.removeprefix("R$").lstrip()
    if re.fullmatch(r"[+-]?(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]{1,2}", value):
        value = value.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"[+-]?[0-9]{1,13}(?:\.[0-9]{1,2})?", value):
        raise ValueError(f"valor inválido ou ambíguo {raw!r}, use -1234,56")
    integer, _, fraction = value.lstrip("+-").partition(".")
    amount = int(integer) * 100 + int(fraction.ljust(2, "0"))
    return -amount if value.startswith("-") else amount


def parse_day(value: str) -> date:
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"data inválida {value!r}, use DD/MM/AAAA ou AAAA-MM-DD")


def read_csv(path: Path) -> list[Entry]:
    """Keep input order as the deterministic tiebreaker between equivalent IDs."""
    required = {"id", "data", "descricao", "valor"}
    entries = []
    ids = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        header = source.readline()
        delimiter = max([";", ",", "\t"], key=header.count)
        source.seek(0)
        reader = csv.reader(source, delimiter=delimiter, strict=True)
        try:
            fields = [fold(x.strip()) for x in next(reader, [])]
            missing = sorted(required - set(fields))
            if missing:
                raise ValueError(f"colunas ausentes {', '.join(missing)}")
            if len(fields) != len(set(fields)):
                raise ValueError("nome de coluna duplicado")
            for values in reader:
                if not values:
                    continue
                if len(values) != len(fields):
                    raise ValueError(f"esperava {len(fields)} campos, recebeu {len(values)}")
                row = dict(zip(fields, (v.strip() for v in values)))
                if any(not row[key] for key in required):
                    raise ValueError("há um campo obrigatório vazio")
                if row["id"] in ids:
                    raise ValueError(f"ID duplicado {row['id']!r}")
                if any("\x00" in v for v in values):
                    raise ValueError("caractere NUL inválido")
                ids.add(row["id"])
                entries.append(Entry(
                    row["id"], parse_day(row["data"]), row["descricao"],
                    parse_cents(row["valor"]), row.get("referencia", ""),
                ))
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"{path.name}, linha {reader.line_num} • {exc}") from exc
    return entries
