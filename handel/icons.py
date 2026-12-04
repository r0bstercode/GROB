"""Item-Icons aus den lokalen Spieldaten (Plan, Gestaltung G0). Nur lesend, nur Standardbibliothek, kein Netz.

Die Spieldaten sind ein CASC-Archiv im Ordner Data des Spiels. Der Weg zu einem Bild:
.build.info -> Build-Konfiguration -> Encoding- und Root-Tabelle -> Dateinummer -> BLTE-Block -> BLP -> PNG.
Die PNG liegen danach in daten/icons/<Nummer>.png; der Webserver liefert sie selbst aus. Was lokal fehlt (der Client hat es
noch nicht geladen), steht in daten/icons/fehlt.json und wird nach einem Client-Update erneut versucht.
Der Leser ist am Build 71139 geprueft. Aendert sich das Format, schlaegt er mit einer Meldung fehl, und die Seiten zeigen Platzhalter.
Verschluesselte Bloecke werden nicht unterstuetzt.
"""

import array
import json
import os
import struct
import zlib

from . import schranke

WOW = ""       # Wurzel der Installation (der Ordner ueber _forever_); setzt lies()
DATA = ""


def build_info(produkt=None):
    zeilen = open(os.path.join(WOW, ".build.info"), encoding="utf8").read().splitlines()
    kopf = [k.split("!")[0] for k in zeilen[0].split("|")]
    aus = []
    for z in zeilen[1:]:
        if z.strip():
            aus.append(dict(zip(kopf, z.split("|"))))
    return aus


def client_version(konfig):
    """Die Version des Spielclients laut .build.info (Produkt wowf, sonst der erste aktive Eintrag), etwa '1.15.x.71139'. None, wenn unlesbar."""
    try:
        with open(os.path.join(str(konfig.wow.parent), ".build.info"), encoding="utf8") as f:
            zeilen = f.read().splitlines()
    except OSError:
        return None
    kopf = [k.split("!")[0] for k in zeilen[0].split("|")] if zeilen else []
    aktiv = [z for z in (dict(zip(kopf, x.split("|"))) for x in zeilen[1:] if x.strip()) if z.get("Active", "1") == "1"]
    eigene = [z for z in aktiv if z.get("Product") == "wowf"] or aktiv
    return (eigene[0].get("Version") or eigene[0].get("Build Key")) if eigene else None


def config(schluessel):
    pfad = os.path.join(DATA, "config", schluessel[:2], schluessel[2:4], schluessel)
    d = {}
    for z in open(pfad, encoding="utf8"):
        if "=" in z and not z.startswith("#"):
            k, v = z.split("=", 1)
            d[k.strip()] = v.strip().split()
    return d


class Index:
    def __init__(self):
        self.e = {}
        ordner = os.path.join(DATA, "data")
        neueste = {}
        for n in os.listdir(ordner):
            if n.endswith(".idx"):
                eimer = n[:2]
                if eimer not in neueste or n > neueste[eimer]:
                    neueste[eimer] = n
        for n in neueste.values():
            b = open(os.path.join(ordner, n), "rb").read()
            hlen = struct.unpack_from("<I", b, 0)[0]
            ver, eimer, extra, sb, ob, kb, ab = struct.unpack_from("<HBBBBBB", b, 8)
            assert (sb, ob, kb) == (4, 5, 9), (sb, ob, kb)
            pos = (8 + hlen + 0x0F) & ~0x0F
            groesse = struct.unpack_from("<I", b, pos)[0]
            pos += 8
            for i in range(pos, pos + groesse, 18):
                key = b[i:i + 9]
                hoch = b[i + 9]
                tief = struct.unpack_from(">I", b, i + 10)[0]
                archiv = (hoch << 2) | (tief >> 30)
                offset = tief & 0x3FFFFFFF
                size = struct.unpack_from("<I", b, i + 14)[0]
                if key not in self.e:
                    self.e[key] = (archiv, offset, size)

    def lies(self, ekey):
        archiv, offset, size = self.e[ekey[:9]]
        with open(os.path.join(DATA, "data", "data.%03d" % archiv), "rb") as f:
            f.seek(offset)
            roh = f.read(size)
        return blte(roh[30:])


def blte(b):
    assert b[:4] == b"BLTE", b[:4]
    hsize = struct.unpack_from(">I", b, 4)[0]
    teile = []
    if hsize == 0:
        teile.append((len(b) - 8, 8))
    else:
        n = struct.unpack_from(">I", b, 8)[0] & 0xFFFFFF
        pos = hsize
        for i in range(n):
            c, _ = struct.unpack_from(">II", b, 12 + i * 24)
            teile.append((c, pos))
            pos += c
    aus = []
    for c, pos in teile:
        art = b[pos:pos + 1]
        if art == b"N":
            aus.append(b[pos + 1:pos + c])
        elif art == b"Z":
            aus.append(zlib.decompress(b[pos + 1:pos + c]))
        elif art == b"E":
            raise ValueError("verschluesselter Block")
        else:
            raise ValueError("unbekannter Block %r" % art)
    return b"".join(aus)


