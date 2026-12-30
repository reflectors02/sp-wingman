"""Small, offline QR encoder for the Windows pairing URL.

Fixed QR Model 2, version 5, level M, byte mode. The caller supplies the
four-module quiet zone. No URL is sent to an external renderer.
"""
from itertools import groupby

_SIDE = 37


def _mul(a, b):
    """Product in the QR Reed-Solomon field."""
    result = 0
    while b:
        if b & 1:
            result ^= a
        b >>= 1
        a <<= 1
        if a >= 256:
            a ^= 0x11D
    return result


def _parity(block):
    # Both level-M blocks have 43 data and 24 error-correction codewords.
    generator = [1]
    root = 1
    for _ in range(24):
        terms = [_mul(x, root) for x in generator]
        generator = [a ^ b for a, b in zip(generator + [0], [0] + terms)]
        root = _mul(root, 2)
    work = list(block) + [0] * 24
    for i in range(len(block)):
        factor = work[i]
        for j, coeff in enumerate(generator):
            work[i + j] ^= _mul(factor, coeff)
    return work[-24:]


def _payload(data):
    # 4-bit byte mode, 8-bit length, data, 4-bit terminator.
    value = (0x400 | len(data)) << (8 * len(data) + 4)
    value |= int.from_bytes(data, 'big') << 4
    padded = (value.to_bytes(len(data) + 2, 'big') + b'\xec\x11' * 43)[:86]
    a, b = padded[:43], padded[43:]
    words = [v for pair in zip(a + bytes(_parity(a)), b + bytes(_parity(b))) for v in pair]
    # The final seven remainder modules are masked like the data modules.
    return ''.join(format(x, '08b') for x in words) + '0000000'


def _functions(mask):
    n = _SIDE
    grid = [[None] * n for _ in range(n)]
    for i in range(n):
        grid[6][i] = grid[i][6] = int(i % 2 == 0)
    for cx, cy in [(3, 3), (n - 4, 3), (3, n - 4)]:
        for y in range(max(0, cy - 4), min(n, cy + 5)):
            for x in range(max(0, cx - 4), min(n, cx + 5)):
                grid[y][x] = int(max(abs(x - cx), abs(y - cy)) in (0, 1, 3))
    for y in range(28, 33):
        for x in range(28, 33):
            grid[y][x] = int(max(abs(x - 30), abs(y - 30)) != 1)

    # M is encoded by two zero bits, leaving the three mask bits.
    rem = mask << 10
    for shift in range(4, -1, -1):
        if rem & (1 << (shift + 10)):
            rem ^= 0x537 << shift
    fmt = ((mask << 10) | rem) ^ 0x5412
    first = [(8, y) for y in (0, 1, 2, 3, 4, 5, 7, 8)]
    first += [(x, 8) for x in (7, 5, 4, 3, 2, 1, 0)]
    second = [(n - i - 1, 8) for i in range(8)]
    second += [(8, y) for y in range(n - 7, n)]
    for copy in (first, second):
        for i, (x, y) in enumerate(copy):
            grid[y][x] = (fmt >> i) & 1
    grid[n - 8][8] = 1
    return grid


_MASKS = (
    lambda x, y: (x + y) % 2,
    lambda x, y: y % 2,
    lambda x, y: x % 3,
    lambda x, y: (x + y) % 3,
    lambda x, y: (x // 3 + y // 2) % 2,
    lambda x, y: (x * y) % 2 + (x * y) % 3,
    lambda x, y: ((x * y) % 2 + (x * y) % 3) % 2,
    lambda x, y: ((x + y) % 2 + (x * y) % 3) % 2,
)


def _render(bits, mask):
    grid = _functions(mask)
    test = _MASKS[mask]
    i = 0
    for pair, right in enumerate(range(_SIDE - 1, 0, -2)):
        if right <= 6:
            right -= 1  # timing column
        for row in range(_SIDE):
            y = row if pair % 2 else _SIDE - 1 - row
            for x in (right, right - 1):
                if grid[y][x] is None:
                    grid[y][x] = int(bits[i]) ^ (test(x, y) == 0)
                    i += 1
    assert i == len(bits)
    return [''.join(map(str, row)) for row in grid]


def _penalty(grid):
    # Prefer short runs, few solid squares, few finder lookalikes and
    # roughly equal numbers of dark and light modules.
    area = _SIDE * _SIDE
    dark = sum(row.count('1') for row in grid)
    score = 10 * (abs(20 * dark - 10 * area) // area)
    for line in grid + [''.join(col) for col in zip(*grid)]:
        for _, run in groupby(line):
            length = len(list(run))
            if length >= 5:
                score += length - 2
        score += 40 * (line.count('00001011101') + line.count('10111010000'))
    for a, b in zip(grid, grid[1:]):
        score += 3 * sum(a[i] == a[i-1] == b[i] == b[i-1] for i in range(1, _SIDE))
    return score


def matrix(url: str) -> list[str]:
    """Return a 37 x 37 matrix as strings of 0 (white) and 1 (dark)."""
    data = url.encode('ascii')
    if not 1 <= len(data) <= 84:
        raise ValueError('The pairing URL must contain 1 to 84 ASCII bytes.')
    bits = _payload(data)
    return min((_render(bits, m) for m in range(8)), key=_penalty)
