"""Portable outputs. The HTML contains all rows, styles and scripts inline."""

import csv
import io
import json
from collections import Counter
from html import escape
from pathlib import Path
from string import Template

from .matching import Result


LABELS = {"sugerido": "Sugerido", "revisar": "Revisar", "sem_par": "Sem par"}
HEADER = [
    "status", "id_extrato", "data_extrato", "descricao_extrato", "valor_extrato",
    "referencia_extrato", "id_razao", "data_razao", "descricao_razao", "valor_razao",
    "referencia_razao", "diferenca", "custo", "empate_global", "motivos",
]


def money(cents):
    if cents is None:
        return "—"
    integer, frac = divmod(abs(cents), 100)
    grouped = f"{integer:,}".replace(",", ".")
    return f"{'−' if cents < 0 else ''}R$ {grouped},{frac:02}"


def _numeric(cents):
    if cents is None:
        return ""
    integer, frac = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{integer},{frac:02}"


def _literal(value):
    # Keep untrusted text from starting a spreadsheet formula.
    if value.lstrip("\ufeff \r\n\t").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _csv_line(values):
    buf = io.StringIO(newline="")
    csv.writer(buf, delimiter=";", lineterminator="\r\n").writerow(values)
    return buf.getvalue()


def _columns(entry):
    if not entry:
        return [""] * 5
    return [
        _literal(entry.id), entry.day.isoformat(), _literal(entry.description),
        _numeric(entry.cents), _literal(entry.ref),
    ]


def csv_row(row):
    return _csv_line([
        row.status, *_columns(row.bank), *_columns(row.ledger), _numeric(row.delta),
        row.cost.total if row.cost else "", "sim" if row.tied else "não", " ".join(row.reasons),
    ])


def _entry(entry, name):
    if entry is None:
        return f'<div class="entry missing">Sem registro no {name}</div>'
    return f"""<div class="entry">
          <small>{name}</small>
          <div class="desc">{escape(entry.description)}</div>
          <span class="value">{money(entry.cents)}</span>
          <span class="id">{entry.day:%d/%m/%Y} · {escape(entry.id)}</span>
        </div>"""


def _details(row: Result):
    notes = " ".join(row.reasons) or "Os critérios de sugestão foram atendidos."
    metrics = ""
    if row.cost:
        cost = row.cost
        metrics = (
            f'<p>Custo <b>{cost.total}</b> · Intervalo <b>{cost.days} d</b> · '
            f'Descrições <b>{cost.similarity}%</b> · Referência comum '
            f'<b>{"sim" if cost.same_ref else "não"}</b></p>'
        )
    refs = [
        f"{label} <b>{escape(entry.ref) if entry.ref else '—'}</b>"
        for label, entry in (("Ref. extrato", row.bank), ("Ref. razão", row.ledger))
        if entry
    ]
    candidates = " · ".join(f"{escape(id_)} ({cost})" for id_, cost in row.options)
    origin = "razão" if row.bank else "extrato"
    return f"""<div class="explain">
        <strong>{notes}</strong>{metrics}
        <p>{" · ".join(refs)}</p>
        <p>Candidatos no {origin} e custos &nbsp; {candidates or "—"}</p>
      </div>"""


def _render_row(row):
    searchable = " ".join(
        f"{x.id} {x.description} {x.ref} {x.day:%d/%m/%Y} {money(x.cents)} {_numeric(x.cents)}"
        for x in (row.bank, row.ledger) if x
    )
    csv_data = escape(csv_row(row).removesuffix("\r\n")).replace("\r", "&#13;")
    return f"""
    <details class="line {row.status}" data-state="{row.status}"
             data-search="{escape(searchable)}" data-csv="{csv_data}">
      <summary>
        {_entry(row.bank, "extrato")}
        {_entry(row.ledger, "razão")}
        <div class="delta{' uneven' if row.delta else ''}">
          <small>Diferença</small>{money(row.delta)}
        </div>
        <div class="badge">
          <svg aria-hidden="true"><use href="#{row.status}"/></svg>{LABELS[row.status]}
        </div>
        <svg class="arrow" aria-hidden="true"><use href="#arrow"/></svg>
      </summary>
      {_details(row)}
    </details>"""


def summary(rows):
    counts = Counter(row.status for row in rows)
    bank = [row.bank for row in rows if row.bank]
    ledger = [row.ledger for row in rows if row.ledger]
    return {
        **{key: counts[key] for key in LABELS},
        "linhas_extrato": len(bank),
        "linhas_razao": len(ledger),
        "total_extrato_centavos": sum(x.cents for x in bank),
        "total_razao_centavos": sum(x.cents for x in ledger),
        "custo_total": sum(row.cost.total for row in rows if row.cost),
    }


def render(rows, days, cents):
    info = summary(rows)
    dates = [x.day for row in rows for x in (row.bank, row.ledger) if x]
    period = f"{min(dates):%d/%m/%Y} – {max(dates):%d/%m/%Y}" if dates else "Sem datas"
    matched = info["sugerido"] + info["revisar"]
    percent = round(100 * matched / info["linhas_extrato"]) if info["linhas_extrato"] else 0
    template = Template(Path(__file__).with_name("report.html").read_text(encoding="utf-8"))
    return template.substitute(
        **info,
        dias=days, tolerancia=money(cents), periodo=period,
        total_extrato=money(info["total_extrato_centavos"]),
        total_razao=money(info["total_razao_centavos"]),
        cobertura=percent, pares=matched, total=len(rows),
        linhas="".join(_render_row(row) for row in rows),
        cabecalho=escape(_csv_line(HEADER).strip()),
    )


def save(directory: Path, rows: list[Result], days: int, cents: int):
    payload = {
        "versao": 1,
        "tolerancias": {"dias": days, "centavos": cents},
        "resumo": summary(rows),
        "resultados": [row.as_dict() for row in rows],
    }
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "conciliacao.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (directory / "conciliacao.csv").open("w", encoding="utf-8-sig", newline="") as target:
        target.write(_csv_line(HEADER))
        target.writelines(map(csv_row, rows))
    (directory / "index.html").write_text(
        render(rows, days, cents), encoding="utf-8", newline="\n"
    )