def encoding_tabelle(b, gesucht=None):
    assert b[:2] == b"EN"
    ver, cs, es, cpk, epk, cpn, epn, _, espec = struct.unpack_from(">BBBHHIIBI", b, 2)
    pos = 22 + espec + cpn * (cs + 16)
    seite = cpk * 1024
    d = {}
    for s in range(cpn):
        p = pos + s * seite
        ende = p + seite
        while p < ende:
            n = b[p]
            if n == 0:
                break
            ck = b[p + 6:p + 6 + cs]
            d[ck] = b[p + 6 + cs:p + 6 + cs + es]
            p += 6 + cs + es * n
    return d


def root_tabelle(b, gesucht):
    """fid -> Liste (locale, ckey) fuer die gesuchten Nummern."""
    assert b[:4] == b"TSFM", b[:4]
    a, c = struct.unpack_from("<II", b, 4)
    if a < 1000:          # neuer Kopf: Kopfgroesse, Fassung, gesamt, benannt, Fuellung
        pos, fassung = a, c
        if a == 0x18 or a == 24:
            pos = 24
    else:
        pos, fassung = 12, 0
    aus = {}
    bloecke = 0
    while pos < len(b):
        if fassung >= 2:
            n, locale, u1, u2, u3 = struct.unpack_from("<IIIIB", b, pos)
            pos += 17
            flags = u1 | u2 | (u3 << 17)
        else:
            n, flags, locale = struct.unpack_from("<III", b, pos)
            pos += 12
        deltas = array.array("i")
        deltas.frombytes(b[pos:pos + 4 * n])
        pos += 4 * n
        ck0 = pos
        pos += 16 * n
        if not flags & 0x10000000:
            pos += 8 * n
        fid = -1
        for i in range(n):
            fid += deltas[i] + 1
            if fid in gesucht:
                aus.setdefault(fid, []).append((locale, flags, b[ck0 + 16 * i:ck0 + 16 * i + 16]))
        bloecke += 1
    return aus


