"""Der eine Symbolsatz fuer Seite und Spiel (S13; Liste symbole.toml im Projektordner, Regeln doku\\Gestaltung-Regeln.md "Symbolsatz").

  marke(begriff, groesse=16, konfig=None) -> HTML fuer die Seite mit Klassen (img.sym / span.sym.z, CSS in seiten.STIL): das Bild
                 aus daten\\icons (/icon/<datei>.png, derselbe Weg wie die Item-Bilder) oder das Zeichen in seiner Farbe. Die Seiten
                 nehmen nur marke (ueber bausteine.symbol / bausteine.wort). Unbekannter Begriff oder kein Bild: leerer Text.
  symbol(...)   aeltere Form mit style-Attribut (Tests in tests\\test_symbole.py); gleiche Bilder, nicht mehr auf den Seiten.
  nach_wort(wort, gruppen) -> Begriff zu einem Wort der Seite ('Kaufen' -> 'aktion_kaufen'), wort_bilder() -> Woerter fuer das Skript.
  alle()        -> {begriff: eintrag} (Aliase "wie" aufgeloest)
  lua()         -> Text der Datei addon\\RobsHandel\\GrobSymbole.lua (erzeugt; ein Test vergleicht sie mit der Datei im Repo)

Befehle (python -m handel.symbole <befehl>):
  schreiben   GrobSymbole.lua aus symbole.toml neu schreiben
  pruefen     jeden Pfad in den lokalen Spieldaten suchen (Namens-Hash der Root-Tabelle) und mit der Dateinummer vergleichen
  bilder      die Bilder der Liste nach daten\\icons legen (handel.icons.lies; nur lesend aus den Spieldaten)
"""

import html
import os
import struct
import sys
import time
import tomllib
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent
DATEI = PROJEKT / "symbole.toml"
LUA_DATEI = PROJEKT / "addon" / "RobsHandel" / "GrobSymbole.lua"

ARTEN = ("spiel", "schlicht")
BELEGE = ("gemessen", "nachgelesen", "vermutet")
# Farbnamen der Gestaltungsregeln (Abschnitt 1) -> CSS-Variable der Seite, Konstante im Spiel (GB.<NAME>)
FARBEN = {"gruen": ("--gruen", "GRUEN"), "gelb": ("--gelb", "GELB"), "rot": ("--rot", "ROT"), "leise": ("--leise", "GRAU"),
          "blau": ("--blau", "BLAU"), "text": ("--text", "WEISS"), "gold": ("--gold", "GOLD")}
# Zeichen, die die Spielschrift kennt (wie tests\\test_schriftzeichen_addon.SICHER), dazu ASCII
SICHER = set("ÄÖÜäöüß·×±–—…•‹›„“”‚‘’≤≥")
FELDER = {"art", "pfad", "datei", "rand", "versatz", "zeichen", "farbe", "text", "wie", "wort", "beleg", "hinweis"}
GRUPPEN = ("geld_", "beruf_", "taetigkeit_", "instanz_", "bereich_", "menue_", "aktion_", "zustand_")
RAND = (5, 59)            # Spiel-Icons mit Rahmen: sichtbar ist 5..59 von 64 (wie GB.SYM_ALT)

_stand = {"mtime": None, "alle": {}, "fehler": []}


def zeichen_sicher(z):
    return all(ord(c) <= 126 or c in SICHER for c in z)


def pruefe(roh):
    """(eintraege, fehler) aus dem gelesenen TOML. Aliase werden aufgeloest; ein kaputter Eintrag faellt mit einem Satz weg."""
    fehler, roh_ok = [], {}
    for begriff, e in roh.items():
        if not isinstance(e, dict):
            fehler.append("%s: kein Abschnitt" % begriff)
            continue
        if not begriff.startswith(GRUPPEN):
            fehler.append("%s: Name passt zu keiner Gruppe (%s)" % (begriff, ", ".join(GRUPPEN)))
        fremd = set(e) - FELDER
        if fremd:
            fehler.append("%s: unbekannte Felder %s" % (begriff, ", ".join(sorted(fremd))))
        roh_ok[begriff] = e
    aus = {}
    for begriff in roh_ok:
        e, kette = dict(roh_ok[begriff]), [begriff]
        while "wie" in e:
            ziel = e.pop("wie")
            if ziel in kette or ziel not in roh_ok:
                fehler.append("%s: 'wie' zeigt auf %s (%s)" % (begriff, ziel, "Kreis" if ziel in kette else "unbekannt"))
                e = None
                break
            kette.append(ziel)
            e = {**roh_ok[ziel], **e}
        if e is None:
            continue
        satz = _pruefe_eintrag(begriff, e)
        if satz:
            fehler.append(satz)
            continue
        e["quelle"] = kette[-1]
        aus[begriff] = e
    return aus, fehler


