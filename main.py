"""Fast 9x9 Sudoku batch solver for the make.fun 64-Grid Sudoku Sprint.

Reads one batch from /input/<id>.in (first line N, then N lines of 81 digits,
0 = blank) and writes the N solutions to /output/<id>.out (81 digits per line).

Solver: bitmask constraint propagation (naked singles via a work queue +
hidden singles over only the units changed since the last scan) with MRV
backtracking. Plain Python 3.13 stdlib, no imports beyond os/sys, so startup
is minimal and CPU time stays low.
"""

import os
import sys

ALL = 0x1FF
BIT = (1, 2, 4, 8, 16, 32, 64, 128, 256)
BIT_TO_DIGIT = {1: 1, 2: 2, 4: 3, 8: 4, 16: 5, 32: 6, 64: 7, 128: 8, 256: 9}


def _build_tables():
    peers = []
    cell_units = []
    for r in range(9):
        for c in range(9):
            s = set()
            for k in range(9):
                s.add(r * 9 + k)
                s.add(k * 9 + c)
            br, bc = (r // 3) * 3, (c // 3) * 3
            for dr in range(3):
                for dc in range(3):
                    s.add((br + dr) * 9 + (bc + dc))
            s.discard(r * 9 + c)
            peers.append(tuple(s))
            cell_units.append((r, 9 + c, 18 + (r // 3) * 3 + (c // 3)))
    units = []
    for r in range(9):
        units.append(tuple(r * 9 + c for c in range(9)))
    for c in range(9):
        units.append(tuple(r * 9 + c for r in range(9)))
    for br in range(0, 9, 3):
        for bc in range(0, 9, 3):
            units.append(tuple((br + dr) * 9 + (bc + dc)
                               for dr in range(3) for dc in range(3)))
    return tuple(peers), tuple(units), tuple(cell_units)


PEERS, UNITS, CELL_UNITS = _build_tables()


def _propagate(cand, vals, stack, dirty, dirty_list):
    """Drain the assignment queue, eliminating digits from peers.

    Returns False on contradiction, True otherwise. Assignments that become
    forced (a peer left with one candidate) are queued in `stack`. Every
    assigned cell marks its 3 units dirty for the hidden-singles scan.
    """
    peers = PEERS
    cell_units = CELL_UNITS
    bit_to_digit = BIT_TO_DIGIT
    while stack:
        i, d = stack.pop()
        v = vals[i]
        if v:
            if v != d:
                return False
            continue
        bit = BIT[d - 1]
        if not (cand[i] & bit):
            return False
        vals[i] = d
        cand[i] = bit
        for u in cell_units[i]:
            if not dirty[u]:
                dirty[u] = 1
                dirty_list.append(u)
        nbit = ALL ^ bit
        for p in peers[i]:
            if vals[p]:
                if vals[p] == d:
                    return False
                continue
            c = cand[p] & nbit
            if not c:
                return False
            if c != cand[p]:
                cand[p] = c
                if c & (c - 1) == 0:
                    stack.append((p, bit_to_digit[c]))
    return True


def _hidden_singles(cand, vals, stack, dirty, dirty_list):
    """Scan only dirty units for hidden singles; queue what it finds.

    For each unit, bits seen in exactly one cell's candidates are hidden
    singles; a missing digit seen in no cell's candidates is a contradiction.
    Returns False on contradiction.
    """
    units = UNITS
    bit_to_digit = BIT_TO_DIGIT
    while dirty_list:
        u = dirty_list.pop()
        dirty[u] = 0
        unit = units[u]
        placed = 0
        once = 0
        twice = 0
        for i in unit:
            v = vals[i]
            if v:
                placed |= BIT[v - 1]
            else:
                m = cand[i]
                twice |= once & m
                once |= m
        once &= ~twice
        missing = ALL ^ placed
        singles = once & missing
        if missing & ~(once | twice):
            return False
        while singles:
            bit = singles & -singles
            singles ^= bit
            for i in unit:
                if not vals[i] and (cand[i] & bit):
                    stack.append((i, bit_to_digit[bit]))
                    break
    return True


def _solve_state(cand, vals, stack, dirty, dirty_list):
    """Solve in place from a queue of pending assignments.

    Returns the solution as bytes, or None on contradiction.
    """
    while True:
        if not _propagate(cand, vals, stack, dirty, dirty_list):
            return None
        # Most-constrained empty cell; also detects a solved grid.
        best = -1
        best_n = 10
        empty = 0
        for i in range(81):
            if not vals[i]:
                empty += 1
                n = cand[i].bit_count()
                if n < best_n:
                    best_n = n
                    best = i
        if not empty:
            return bytes(v + 48 for v in vals)
        if best_n == 1:
            # Should have been queued by propagation; force it and continue.
            stack.append((best, BIT_TO_DIGIT[cand[best]]))
            continue
        if not _hidden_singles(cand, vals, stack, dirty, dirty_list):
            return None
        if not stack:
            break
    # Branch on the most-constrained cell.
    m = cand[best]
    while m:
        bit = m & -m
        m ^= bit
        c2 = cand[:]
        v2 = bytearray(vals)
        r = _solve_state(c2, v2, [(best, BIT_TO_DIGIT[bit])],
                         bytearray(dirty), dirty_list[:])
        if r is not None:
            return r
    return None


def solve_grid(line):
    """Solve one 81-digit puzzle line (bytes). Returns 81-digit bytes or None."""
    cand = [ALL] * 81
    vals = bytearray(81)
    stack = []
    for i in range(81):
        d = line[i] - 48
        if d:
            stack.append((i, d))
    return _solve_state(cand, vals, stack, bytearray(27), [])


def solve_batch(data):
    """data: bytes of the whole input file. Returns output bytes."""
    lines = data.split(b"\n")
    n = int(lines[0])
    out = []
    for k in range(n):
        line = lines[1 + k].strip()
        sol = solve_grid(line)
        if sol is None:
            # Every grid is guaranteed solvable; never emit a blank line.
            raise ValueError("no solution for grid %d" % (k + 1))
        out.append(sol)
    return b"\n".join(out) + b"\n"


def main():
    in_dir = "/input"
    out_dir = "/output"
    in_files = []
    if os.path.isdir(in_dir):
        in_files = [f for f in os.listdir(in_dir) if f.endswith(".in")]
    if in_files:
        name = in_files[0]
        case_id = name[:-3]
        with open(os.path.join(in_dir, name), "rb") as fh:
            data = fh.read()
        result = solve_batch(data)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, case_id + ".out"), "wb") as fh:
            fh.write(result)
        return 0
    # Local-testing fallback only: stdin in, stdout out (grading closes stdin).
    data = sys.stdin.buffer.read()
    sys.stdout.buffer.write(solve_batch(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
