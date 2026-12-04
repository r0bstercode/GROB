"""Zeichnet das Programmsymbol von GROB (S19) und schreibt handel\\grob.ico. Aufruf im Projektordner:

    python bau\\zeichne_symbol.py            schreibt handel\\grob.ico (und bau\\grob-symbol-256.png zum Ansehen)
    python bau\\zeichne_symbol.py --pruefe   prueft nur, ob handel\\grob.ico zu diesem Skript passt (Rueckgabe 1, wenn nicht)

Warum ein eigenes Bild: Bis 03.12.2026 war das Symbol das Muenzbild 237618 aus den Spieldaten. Das ist nur 16 x 16 Punkte gross;
die Taskleiste braucht 24 bis 48 Punkte (je nach Skalierung) und hat es hochgerechnet, darum sah es grob aus. Ausserdem gehoert
Bildmaterial aus dem Spiel nicht in ein Paket, das wir weitergeben.

Das Bild ist selbst gezeichnet, nur mit der Standardbibliothek (keine Bildbibliothek): eine Goldmuenze mit einem "G". Jede Groesse
wird einzeln aus der Form gerechnet (nicht verkleinert), mit Kantenglaettung durch mehrere Proben je Punkt; die kleinen Groessen
(16 bis 24) haben einen dickeren Buchstaben und keinen Innenring, damit sie scharf bleiben. Das Ergebnis ist bei jedem Lauf
Byte fuer Byte gleich (ein Test prueft das).

Die .ico enthaelt 16, 20, 24, 32, 40, 48, 64 und 256 Punkte: 16/20/24/32 fuer Infobereich und kleine Fenstersymbole bei 100 bis
200 % Skalierung, 24 bis 48 fuer die Taskleiste, 64 und 256 fuer Verknuepfungen und den Explorer. Bis 64 als Bitmap (BMP mit
Alphakanal), 256 als PNG, so wie Windows es selbst macht.
"""

import math
import struct
import sys
import zlib
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent
ZIEL = PROJEKT / "handel" / "grob.ico"
VORSCHAU = PROJEKT / "bau" / "grob-symbol-256.png"
GROESSEN = (16, 20, 24, 32, 40, 48, 64, 256)

# Farben (R, G, B)
RAND_DUNKEL = (122, 86, 22)
RAND_HELL = (214, 168, 64)
FLAECHE_HELL = (250, 222, 140)
FLAECHE_DUNKEL = (206, 150, 48)
RING = (150, 106, 30)
SCHRIFT = (84, 52, 10)
GLANZ = (255, 246, 210)


def _mische(a, b, t):
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _masse(n):
    """Formmasse je Groesse (in Einheiten des Radius 1). Kleine Groessen: dicker Buchstabe, kein Innenring."""
    klein = n <= 24
    return dict(
        muenze=0.97 if n <= 20 else 0.95,            # Aussenrand der Muenze
        rand=0.80 if klein else 0.82,                # Innenkante des Randes
        ring=None if klein else (0.735, 0.755),      # duenner Innenring
        g_aussen=0.60 if klein else 0.54,
        g_innen=0.25 if klein else 0.29,
        luecke=(8.0, 52.0),                          # offene Stelle des G (Grad, mathematisch, oben rechts)
        balken_oben=0.06 if klein else 0.05,
        balken_unten=-0.16 if klein else -0.11,
        balken_links=0.02 if klein else 0.04,
        glanz=not klein,
    )


def _farbe(x, y, m):
    """Farbe (r, g, b, a) an einem Punkt; x nach rechts, y nach oben, Mitte 0, Radius 1."""
    r = math.hypot(x, y)
    if r > m["muenze"]:
        return None
    # Rand: Verlauf von oben links (hell) nach unten rechts (dunkel)
    licht = (-x + y) * 0.5 / 1.0 + 0.5            # 1 oben links, 0 unten rechts
    if r > m["rand"]:
        farbe = _mische(RAND_DUNKEL, RAND_HELL, licht)
    else:
        farbe = _mische(FLAECHE_DUNKEL, FLAECHE_HELL, licht * 0.9 + 0.1 - r * 0.15)
        if m["ring"] and m["ring"][0] < r < m["ring"][1]:
            farbe = RING
        if m["glanz"]:
            # schwacher Glanzbogen oben links auf der Flaeche
            g = math.hypot(x + 0.25, y - 0.32)
            if g < 0.42:
                farbe = _mische(farbe, GLANZ, (0.42 - g) / 0.42 * 0.35)
        if _im_g(x, y, m):
            farbe = SCHRIFT
    return farbe