def _pruefe_eintrag(begriff, e):
    if e.get("art") not in ARTEN:
        return "%s: art muss %s sein" % (begriff, " oder ".join(ARTEN))
    if e.get("beleg") not in BELEGE:
        return "%s: beleg muss %s sein" % (begriff, ", ".join(BELEGE))
    if "zeichen" in e:
        z = e["zeichen"]
        if not isinstance(z, str) or not z or not zeichen_sicher(z) or "|" in z:
            return "%s: zeichen %r kennt die Spielschrift nicht" % (begriff, z)
        if "pfad" in e or "datei" in e:
            return "%s: zeichen oder Textur, nicht beides" % begriff
        if e.get("farbe") not in FARBEN:
            return "%s: ein Zeichen braucht eine farbe (%s)" % (begriff, ", ".join(FARBEN))
    else:
        if not isinstance(e.get("pfad"), str) or not e["pfad"].lower().startswith("interface\\") or "|" in e["pfad"]:
            return "%s: pfad fehlt oder ist kein Texturpfad (Interface\\...)" % begriff
        if not isinstance(e.get("datei"), int) or isinstance(e.get("datei"), bool) or e["datei"] <= 0:
            return "%s: datei (Dateinummer) fehlt" % begriff
    if "farbe" in e and e["farbe"] not in FARBEN:
        return "%s: farbe %r gibt es nicht (%s)" % (begriff, e["farbe"], ", ".join(FARBEN))
    if "text" in e and (not isinstance(e["text"], str) or any(ord(c) > 126 for c in e["text"]) or "|" in e["text"]):
        return "%s: text muss reines ASCII sein" % begriff
    if "versatz" in e and not (isinstance(e["versatz"], list) and len(e["versatz"]) == 2 and all(isinstance(x, int) for x in e["versatz"])):
        return "%s: versatz ist [x, y]" % begriff
    if "rand" in e and not isinstance(e["rand"], bool):
        return "%s: rand ist true oder false" % begriff
    return None


def lade(pfad=None):
    """(eintraege, fehler); nie eine Ausnahme. Liest die Datei nur neu, wenn sie sich geaendert hat."""
    pfad = Path(pfad) if pfad else DATEI
    try:
        mtime = (str(pfad), pfad.stat().st_mtime_ns)
    except OSError:
        return {}, ["Die Datei %s fehlt; es gibt keine Symbole." % pfad.name]
    if _stand["mtime"] == mtime:
        return _stand["alle"], _stand["fehler"]
    try:
        text = pfad.read_text(encoding="utf8").lstrip("﻿")
        alle, fehler = pruefe(tomllib.loads(text))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as ex:
        alle, fehler = {}, ["%s ist nicht lesbar: %s" % (pfad.name, ex)]
    _stand.update(mtime=mtime, alle=alle, fehler=fehler)
    return alle, fehler


def alle():
    return lade()[0]


def eintrag(begriff):
    return alle().get(begriff) if isinstance(begriff, str) else None


def beruf_begriff(beruf):
    """'First Aid', 'first-aid', 'Alchemy' -> 'beruf_first_aid', 'beruf_alchemy'."""
    return "beruf_" + "_".join(str(beruf or "").lower().replace("-", " ").replace("_", " ").split())


_BILD_DA = {}             # (ordner, datei) -> (bis, ja): Pruefung je Bild hoechstens einmal je Minute (eine Seite hat viele Zeilen)


def _bild_da(datei, konfig):
    ordner = (konfig.daten if konfig is not None else PROJEKT / "daten") / "icons"
    schluessel, jetzt = (str(ordner), datei), time.monotonic()
    gemerkt = _BILD_DA.get(schluessel)
    if gemerkt and gemerkt[0] > jetzt:
        return gemerkt[1]
    ja = (ordner / ("%d.png" % datei)).exists()
    _BILD_DA[schluessel] = (jetzt + 60, ja)
    return ja


