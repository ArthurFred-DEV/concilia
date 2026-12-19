"""Maximum-cardinality min-cost assignment and a certificate of tied pairs."""

from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush
from math import inf


@dataclass(slots=True)
class Arc:
    to: int
    reverse: int
    cost: int
    available: bool


def _connect(graph, u, v, cost):
    forward = Arc(v, len(graph[v]), cost, True)
    reverse = Arc(u, len(graph[u]), -cost, False)
    graph[u].append(forward)
    graph[v].append(reverse)
    return forward


def _augment(graph, potential, source, sink):
    """Find the cheapest residual alternating path using nonnegative reduced costs."""
    dist = [inf] * len(graph)
    pred = [None] * len(graph)
    dist[source] = 0
    queue = [(0, source)]
    while queue:
        d, u = heappop(queue)
        if d != dist[u]:
            continue
        for arc in graph[u]:
            if not arc.available:
                continue
            v = arc.to
            alt = d + arc.cost + potential[u] - potential[v]
            if alt < dist[v]:
                dist[v] = alt
                pred[v] = (u, arc)
                heappush(queue, (alt, v))
    if dist[sink] == inf:
        return False
    # Clamping every label also preserves feasibility on unreachable vertices.
    for u, d in enumerate(dist):
        potential[u] += min(d, dist[sink])
    v = sink
    while v != source:
        u, arc = pred[v]
        arc.available = False
        graph[v][arc.reverse].available = True
        v = u
    return True


def _zero_components(graph, potential):
    """Iterative Kosaraju over zero reduced-cost residual arcs, including terminals."""
    adj = [[] for _ in graph]
    rev = [[] for _ in graph]
    for u, arcs in enumerate(graph):
        for arc in arcs:
            v = arc.to
            if arc.available and arc.cost + potential[u] == potential[v]:
                adj[u].append(v)
                rev[v].append(u)

    seen, order = set(), []
    for start in range(len(graph)):
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(adj[start]))]
        while stack:
            u, neighbors = stack[-1]
            v = next(neighbors, None)
            if v is None:
                order.append(u)
                stack.pop()
            elif v not in seen:
                seen.add(v)
                stack.append((v, iter(adj[v])))

    label = {}
    for start in reversed(order):
        if start in label:
            continue
        label[start] = start
        pending = [start]
        while pending:
            for v in rev[pending.pop()]:
                if v not in label:
                    label[v] = start
                    pending.append(v)
    return label


def _solve_block(left, right, edges):
    # All arcs have capacity 1. Source and sink enforce one use per transaction.
    source, sink = 0, len(left) + len(right) + 1
    graph = [[] for _ in range(sink + 1)]
    a = {i: pos for pos, i in enumerate(sorted(left), 1)}
    b = {j: pos for pos, j in enumerate(sorted(right), 1 + len(left))}
    for u in a.values():
        _connect(graph, source, u, 0)
    for v in b.values():
        _connect(graph, v, sink, 0)
    choices = {(i, j): _connect(graph, a[i], b[j], cost) for i, j, cost in edges}
    potential = [0] * len(graph)
    while _augment(graph, potential, source, sink):
        pass

    # Two optima differ by residual cycles of total cost zero. A selected pair
    # can be removed iff its reverse arc lies on one of these cycles.
    label = _zero_components(graph, potential)
    for (i, j), arc in choices.items():
        if not arc.available:
            u, v = a[i], b[j]
            tied = potential[v] - potential[u] == arc.cost and label[u] == label[v]
            yield i, j, tied


def solve(costs: dict[tuple[int, int], int]):
    """Yield (left index, right index, removable in another optimal solution)."""
    by_left, by_right = defaultdict(list), defaultdict(list)
    for (i, j), cost in costs.items():
        if cost < 0:
            raise ValueError("cost must be nonnegative")
        by_left[i].append(j)
        by_right[j].append(i)
    seen = set()
    for start in by_left:
        if start in seen:
            continue
        left, right, pending, edges = {start}, set(), [start], []
        while pending:
            i = pending.pop()
            for j in by_left[i]:
                edges.append((i, j, costs[i, j]))
                if j in right:
                    continue
                right.add(j)
                for other in by_right[j]:
                    if other not in left:
                        left.add(other)
                        pending.append(other)
        seen.update(left)
        if len(edges) == 1:
            yield edges[0][0], edges[0][1], False
        else:
            yield from _solve_block(left, right, edges)
