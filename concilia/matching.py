"""Domain rules, separate from the combinatorial solver and the report."""

import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass

from .records import Entry, fold
from .solver import solve


@dataclass(frozen=True, slots=True)
class Cost:
    cents: int
    days: int
    same_ref: bool
    similarity: int

    @property
    def total(self):
        evidence = 0 if self.same_ref else 100 + (100 - self.similarity)
        return 100 * self.cents + 10 * self.days + evidence

    def as_dict(self):
        return {
            "custo": self.total,
            "dias": self.days,
            "referencia_comum": self.same_ref,
            "similaridade_pct": self.similarity,
        }


@dataclass(frozen=True, slots=True)
class Result:
    bank: Entry | None
    ledger: Entry | None
    cost: Cost | None
    tied: bool
    reasons: list[str]
    options: list[tuple[str, int]]

    @property
    def status(self):
        if self.cost is None:
            return "sem_par"
        return "revisar" if self.reasons else "sugerido"

    @property
    def delta(self):
        if self.bank and self.ledger:
            return self.bank.cents - self.ledger.cents
        return None

    def as_dict(self):
        return {
            "status": self.status,
            "extrato": self.bank.as_dict() if self.bank else None,
            "razao": self.ledger.as_dict() if self.ledger else None,
            "diferenca_centavos": self.delta,
            "criterios": self.cost.as_dict() if self.cost else None,
            "empate_global": self.tied,
            "motivos": self.reasons,
            "candidatos": [{"id": id_, "custo": cost} for id_, cost in self.options],
        }


def _words(text):
    return set(re.findall(r"[^\W_]+", fold(text)))


def _candidates(bank, ledger, days, cents):
    # Each bucket contains one calendar day and one sign.
    # Two binary searches bound the amount window inside the bucket.
    buckets = defaultdict(list)
    for j, line in enumerate(ledger):
        buckets[line.day.toordinal(), line.cents < 0].append((line.cents, j))
    for items in buckets.values():
        items.sort()
    tokens = [_words(line.description) for line in ledger]

    for i, line in enumerate(bank):
        words = _words(line.description)
        for diff in range(-days, days + 1):
            bucket = buckets.get((line.day.toordinal() + diff, line.cents < 0), ())
            lo = bisect_left(bucket, (line.cents - cents, -1))
            hi = bisect_right(bucket, (line.cents + cents, len(ledger)))
            for amount, j in bucket[lo:hi]:
                other = ledger[j]
                if (line.cents == 0) != (amount == 0):
                    continue
                has_both = bool(line.ref and other.ref)
                if has_both and line.ref.casefold() != other.ref.casefold():
                    continue
                similarity = 100 * len(words & tokens[j]) // max(1, len(words | tokens[j]))
                yield i, j, Cost(abs(line.cents - amount), abs(diff), has_both, similarity)


def _reasons(cost, tied, displaced):
    reasons = []
    if tied:
        reasons.append("Outro conjunto de pares tem a mesma cobertura e o mesmo custo total.")
    if displaced:
        reasons.append("O melhor conjunto global precisou de uma opção local mais cara.")
    if cost.cents:
        reasons.append("Os valores diferem dentro da tolerância.")
    if cost.days > 1:
        reasons.append("Há mais de um dia entre os lançamentos.")
    if not cost.same_ref and cost.similarity < 65:
        reasons.append("Sem referência comum e com pouca coincidência nas descrições.")
    return reasons


def _unpaired(options):
    if options:
        return ["Os candidatos disponíveis foram usados em outros pares."]
    return ["Nenhum candidato passou pelos filtros de data, valor, sinal e referência."]


def reconcile(bank: list[Entry], ledger: list[Entry], days=3, cents=0) -> list[Result]:
    if not (0 <= days <= 31 and 0 <= cents <= 100_000):
        raise ValueError("use de 0 a 31 dias e de 0 a 100000 centavos de tolerância")
    costs = {}
    bank_options, ledger_options = defaultdict(list), defaultdict(list)
    for i, j, cost in _candidates(bank, ledger, days, cents):
        if len(costs) >= 250_000:
            raise ValueError("mais de 250 mil candidatos, reduza as tolerâncias ou divida por conta")
        costs[i, j] = cost
        bank_options[i].append((ledger[j].id, cost.total))
        ledger_options[j].append((bank[i].id, cost.total))
    matched = {i: (j, tied) for i, j, tied in solve({k: v.total for k, v in costs.items()})}
    taken = {j for j, _ in matched.values()}
    rows = []
    for i, line in enumerate(bank):
        options = sorted(bank_options[i], key=lambda x: (x[1], x[0]))
        if i not in matched:
            rows.append(Result(line, None, None, False, _unpaired(options), options))
            continue
        j, tied = matched[i]
        cost = costs[i, j]
        reasons = _reasons(cost, tied, options[0][1] < cost.total)
        rows.append(Result(line, ledger[j], cost, tied, reasons, options))
    for j, line in enumerate(ledger):
        if j not in taken:
            options = sorted(ledger_options[j], key=lambda x: (x[1], x[0]))
            rows.append(Result(None, line, None, False, _unpaired(options), options))
    return rows
