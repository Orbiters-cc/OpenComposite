#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes the letters of the keyboard, assets/Roboto-40.sfn and assets/Roboto-40-texture.png, from assets/Roboto-Regular.ttf.

  scripts/keyboard_letters.py           writes both
  scripts/keyboard_letters.py --check   says whether both are what this script makes, and changes nothing

Needs Python and nothing else. The .sfn file is the part of SudoFont's format 1.1 that SudoFontMeta.cpp reads; SudoFont itself is not used.
SudoFontMeta copies every pixel that is not wholly transparent in full colour, so a pixel is either a letter's or it is not."""
import pathlib, struct, sys, zlib

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "assets"
FONT, META, PICTURE = ASSETS / "Roboto-Regular.ttf", ASSETS / "Roboto-40.sfn", ASSETS / "Roboto-40-texture.png"
LETTERS = [chr(c) for c in range(32, 127)] + ["£", "¬"]  # all that en_gb.kb has
EM, BASELINE, LINE = 40, 39, 61  # pixels; where the keyboard's drawing expects them
FINE = 8  # so many points each way are asked for one pixel


class Font:
    def __init__(self, data):
        self.d = data
        self.tables = {data[12 + 16 * i:16 + 16 * i]: struct.unpack_from(">I", data, 20 + 16 * i)[0] for i in range(self.at(">H", 4)[0])}
        head, self.long = self.tables[b"head"], None
        self.em, self.long = self.at(">H", head + 18)[0], self.at(">h", head + 50)[0]
        self.metrics = self.at(">H", self.tables[b"hhea"] + 34)[0]
        cmap = self.tables[b"cmap"]
        subtables = {self.at(">HH", cmap + 4 + 8 * i): cmap + self.at(">I", cmap + 8 + 8 * i)[0] for i in range(self.at(">H", cmap + 2)[0])}
        self.map = subtables[3, 1]
        assert self.at(">H", self.map)[0] == 4, "another kind of character table"

    def at(self, form, where):
        return struct.unpack_from(form, self.d, where)

    def glyph(self, letter):
        c, n = ord(letter), self.at(">H", self.map + 6)[0]  # (twice the number of segments)
        for i in range(0, n, 2):
            if c <= self.at(">H", self.map + 14 + i)[0]:
                first, delta = self.at(">H", self.map + 16 + n + i)[0], self.at(">H", self.map + 16 + 2 * n + i)[0]
                where = self.map + 16 + 3 * n + i
                away = self.at(">H", where)[0]
                g = 0 if c < first else c if not away else self.at(">H", where + away + 2 * (c - first))[0]
                if c >= first and (g or not away):
                    return (g + delta) & 0xffff
                break
        sys.exit(f"The font has no {letter!r}")

    def advance(self, g):
        return self.at(">H", self.tables[b"hmtx"] + 4 * min(g, self.metrics - 1))[0]

    def outline(self, g):
        """closed lines of points (x, y, on the curve?)"""
        loca = self.tables[b"loca"]
        a, b = self.at(">II", loca + 4 * g) if self.long else (2 * v for v in self.at(">HH", loca + 2 * g))
        if a == b:
            return []
        p = self.tables[b"glyf"] + a
        count = self.at(">h", p)[0]
        p += 10
        if count < 0:  # made of other glyphs
            out, more = [], True
            while more:
                flags, part = self.at(">HH", p)
                assert flags & 2 and not flags & 0xc8, "a part that is scaled"
                dx, dy = self.at(">hh" if flags & 1 else ">bb", p + 4)
                p += 8 if flags & 1 else 6
                out += [[(x + dx, y + dy, on) for x, y, on in line] for line in self.outline(part)]
                more = flags & 0x20
            return out
        ends = self.at(f">{count}H", p)
        p += 2 * count
        p += 2 + self.at(">H", p)[0]  # (the hints)
        flags = []
        while len(flags) <= ends[-1]:
            f = self.d[p]
            p += 1
            flags.append(f)
            if f & 8:
                flags += [f] * self.d[p]
                p += 1
        axes = []
        for short, same in ((2, 16), (4, 32)):
            v, values = 0, []
            for f in flags:
                if f & short:
                    v += self.d[p] if f & same else -self.d[p]
                    p += 1
                elif not f & same:
                    v += self.at(">h", p)[0]
                    p += 2
                values.append(v)
            axes.append(values)
        points = [(x, y, f & 1) for x, y, f in zip(*axes, flags)]
        return [points[a:b + 1] for a, b in zip([0] + [e + 1 for e in ends], ends)]