# ---------------------------------------------------------------------------------------------------------------------------
# Seite: Symbol als Klasse (ohne style-Attribut; Regel der Musterseite), Suche nach dem Wort
# ---------------------------------------------------------------------------------------------------------------------------

GROESSEN = (16, 18, 22)  # Gestaltung-Regeln "Symbolsatz": Text und Tabellenzeilen 16, Menue 18, Itemzeile 22 (Klassen g16/g18/g22 in seiten.STIL)
# Farbnamen -> Klasse der Seite (seiten.STIL); die Farbe steht nie als style-Attribut am Element
FARB_KLASSE = {"gruen": "t-gruen", "gelb": "t-gelb", "rot": "t-rot", "leise": "leise", "blau": "t-blau", "text": "t-text", "gold": "gold"}
# Gruppen, in denen die Seite ein Wort sucht, in dieser Reihenfolge (gleiches Wort in zwei Gruppen: die erste gewinnt)
WORT_GRUPPEN = ("aktion", "zustand", "taetigkeit", "beruf", "instanz")
# Woerter der Seite, die kein Eintrag als "wort" fuehrt, aber dieselbe Sache meinen (Tabellen der Seiten: AKTION_WORT, AKTION_NAME,
# historie.ART_NAME, versorgungseiten.ART_WORT und die Aktionen des Vorrats). Neue Begriffe gehoeren in symbole.toml, nicht hierher.
ALIAS = {
    "Nachsehen": "aktion_pruefen", "Am AH nachsehen": "aktion_pruefen", "Kein Preis, selbst prüfen": "aktion_pruefen",
    "Halten (übersprungen)": "aktion_halten", "Händler": "aktion_haendler", "Warten": "zustand_warten",
    "Raidabend": "taetigkeit_raid", "Dungeon-Run": "taetigkeit_dungeon",
}


def marke(begriff, groesse=16, konfig=None, titel=True):
    """Das Symbol fuer die Seite als Klasse statt style-Attribut: <img class='sym g16'> (Bild, mit Rahmen: Klasse rand) oder
    <span class='sym z g16 t-gruen' data-z='›'> (Zeichen; es steht per CSS da, so bleibt es aus Text, Sortieren und Filtern heraus).
    groesse: 16, 18 oder 22 (sonst die naechste). Unbekannt oder ohne Bild: "" (nie ein Fehler)."""
    try:
        e = eintrag(begriff)
        if not e:
            return ""
        g = min(GROESSEN, key=lambda x: abs(x - int(groesse)))
        t = (" title='%s'" % html.escape(e["wort"], quote=True)) if titel and e.get("wort") else ""
        if "zeichen" in e:
            return "<span class='sym z g%d %s' data-z='%s' aria-hidden='true'%s></span>" % (
                g, FARB_KLASSE[e["farbe"]], html.escape(e["zeichen"], quote=True), t)
        if not _bild_da(e["datei"], konfig):
            return ""
        return "<img class='sym g%d%s' src='/icon/%d.png' alt='' aria-hidden='true'%s>" % (g, " rand" if e.get("rand") else "", e["datei"], t)
    except Exception:
        return ""


_WORTE = {"mtime": None, "index": {}}


def _wort_index():
    """{gruppe: {wort klein: (begriff, wort)}} aus den Feldern "wort" und ALIAS; neu, wenn sich symbole.toml geaendert hat."""
    alle_e = alle()
    if _WORTE["mtime"] == _stand["mtime"] and _WORTE["index"]:
        return _WORTE["index"]
    index = {g: {} for g in WORT_GRUPPEN}
    for begriff in sorted(alle_e):
        g = begriff.split("_")[0]
        w = alle_e[begriff].get("wort")
        if g in index and w:
            index[g].setdefault(w.lower(), (begriff, w))
    for w, begriff in ALIAS.items():
        g = begriff.split("_")[0]
        if g in index and begriff in alle_e:
            index[g].setdefault(w.lower(), (begriff, w))
    _WORTE.update(mtime=_stand["mtime"], index=index)
    return index


