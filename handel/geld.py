"""Die eine Geldregel fuer Seite und Spiel (D-G3, doku\\Gestaltung-Regeln.md Abschnitt 5), gleich wie im Addon Kern.lua RH.Geld.
Die Grenzfaelle stehen einmal in tests\\geld_faelle.py und laufen gegen beide (tests\\test_geldregel_seite.py, test_geldregel_addon.py).

  regel  ab 1 g Gold und Silber, ohne Kupfer, auf Silber gerundet: "893g 48s", "12g 00s", "1.234g 05s";
         darunter "17s 61c", "17s" (Kupfer 0) und "46c". Nach einer groesseren Muenze ist die kleinere zweistellig.
  genau  wie regel, aber bis aufs Kupfer ("893g 48s 12c"; Kupfer 0 faellt weg): jeder Betrag, nach dem Rob am AH handelt
         (Limit, Preisstufe, Einstellpreis, Gebuehr, Kosten eines Kaufs, Listen-Limit, Formularfelder).
  kurz   wie regel, ab 100 g (nach Rundung auf Silber) nur ganzes Gold ("893g"): Achsen, Legenden, enge Unterzeilen.

Im Text stehen die Buchstaben g/s/c ohne Leerzeichen; die Seite setzt per Skript Muenzbilder dafuer (seiten.SKRIPT, muenzen).
Vorzeichen "-" (ASCII). Ohne Betrag (None, keine Zahl): leer (Vorgabe "–" wie sonst auf der Seite; das Addon schreibt "-").

lies() ist der Leser fuer Eingabefelder, gleich wie im Addon ListenEdit.lua Liste.LiesGeld: "16g", "52s", "75c", "16g 50s",
"16g 50s 20c", "1.234g" (jede Einheit hoechstens einmal, Gross/klein egal); eine Zahl ohne Einheit gilt als Gold ("1600", "12,5").
"""

import math
import re

ARTEN = ("regel", "genau", "kurz")
BIS = 10 ** 10                      # hoechstens 1.000.000 Gold (wie das Addon, Liste.GELD_BIS)


def tausender(n):
    """1234567 -> "1.234.567"."""
    return "{:,}".format(int(n)).replace(",", ".")


def text(kupfer, art="regel", leer="–"):
    """Kupfer als Text nach der Geldregel (art: regel, genau, kurz)."""
    if art not in ARTEN:
        raise ValueError("Geldart %r unbekannt (erlaubt: %s)" % (art, ", ".join(ARTEN)))
    try:
        x = float(kupfer)
    except (TypeError, ValueError):
        return leer
    if kupfer is None or isinstance(kupfer, bool) or math.isnan(x) or math.isinf(x):
        return leer
    k = int(math.floor(abs(x) + 0.5))
    vz = "-" if x < 0 and k > 0 else ""
    if art != "genau" and k >= 10000:
        silber = (k + 50) // 100                                    # auf Silber gerundet: 1g 99s 99c -> 2g 00s
        if art == "kurz" and silber >= 10000:
            return "%s%sg" % (vz, tausender((k + 5000) // 10000))   # ab 100 g ganzes Gold
        g = silber // 100
        return "%s%sg %02ds" % (vz, tausender(g), silber - g * 100)
    g, s, c = k // 10000, k // 100 % 100, k % 100
    if g:
        return "%s%sg %02ds" % (vz, tausender(g), s) + (" %02dc" % c if c else "")
    if s:
        return "%s%ds" % (vz, s) + (" %02dc" % c if c else "")
    return "%s%dc" % (vz, c)


_TEIL = re.compile(r"\s*([0-9.]+)\s*([gsc])\s*")
_ZAHL = re.compile(r"[0-9]+([,.][0-9]+)?")
_TAUSENDER = re.compile(r"[0-9]{1,3}(\.[0-9]{3})+")


def lies(eingabe, feld="Preis"):
    """Eingabe eines Geldfelds -> Kupfer (int) oder None bei leerer Eingabe. Unsinn -> ValueError mit einem Satz fuer Rob."""
    t = str(eingabe if eingabe is not None else "").strip().lower()
    if not t:
        return None
    beispiel = "mit Einheiten g s c, zum Beispiel 12g 50s, 50s oder 75c (eine Zahl ohne Einheit gilt als Gold, z. B. 1,25)"
    if _ZAHL.fullmatch(t):
        kupfer = int(math.floor(float(t.replace(",", ".")) * 10000 + 0.5))
    else:
        kupfer, schon, pos = 0, set(), 0
        while pos < len(t):
            m = _TEIL.match(t, pos)
            if not m or m.end() == pos:
                raise ValueError("%s: „%s“ ist kein Betrag. Bitte %s schreiben." % (feld, str(eingabe).strip(), beispiel))
            zahl, einheit = m.group(1), m.group(2)
            if "." in zahl:
                if not _TAUSENDER.fullmatch(zahl):                  # "1.234g" = 1234g (Tausenderpunkt wie in der Anzeige)
                    raise ValueError("%s: „%s“ ist kein Betrag. Bitte %s schreiben." % (feld, str(eingabe).strip(), beispiel))
                zahl = zahl.replace(".", "")
            if einheit in schon:
                raise ValueError("%s: Die Einheit „%s“ steht zweimal im Betrag. Jede Einheit g s c höchstens einmal, z. B. 16g 50s." % (feld, einheit))
            schon.add(einheit)
            kupfer += int(zahl) * {"g": 10000, "s": 100, "c": 1}[einheit]
            pos = m.end()
    if kupfer > BIS:
        raise ValueError("%s muss zwischen 0 und 1.000.000g liegen" % feld)
    return kupfer