def _im_g(x, y, m):
    r = math.hypot(x, y)
    if m["g_innen"] <= r <= m["g_aussen"]:
        winkel = math.degrees(math.atan2(y, x))
        if not (m["luecke"][0] < winkel < m["luecke"][1]):
            return True
    # Querbalken von der Mitte nach rechts bis an den Aussenrand des Bogens
    if m["balken_links"] <= x <= m["g_aussen"] and m["balken_unten"] <= y <= m["balken_oben"] and r <= m["g_aussen"]:
        return True
    return False


def bild(n):
    """Das Bild in n x n Punkten als RGBA-Bytes (Zeile fuer Zeile von oben), kantengeglaettet."""
    m = _masse(n)
    proben = 4 if n <= 64 else 3
    aus = bytearray()
    for py in range(n):
        for px in range(n):
            r = g = b = a = 0.0
            for sy in range(proben):
                for sx in range(proben):
                    x = ((px + (sx + 0.5) / proben) / n) * 2 - 1
                    y = 1 - ((py + (sy + 0.5) / proben) / n) * 2
                    f = _farbe(x, y, m)
                    if f is not None:
                        r += f[0]
                        g += f[1]
                        b += f[2]
                        a += 1
            if a:
                aus += bytes((int(r / a + 0.5), int(g / a + 0.5), int(b / a + 0.5), int(a * 255 / (proben * proben) + 0.5)))
            else:
                aus += b"\0\0\0\0"
    return bytes(aus)


def png(n, rgba):
    def stueck(art, daten):
        return struct.pack(">I", len(daten)) + art + daten + struct.pack(">I", zlib.crc32(art + daten) & 0xFFFFFFFF)
    roh = b"".join(b"\0" + rgba[z * n * 4:(z + 1) * n * 4] for z in range(n))
    return (b"\x89PNG\r\n\x1a\n" + stueck(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
            + stueck(b"IDAT", zlib.compress(roh, 9)) + stueck(b"IEND", b""))


def dib(n, rgba):
    """Ein Bild als Bitmap fuer die .ico: BITMAPINFOHEADER (Hoehe doppelt), BGRA von unten nach oben, dann die UND-Maske."""
    kopf = struct.pack("<IiiHHIIiiII", 40, n, 2 * n, 1, 32, 0, 0, 0, 0, 0, 0)
    punkte = bytearray()
    for z in range(n - 1, -1, -1):
        for s in range(n):
            i = (z * n + s) * 4
            punkte += bytes((rgba[i + 2], rgba[i + 1], rgba[i], rgba[i + 3]))
    breite = ((n + 31) // 32) * 4
    maske = bytearray()
    for z in range(n - 1, -1, -1):
        zeile = bytearray(breite)
        for s in range(n):
            if rgba[(z * n + s) * 4 + 3] == 0:
                zeile[s // 8] |= 0x80 >> (s % 8)
        maske += zeile
    return kopf + bytes(punkte) + bytes(maske)


def ico(bilder):
    """bilder: {n: rgba}. Bis 64 Punkte als Bitmap, darueber als PNG."""
    teile = [(n, png(n, bilder[n]) if n > 64 else dib(n, bilder[n])) for n in sorted(bilder)]
    kopf = struct.pack("<HHH", 0, 1, len(teile))
    lage = 6 + 16 * len(teile)
    eintraege, daten = b"", b""
    for n, d in teile:
        eintraege += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(d), lage + len(daten))
        daten += d
    return kopf + eintraege + daten


def baue():
    """(ico-Bytes, png-256-Bytes)"""
    bilder = {n: bild(n) for n in GROESSEN}
    return ico(bilder), png(256, bilder[256])


def main(args):
    daten, vorschau = baue()
    if "--pruefe" in args:
        gleich = ZIEL.is_file() and ZIEL.read_bytes() == daten
        print("handel\\grob.ico passt zum Skript." if gleich else "handel\\grob.ico passt NICHT zum Skript; bitte neu zeichnen.")
        return 0 if gleich else 1
    ZIEL.write_bytes(daten)
    VORSCHAU.write_bytes(vorschau)
    print("Geschrieben: %s (%d Bytes, Groessen %s)" % (ZIEL, len(daten), ", ".join(map(str, GROESSEN))))
    print("Vorschau:    %s" % VORSCHAU)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