def nach_wort(wort, gruppen=WORT_GRUPPEN):
    """Begriff zu einem Wort der Seite ('Kaufen' -> 'aktion_kaufen', 'Alchemie' -> 'beruf_alchemy'); gross/klein egal; nur in den
    genannten Gruppen, in ihrer Reihenfolge. Unbekannt: None."""
    if not isinstance(wort, str) or not wort.strip():
        return None
    index, w = _wort_index(), wort.strip().lower()
    for g in gruppen:
        treffer = index.get(g, {}).get(w)
        if treffer:
            return treffer[0]
    return None


def wort_bilder(konfig=None, gruppen=WORT_GRUPPEN):
    """{wort: daten} fuer das Skript der Seite (seiten.SKRIPT setzt damit vor ein Wort allein in einer Zelle dasselbe Symbol
    wie marke; das Wort so geschrieben wie in der Liste, das Skript vergleicht genau; gleiches Wort in zwei Gruppen: die erste gewinnt):["i", datei, rand] fuer ein Bild (nur, wenn es in daten\\icons liegt), ["z", klasse, zeichen] fuer ein Zeichen."""
    aus, klein = {}, set()
    index = _wort_index()
    for g in gruppen:
        for k, (begriff, w) in sorted(index.get(g, {}).items()):
            if k in klein:
                continue
            klein.add(k)
            e = eintrag(begriff)
            if "zeichen" in e:
                aus[w] = ["z", FARB_KLASSE[e["farbe"]], e["zeichen"]]
            elif _bild_da(e["datei"], konfig):
                aus[w] = ["i", e["datei"], 1 if e.get("rand") else 0]
    return aus


def symbol(begriff, groesse=16, konfig=None, titel=True):
    """HTML fuer die Seite; unbekannter Begriff oder fehlendes Bild ohne Zeichen: "" (nie ein Fehler auf der Seite).

    groesse in px (Bild: Breite und Hoehe; Zeichen: Schriftgroesse). Das Symbol ist Schmuck neben dem Wort (aria-hidden); die
    Kurzinfo nennt das Wort, damit ein Symbol allein (Muenzen, eingeklapptes Menue) lesbar bleibt.
    """
    try:
        e = eintrag(begriff)
        if not e:
            return ""
        g = max(8, min(64, int(groesse)))
        t = (" title='%s'" % html.escape(e["wort"], quote=True)) if titel and e.get("wort") else ""
        if "zeichen" in e:
            return ("<span class='sym' aria-hidden='true'%s style='color:var(%s);font-size:%dpx;line-height:1;margin-right:4px'>%s</span>"
                    % (t, FARBEN[e["farbe"]][0], g, html.escape(e["zeichen"])))
        if not _bild_da(e["datei"], konfig):
            return ""
        flaeche = "%d%%" % round(100 * 64 / (RAND[1] - RAND[0])) if e.get("rand") else "contain"
        return ("<span class='sym' aria-hidden='true'%s style='display:inline-block;width:%dpx;height:%dpx;margin-right:4px;"
                "vertical-align:middle;background:url(/icon/%d.png) center/%s no-repeat'></span>" % (t, g, g, e["datei"], flaeche))
    except Exception:
        return ""


# ---------------------------------------------------------------------------------------------------------------------------
# Lua (addon\RobsHandel\GrobSymbole.lua)
# ---------------------------------------------------------------------------------------------------------------------------