def straight(line):
    """the same closed line, of short straight ones"""
    full = []
    for (x, y, on), (nx, ny, non) in zip(line, line[1:] + line[:1]):
        full.append((x, y, on))
        if not on and not non:
            full.append(((x + nx) / 2, (y + ny) / 2, 1))
    first = next(i for i, p in enumerate(full) if p[2])
    full = full[first:] + full[:first + 1]
    out, i = [full[0][:2]], 1
    while i < len(full):
        (x, y, on), (ax, ay) = full[i], out[-1]
        if on:
            out.append((x, y))
            i += 1
        else:
            bx, by, _ = full[i + 1]
            for t in (k / 8 for k in range(1, 9)):
                out.append(((1 - t) ** 2 * ax + 2 * t * (1 - t) * x + t * t * bx, (1 - t) ** 2 * ay + 2 * t * (1 - t) * y + t * t * by))
            i += 2
    return out


def draw(font, g):
    """(pixels to the right, pixels down from the baseline, rows of 0 and 1)"""
    lines = [[(x * EM / font.em, -y * EM / font.em) for x, y in straight(l)] for l in font.outline(g)]
    if not lines:
        return 0, -BASELINE, []
    xs, ys = [x for l in lines for x, _ in l], [y for l in lines for _, y in l]
    left, right, top, bottom = int(min(xs) // 1), int(max(xs) // 1) + 1, int(min(ys) // 1), int(max(ys) // 1) + 1
    found = [[0] * (right - left) for _ in range(bottom - top)]
    for row in range((bottom - top) * FINE):
        y, cuts = top + (row + 0.5) / FINE, []
        for l in lines:
            for (ax, ay), (bx, by) in zip(l, l[1:]):
                if (ay <= y) != (by <= y):
                    cuts.append((ax + (y - ay) * (bx - ax) / (by - ay), 1 if by > ay else -1))
        cuts.sort()
        wound = 0
        for (x, turn), (nx, _) in zip(cuts, cuts[1:]):
            wound += turn
            if wound:
                for point in range(round((x - left) * FINE), round((nx - left) * FINE)):
                    found[row // FINE][point // FINE] += 1
    rows = [[int(2 * v >= FINE * FINE) for v in r] for r in found]
    while rows and not any(rows[0]):
        rows, top = rows[1:], top + 1
    while rows and not any(rows[-1]):
        rows = rows[:-1]
    while not any(r[0] for r in rows):
        rows, left = [r[1:] for r in rows], left + 1
    while not any(r[-1] for r in rows):
        rows = [r[:-1] for r in rows]
    return left, top, rows


def make():
    font = Font(FONT.read_bytes())
    glyphs = {c: (font.advance(font.glyph(c)), *draw(font, font.glyph(c))) for c in LETTERS}
    size = 256  # (as wide as it is high: SudoFontMeta counts on it)
    while True:
        places, x, y, high = {}, 0, 0, 0
        for c in sorted(LETTERS, key=lambda c: (-len(glyphs[c][3]), c)):
            w, h = len(glyphs[c][3][0]) if glyphs[c][3] else 0, len(glyphs[c][3])
            if x + w > size:
                x, y, high = 0, y + high, 0
            places[c] = x, y, w, h
            x, high = x + w, max(high, h)
        if y + high <= size:
            break
        size *= 2
    picture = [bytearray(size) for _ in range(size)]
    letters = struct.pack("<H", len(LETTERS))
    for c in LETTERS:
        advance, left, top, rows = glyphs[c]
        x, y, w, h = places[c]
        for i, r in enumerate(rows):
            picture[y + i][x:x + w] = bytes(255 * v for v in r)
        letters += struct.pack("<HHHHHhhh", ord(c), x, y, w, h, left, BASELINE + top, round(advance * EM / font.em))
    info = struct.pack("<HHH", LINE, size, size)
    meta = b"\x0bSudoFont1.1" + b"".join(struct.pack("<HI", i, len(s)) + s for i, s in ((0, info), (1, letters))) + struct.pack("<H", 999)
    return meta, size, b"".join(b"\0" + b"".join(b"\xff\xff\xff" + bytes([a]) for a in row) for row in picture)


def png(size, raw):
    def part(name, data): return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    note = b"Comment\0Letters of Roboto (Copyright 2015 Google Inc., Apache-2.0), made by scripts/keyboard_letters.py"
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + part(b"tEXt", note) + part(b"IDAT", zlib.compress(raw, 9)) + part(b"IEND", b"")


def pixels(data):
    """what png() packed; compared instead of the file, for another zlib may pack it otherwise"""
    out, p = b"", 8
    while p < len(data):
        n, name = struct.unpack_from(">I4s", data, p)
        out, p = out + (data[p + 8:p + 8 + n] if name == b"IDAT" else b""), p + 12 + n
    return zlib.decompress(out)


if __name__ == "__main__":
    meta, size, raw = make()
    if sys.argv[1:] == ["--check"]:
        if META.read_bytes() != meta or pixels(PICTURE.read_bytes()) != raw:
            sys.exit("The letters are NOT what this script makes from the font.")
        print(f"the letters are what the script makes from {FONT.name}")
    else:
        META.write_bytes(meta)
        PICTURE.write_bytes(png(size, raw))
        print(f"{len(LETTERS)} letters, {size}x{size}")