def farbe565(c):
    r, g, bl = (c >> 11) & 31, (c >> 5) & 63, c & 31
    return (r * 255 // 31, g * 255 // 63, bl * 255 // 31)


def dxt(daten, w, h, art):
    px = bytearray(w * h * 4)
    pos = 0
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            alpha = [255] * 16
            if art == 3:
                a = int.from_bytes(daten[pos:pos + 8], "little")
                alpha = [((a >> (4 * i)) & 15) * 17 for i in range(16)]
                pos += 8
            elif art == 5:
                a0, a1 = daten[pos], daten[pos + 1]
                bits = int.from_bytes(daten[pos + 2:pos + 8], "little")
                if a0 > a1:
                    t = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
                else:
                    t = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
                alpha = [t[(bits >> (3 * i)) & 7] for i in range(16)]
                pos += 8
            c0, c1, bits = struct.unpack_from("<HHI", daten, pos)
            pos += 8
            f0, f1 = farbe565(c0), farbe565(c1)
            if c0 > c1 or art != 1:
                t = [f0 + (255,), f1 + (255,), tuple((2 * x + y) // 3 for x, y in zip(f0, f1)) + (255,), tuple((x + 2 * y) // 3 for x, y in zip(f0, f1)) + (255,)]
            else:
                t = [f0 + (255,), f1 + (255,), tuple((x + y) // 2 for x, y in zip(f0, f1)) + (255,), (0, 0, 0, 0)]
            for i in range(16):
                x, y = bx + i % 4, by + i // 4
                if x < w and y < h:
                    r, g, bl, a = t[(bits >> (2 * i)) & 3]
                    if art != 1:
                        a = alpha[i]
                    o = (y * w + x) * 4
                    px[o:o + 4] = bytes((r, g, bl, a))
    return px


def blp(b):
    assert b[:4] == b"BLP2", b[:4]
    typ, komp, atiefe, aart, mips, w, h = struct.unpack_from("<IBBBBII", b, 4)
    off = struct.unpack_from("<I", b, 20)[0]
    gr = struct.unpack_from("<I", b, 84)[0]
    d = b[off:off + gr]
    if komp == 2:
        px = dxt(d, w, h, {0: 1, 1: 3, 7: 5}.get(aart, 1))
    elif komp == 3:
        px = bytearray(w * h * 4)
        for i in range(w * h):
            px[4 * i:4 * i + 4] = bytes((d[4 * i + 2], d[4 * i + 1], d[4 * i], d[4 * i + 3]))
    elif komp == 1:
        pal = b[148:148 + 1024]
        px = bytearray(w * h * 4)
        for i in range(w * h):
            j = d[i] * 4
            a = 255
            if atiefe == 8:
                a = d[w * h + i]
            px[4 * i:4 * i + 4] = bytes((pal[j + 2], pal[j + 1], pal[j], a))
    else:
        raise ValueError("BLP-Art %d" % komp)
    return w, h, px, (komp, atiefe, aart)


def png(w, h, px):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    roh = b"".join(b"\0" + bytes(px[y * w * 4:(y + 1) * w * 4]) for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(roh, 9)) + chunk(b"IEND", b"")


def vorhanden(konfig):
    """Die Nummern, zu denen schon ein Bild in daten/icons liegt."""
    ordner = konfig.daten / "icons"
    if not ordner.is_dir():
        return set()
    return {int(p.stem) for p in ordner.glob("*.png") if p.stem.isdigit()}


def lies(konfig, nummern):
    """Liest die Bilder zu den Icon-Nummern, die noch fehlen, und legt sie als PNG ab. Gibt dict(neu, fehlt, build) zurueck.

    Loest eine Ausnahme aus, wenn die Spieldaten nicht lesbar sind; der Aufrufer protokolliert das, die Seiten zeigen Platzhalter.
    """
    global WOW, DATA
    ordner = konfig.daten / "icons"
    merker = ordner / "fehlt.json"
    try:
        fehlt = json.loads(merker.read_text(encoding="utf8"))
    except (OSError, ValueError):
        fehlt = {}
    WOW = str(konfig.wow.parent)
    DATA = os.path.join(WOW, "Data")
    aktiv = [z for z in build_info() if z.get("Active", "1") == "1"]
    eigene = [z for z in aktiv if z.get("Product") == "wowf"] or aktiv
    bi = eigene[0]
    build = bi.get("Version") or bi.get("Build Key")
    offen = sorted(set(int(n) for n in nummern if n) - vorhanden(konfig) - {int(n) for n, b in fehlt.items() if b == build})
    if not offen:
        return dict(neu=0, fehlt=len(fehlt), build=build)
    bc = config(bi["Build Key"])
    idx = Index()
    enc = encoding_tabelle(idx.lies(bytes.fromhex(bc["encoding"][1])))
    funde = root_tabelle(idx.lies(enc[bytes.fromhex(bc["root"][0])]), set(offen))
    schranke.ordner(ordner)
    neu = 0
    for n in offen:
        try:
            ek = enc[funde[n][0][2]]
            if ek[:9] not in idx.e:
                raise KeyError("nicht lokal vorhanden")
            w, h, px, _ = blp(idx.lies(ek))
            schranke.schreibe_bytes(ordner / ("%d.png" % n), png(w, h, px))
            fehlt.pop(str(n), None)
            neu += 1
        except Exception:
            fehlt[str(n)] = build
    schranke.schreibe_bytes(merker, json.dumps(fehlt, sort_keys=True).encode("utf8"))
    return dict(neu=neu, fehlt=len(fehlt), build=build)


# Feste Symbole der Oberflaeche: Muenzen und Berufe. Die Nummern sind Bilddateien des Clients; am 30.11.2026 aus den lokalen
# Spieldaten gelesen und einzeln angesehen (Gold, Silber, Kupfer; je Beruf das Bild aus dem Berufsfenster).
MUENZEN = {"g": 237618, "s": 237620, "c": 237617}
BERUFE = {"alchemy": 136240, "blacksmithing": 136241, "engineering": 136243, "enchanting": 136244, "fishing": 136245, "herbalism": 136246,
          "leatherworking": 136247, "mining": 136248, "tailoring": 136249, "cooking": 133971, "first-aid": 135966, "skinning": 134366}
# Aktionen und Taetigkeiten: Bilder des Clients, am 30.11.2026 aus einer Auswahl angesehen und zugeordnet (Muenzhaufen = kaufen,
# Schuldschein = am AH einstellen, Beutel = zum Haendler, Lupe = pruefen, Schluessel = behalten, Spitzhacke = farmen,
# Zahnrad = verarbeiten, Truhe = Dungeon, Zielmarke = Raid).
SYMBOLE = {"kaufen": 133784, "einstellen": 134327, "haendler": 133639, "pruefen": 134442, "behalten": 134238, "farmen": 134708,
           "verarbeiten": 136243, "dungeon": 133876, "raid": 132212}


def beruf_bild(beruf):
    """Bildnummer zu einem Beruf ('Alchemy', 'first-aid', 'First Aid'), oder None."""
    return BERUFE.get(str(beruf or "").strip().lower().replace(" ", "-").replace("_", "-"))


def lies_alle(konfig):
    """Fuer den Sammler: alle Icon-Nummern der Itemtabelle, soweit sie noch fehlen. Oeffnet die Datenbank selbst und nur lesend."""
    from .daten import db as dbm
    con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
    try:
        nummern = [z[0] for z in con.execute("SELECT DISTINCT texture FROM item WHERE texture IS NOT NULL AND texture>0")]
    finally:
        con.close()
    from . import symbole
    return lies(konfig, nummern + list(MUENZEN.values()) + list(BERUFE.values()) + list(SYMBOLE.values()) + list(symbole.nummern()))