def _lua_text(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')


def lua():
    eintraege, fehler = lade()
    if fehler:
        raise ValueError("symbole.toml hat Fehler:\n" + "\n".join(fehler))
    z = ["-- GROB, der eine Symbolsatz (S13): ERZEUGT aus symbole.toml mit \"python -m handel.symbole schreiben\". Nicht von Hand aendern;",
         "-- ein Test (tests\\test_symbole.py) vergleicht diese Datei mit dem Erzeugten. Regeln: doku\\Gestaltung-Regeln.md \"Symbolsatz\".",
         "-- Laedt nach GrobBausteine.lua. Schnittstelle (nur anzeigen, nie Chat oder Eingabefelder mit Texturen):",
         "--   GB.Sym(begriff, groesse) -> Text-Baustein \"|T...|t\" oder gefaerbtes Zeichen; unbekannt: \"\"  (groesse 0 = Schrifthoehe)",
         "--   GB.SymPfad(begriff)      -> Texturpfad (oder Dateinummer) fuer SetTexture; Zeichen oder unbekannt: nil",
         "--   GB.SymKoord(begriff)     -> l, r, t, b fuer SetTexCoord (Icons mit Rahmen beschnitten); sonst nil",
         "--   GB.SymText(begriff)      -> Ersatz in ASCII fuer Chat und Eingabefelder; sonst \"\"",
         "",
         "local _, RH = ...",
         "local GB = RH.GB",
         "",
         "local SYM = {"]
    for begriff in sorted(eintraege):
        e = eintraege[begriff]
        teile = []
        if "zeichen" in e:
            teile.append("zeichen = %s" % _lua_text(e["zeichen"]))
        else:
            # Ein Pfad mit Leerzeichen ist im Text-Baustein unsicher: dann die Dateinummer
            teile.append("pfad = %s" % (_lua_text(e["pfad"]) if " " not in e["pfad"] else str(e["datei"])))
            if e.get("rand"):
                teile.append("rand = true")
            if e.get("versatz"):
                teile.append("x = %d, y = %d" % tuple(e["versatz"]))
        if e.get("farbe"):
            teile.append('farbe = "%s"' % FARBEN[e["farbe"]][1])
        if e.get("text"):
            teile.append("text = %s" % _lua_text(e["text"]))
        z.append('  [%s] = { %s },' % (_lua_text(begriff), ", ".join(teile)))
    z += ["}",
          "",
          "local RAND = \":64:64:%d:%d:%d:%d\"" % (RAND[0], RAND[1], RAND[0], RAND[1]),
          "local KOORD = %s" % ("%.4f" % (RAND[0] / 64)).rstrip("0"),
          "",
          "function GB.Sym(begriff, groesse)",
          "  local s = SYM[begriff]",
          "  if not s then",
          "    return \"\"",
          "  end",
          "  if s.zeichen then",
          "    return GB.Farbig(GB[s.farbe] or GB.WEISS, s.zeichen)",
          "  end",
          "  local g = tostring(tonumber(groesse) or 0)",
          "  local t = \"|T\" .. s.pfad .. \":\" .. g .. \":\" .. g .. \":\" .. (s.x or 0) .. \":\" .. (s.y or 0)",
          "  if s.rand then",
          "    t = t .. RAND",
          "  end",
          "  return t .. \"|t\"",
          "end",
          "",
          "function GB.SymPfad(begriff)",
          "  local s = SYM[begriff]",
          "  return s and s.pfad or nil",
          "end",
          "",
          "function GB.SymKoord(begriff)",
          "  local s = SYM[begriff]",
          "  if not s or not s.pfad then",
          "    return nil",
          "  end",
          "  if s.rand then",
          "    return KOORD, 1 - KOORD, KOORD, 1 - KOORD",
          "  end",
          "  return 0, 1, 0, 1",
          "end",
          "",
          "function GB.SymText(begriff)",
          "  local s = SYM[begriff]",
          "  return s and s.text or \"\"",
          "end",
          ""]
    return "\n".join(z)


def schreibe():
    from . import schranke
    schranke.schreibe_bytes(LUA_DATEI, lua().encode("utf8"))
    return LUA_DATEI


# ---------------------------------------------------------------------------------------------------------------------------
# Beleg aus den Spieldaten: Pfad -> Dateinummer ueber den Namens-Hash (Jenkins lookup3 hashlittle2) der Root-Tabelle
# ---------------------------------------------------------------------------------------------------------------------------

_M = 0xFFFFFFFF


def _rot(x, k):
    return ((x << k) | (x >> (32 - k))) & _M


def namens_hash(pfad):
    """Hash eines Dateinamens wie in der Root-Tabelle: Grossbuchstaben, Rueckstrich, Endung .BLP; (c << 32) | b aus hashlittle2."""
    p = pfad.replace("/", "\\").upper()
    if not p.endswith((".BLP", ".TGA")):
        p += ".BLP"
    d = p.encode("ascii")
    n = len(d)
    a = b = c = (0xDEADBEEF + n) & _M
    i = 0
    while n > 12:
        a = (a + int.from_bytes(d[i:i + 4], "little")) & _M
        b = (b + int.from_bytes(d[i + 4:i + 8], "little")) & _M
        c = (c + int.from_bytes(d[i + 8:i + 12], "little")) & _M
        a = (a - c) & _M; a ^= _rot(c, 4); c = (c + b) & _M
        b = (b - a) & _M; b ^= _rot(a, 6); a = (a + c) & _M
        c = (c - b) & _M; c ^= _rot(b, 8); b = (b + a) & _M
        a = (a - c) & _M; a ^= _rot(c, 16); c = (c + b) & _M
        b = (b - a) & _M; b ^= _rot(a, 19); a = (a + c) & _M
        c = (c - b) & _M; c ^= _rot(b, 4); b = (b + a) & _M
        n -= 12
        i += 12
    if n:
        rest = d[i:] + b"\0" * (12 - n)
        a = (a + int.from_bytes(rest[0:4], "little")) & _M
        b = (b + int.from_bytes(rest[4:8], "little")) & _M
        c = (c + int.from_bytes(rest[8:12], "little")) & _M
        c ^= b; c = (c - _rot(b, 14)) & _M
        a ^= c; a = (a - _rot(c, 11)) & _M
        b ^= a; b = (b - _rot(a, 25)) & _M
        c ^= b; c = (c - _rot(b, 16)) & _M
        a ^= c; a = (a - _rot(c, 4)) & _M
        b ^= a; b = (b - _rot(a, 14)) & _M
        c ^= b; c = (c - _rot(b, 24)) & _M
    return (c << 32) | b


def namen_der_root(b):
    """{namens_hash: dateinummer} aus einer Root-Tabelle (TSFM), nur Bloecke mit Namen."""
    a, c = struct.unpack_from("<II", b, 4)
    pos, fassung = (a, c) if a < 1000 else (12, 0)
    aus = {}
    while pos < len(b):
        if fassung >= 2:
            n, _, u1, u2, u3 = struct.unpack_from("<IIIIB", b, pos)
            pos += 17
            flags = u1 | u2 | (u3 << 17)
        else:
            n, flags, _ = struct.unpack_from("<III", b, pos)
            pos += 12
        deltas = struct.unpack_from("<%di" % n, b, pos)
        pos += 4 * n + 16 * n
        if flags & 0x10000000:
            continue
        fid = -1
        for i in range(n):
            fid += deltas[i] + 1
            aus[struct.unpack_from("<Q", b, pos + 8 * i)[0]] = fid
        pos += 8 * n
    return aus


def pruefe_spieldaten(konfig):
    """[(begriff, pfad, datei laut Liste, datei in den Spieldaten oder None)] fuer jeden Eintrag mit Textur. Nur lesend."""
    from . import icons
    icons.WOW = str(konfig.wow.parent)
    icons.DATA = os.path.join(icons.WOW, "Data")
    aktiv = [z for z in icons.build_info() if z.get("Active", "1") == "1"]
    bi = ([z for z in aktiv if z.get("Product") == "wowf"] or aktiv)[0]
    bc = icons.config(bi["Build Key"])
    idx = icons.Index()
    enc = icons.encoding_tabelle(idx.lies(bytes.fromhex(bc["encoding"][1])))
    namen = namen_der_root(idx.lies(enc[bytes.fromhex(bc["root"][0])]))
    aus = []
    for begriff, e in sorted(alle().items()):
        if "pfad" in e:
            aus.append((begriff, e["pfad"], e["datei"], namen.get(namens_hash(e["pfad"]))))
    return aus


def nummern():
    return sorted({e["datei"] for e in alle().values() if "datei" in e})


def befehl(konfig, args):
    was = args[0] if args else ""
    if was == "schreiben":
        print("geschrieben: %s" % schreibe())
        return 0
    _, fehler = lade()
    for f in fehler:
        print("Fehler: " + f)
    if was == "pruefen":
        falsch = 0
        for begriff, pfad, datei, gefunden in pruefe_spieldaten(konfig):
            ok = gefunden == datei
            falsch += not ok
            print("%-32s %-55s %s" % (begriff, pfad, "ok %d" % datei if ok else "LISTE %d, SPIEL %s" % (datei, gefunden)))
        print("%d abweichend" % falsch)
        return 1 if falsch or fehler else 0
    if was == "bilder":
        from . import icons
        print(icons.lies(konfig, nummern()))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "schreiben":
        sys.exit(befehl(None, a))
    from . import konfig as konfigm
    sys.exit(befehl(konfigm.lade(), a))
