"""Sharp event-probability bounds for two uniform empirical marginals."""

from collections import deque
from itertools import pairwise
from math import lcm


def _flow(residual, source, sink):
    """Push integer flows on successive level graphs and return the final source side."""
    total = 0
    while True:
        level = [-1] * len(residual)
        level[source] = 0
        queue = deque([source])
        while queue:
            u = queue.popleft()
            for v, capacity in residual[u].items():
                if capacity and level[v] == -1:
                    level[v] = level[u] + 1
                    queue.append(v)
        if level[sink] == -1:
            return total, {i for i, d in enumerate(level) if d >= 0}

        # Reverse edges added by this phase go down a level. A saturated
        # edge or an exhausted branch stays unusable until the next BFS.
        choices = [
            [v for v, cap in row.items() if cap and level[v] == level[u] + 1]
            for u, row in enumerate(residual)
        ]
        path = [source]
        while path:
            u = path[-1]
            if u == sink:
                amount = min(residual[i][j] for i, j in pairwise(path))
                for i, j in pairwise(path):
                    residual[i][j] -= amount
                    residual[j][i] += amount
                total += amount
                path = [source]
            elif not choices[u]:
                path.pop()
                if path:
                    choices[path[-1]].pop()
            elif residual[u][choices[u][-1]]:
                path.append(choices[u][-1])
            else:
                choices[u].pop()


def _maximize(matrix, units, target):
    m, n = len(matrix), len(matrix[0])
    supply, demand = units // m, units // n
    source, sink = m + n, m + n + 1
    residual = [{} for _ in range(sink + 1)]

    def edge(u, v, capacity):
        residual[u][v] = capacity
        residual[v][u] = 0

    for i, row in enumerate(matrix):
        edge(source, i, supply)
        for j, qualifies in enumerate(row):
            if qualifies == target:
                # No minimum cut can cross a cell edge. Cutting all rows costs units.
                edge(i, m + j, units + 1)
    for j in range(n):
        edge(m + j, sink, demand)

    value, side = _flow(residual, source, sink)
    a = sum(i in side for i in range(m))
    b = sum(m + j in side for j in range(n))
    if any(
        i in side and m + j not in side and hit == target
        for i, row in enumerate(matrix)
        for j, hit in enumerate(row)
    ):
        raise RuntimeError("cell crosses the minimum cut")
    if value != (m - a) * supply + b * demand:
        raise RuntimeError("flow differs from cut capacity")

    # Reverse residual capacities hold the transported mass. Complete the
    # partial assignment arbitrarily, checking that its objective stays fixed.
    table = [[residual[m + j].get(i, 0) for j in range(n)] for i in range(m)]
    left = [residual[source][i] for i in range(m)]
    right = [residual[m + j][sink] for j in range(n)]
    if (
        sum(left) != units - value
        or sum(right) != units - value
        or any(sum(row) + left[i] != supply for i, row in enumerate(table))
        or any(sum(col) + right[j] != demand for j, col in enumerate(zip(*table)))
    ):
        raise RuntimeError("unbalanced flow")
    for i, row in enumerate(table):
        for j in range(n):
            if left[i] == 0:
                break
            added = min(left[i], right[j])
            row[j] += added
            left[i] -= added
            right[j] -= added
    if (
        any(x < 0 for row in table for x in row)
        or any(sum(row) != supply for row in table)
        or any(sum(col) != demand for col in zip(*table))
        or sum(table[i][j] for i in range(m) for j in range(n) if matrix[i][j] == target) != value
    ):
        raise RuntimeError("transport witness failed")
    return value, [a, b]


def solve(matrix: list[list[bool]]) -> dict:
    """Bound the mass on True cells, in units of 1/lcm(rows, columns).

    Each row and column has equal mass within its own margin. The two cuts
    report reachable row and column counts for True and False, respectively.
    Dividing each integral transport witness by units attains the corresponding
    endpoint. The cut bounds also hold for fractional transports.
    """
    if (
        type(matrix) is not list
        or not matrix
        or any(type(row) is not list or not row for row in matrix)
        or any(len(row) != len(matrix[0]) for row in matrix)
        or any(type(x) is not bool for row in matrix for x in row)
    ):
        raise ValueError("expected a nonempty rectangular list of lists of booleans")
    units = lcm(len(matrix), len(matrix[0]))
    upper, max_cut = _maximize(matrix, units, True)
    misses, complement_cut = _maximize(matrix, units, False)
    return {
        "units": units,
        "lower": units - misses,
        "upper": upper,
        "edges": sum(map(sum, matrix)),
        "max_cut": max_cut,
        "complement_cut": complement_cut,
    }
