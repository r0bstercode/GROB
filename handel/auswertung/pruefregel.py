"""Pruefregel am Orderbuch (Plan 10.3): wendet die Grenzen des Programms auf ein frisches Orderbuch an.

Dieselbe Regel steht in Lua in addon\\RobsHandel\\Regel.lua. Beide laufen gegen dieselben Faelle: FAELLE unten wird als
Testfaelle.lua ins Addon geschrieben (testfaelle_lua), und der Befehl /rh test laesst sie im Spiel laufen.
Hier wird nur gerechnet, in ganzen Kupfer.
"""


def _fremde(zeilen, unklar_zaehlt=False):
    """zeilen: Liste (preis, menge, eigene). eigene: 0 fremd, 1 eigen, 2 unklar (der Client sagt nicht, wie viel davon eigen ist).

    Gibt die fremden als sortierte Liste (preis, menge) zurueck. Unklare Zeilen zaehlen beim Kaufen nicht als verfuegbar
    (vorsichtig) und beim Einstellen als Konkurrenz (vorsichtig).
    """
    return sorted((p, m) for p, m, e in zeilen if (e == 0 or e is False or (e == 2 and unklar_zaehlt)) and p > 0 and m > 0)


def kauf(zeilen, kauf_bis, max_menge, kasse, normal=0, signal=None):
    """Wie viel waere bis zur Kaufgrenze zu haben? Gibt (ok, menge, summe, grund) zurueck."""
    fremde = _fremde(zeilen)
    menge = summe = 0
    naechster = None
    for p, m in fremde:
        if p > kauf_bis:
            naechster = p
            break
        nimm = max(0, min(m, max_menge - menge, (kasse - summe) // p))
        menge += nimm
        summe += nimm * p
        if nimm < m:
            naechster = p
            break
    if menge == 0:
        if not fremde:
            return False, 0, 0, "kein fremdes Angebot"
        if fremde[0][0] > kauf_bis:
            return False, 0, 0, "billigstes ueber der Kaufgrenze"
        return False, 0, 0, "Kasse oder Menge reicht nicht"
    if signal == "S3b" and naechster is not None and naechster * 10 < normal * 9:
        return False, menge, summe, "naechster Preis unter 90 % des Normalpreises"
    return True, menge, summe, "bestaetigt"


def einstellen(zeilen, ab, hoch, leer=None):
    """Preis zum Einstellen: ein Kupfer unter dem billigsten fremden, hoechstens hoch, nie unter ab.

    Steht kein fremdes Angebot im AH, gilt leer (sonst hoch). Gibt (preis_oder_None, grund) zurueck.
    """
    fremde = _fremde(zeilen, unklar_zaehlt=True)
    if not fremde:
        return (hoch if leer is None else leer), "kein fremdes Angebot"
    preis = min(fremde[0][0] - 1, hoch)
    if preis < ab:
        return None, "billigstes unter der Untergrenze: halten"
    return preis, "ein Kupfer unter dem billigsten"


def untergrenze(haendler, normal):
    """U = max(H x 1,10 / 0,95, 0,85 x N), wie in lager.preisvorschlag (Plan 7.7)."""
    import math
    return max(int(math.ceil(haendler * 1.10 / 0.95)), int(normal * 0.85))


# Gemeinsame Faelle fuer Python und Lua. zeilen: (preis, menge, eigene).
FAELLE = [
    dict(name="ein billiges vor 99 teuren", art="kauf", zeilen=[(70000, 1, 0), (99000, 99, 0)], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3a"),
    dict(name="zwei Stufen bis zur Hoechstmenge", art="kauf", zeilen=[(71000, 40, 0), (70000, 2, 0)], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3a"),
    dict(name="eigene Auktion zaehlt nicht", art="kauf", zeilen=[(60000, 5, 1), (99000, 3, 0)], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3a"),
    dict(name="Kasse begrenzt", art="kauf", zeilen=[(70000, 10, 0)], kaufBis=73000, maxMenge=10, kasse=150000, normal=100000, signal="S3a"),
    dict(name="Kasse reicht fuer keines", art="kauf", zeilen=[(70000, 10, 0)], kaufBis=73000, maxMenge=10, kasse=60000, normal=100000, signal="S3a"),
    dict(name="leeres Orderbuch", art="kauf", zeilen=[], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3a"),
    dict(name="Ausreisser, danach wieder normal", art="kauf", zeilen=[(70000, 1, 0), (95000, 20, 0)], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3b"),
    dict(name="Ausreisser, danach weiter billig", art="kauf", zeilen=[(70000, 1, 0), (80000, 20, 0)], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3b"),
    dict(name="Ausreisser, Rest derselben Stufe bleibt", art="kauf", zeilen=[(70000, 9, 0)], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3b"),
    dict(name="genau an der Grenze", art="kauf", zeilen=[(73000, 3, 0), (73001, 3, 0)], kaufBis=73000, maxMenge=9, kasse=2000000, normal=100000, signal="S3a"),
    dict(name="unklare Zeile ist nicht kaufbar", art="kauf", zeilen=[(70000, 5, 2), (72000, 2, 0)], kaufBis=73000, maxMenge=4, kasse=2000000, normal=100000, signal="S3a"),
    dict(name="unklare Zeile ist Konkurrenz", art="einstellen", zeilen=[(98000, 5, 2), (99000, 40, 0)], ab=85000, hoch=150000, leer=102000),
    dict(name="unterbieten um ein Kupfer", art="einstellen", zeilen=[(98000, 5, 0), (99000, 40, 0)], ab=85000, hoch=150000, leer=102000),
    dict(name="eigene billigste zaehlt nicht", art="einstellen", zeilen=[(50000, 3, 1), (98000, 5, 0)], ab=85000, hoch=150000, leer=102000),
    dict(name="Markt steht hoeher: knapp darunter", art="einstellen", zeilen=[(120000, 5, 0)], ab=85000, hoch=150000, leer=102000),
    dict(name="ueberteuert: gekappt", art="einstellen", zeilen=[(200000, 5, 0)], ab=85000, hoch=150000, leer=102000),
    dict(name="unter der Untergrenze: halten", art="einstellen", zeilen=[(70000, 5, 0)], ab=85000, hoch=150000, leer=102000),
    dict(name="genau auf der Untergrenze", art="einstellen", zeilen=[(85001, 5, 0)], ab=85000, hoch=150000, leer=102000),
    dict(name="kein fremdes Angebot", art="einstellen", zeilen=[(90000, 2, 1)], ab=85000, hoch=150000, leer=102000),
]


def soll(fall):
    """Das Ergebnis der Python-Regel fuer einen Fall, in der Form, die Testfaelle.lua traegt."""
    if fall["art"] == "kauf":
        ok, menge, summe, _ = kauf(fall["zeilen"], fall["kaufBis"], fall["maxMenge"], fall["kasse"], fall["normal"], fall["signal"])
        return dict(ok=ok, menge=menge, summe=summe)
    preis, _ = einstellen(fall["zeilen"], fall["ab"], fall["hoch"], fall["leer"])
    return dict(preis=preis or 0)


def testfaelle_lua():
    """Der Inhalt von addon\\RobsHandel\\Testfaelle.lua: dieselben Faelle mit dem Soll aus der Python-Regel."""
    z = ["-- Erzeugt aus handel\\auswertung\\pruefregel.py. Nicht von Hand aendern: python -m handel addon testfaelle",
         "-- Gemeinsame Faelle der Pruefregel fuer Python und Lua. Im Spiel: /rh test", "", "local _, RH = ...", "", "RH.testfaelle = {"]
    for f in FAELLE:
        s = soll(f)
        zeilen = ", ".join("{ p = %d, m = %d, e = %d }" % (p, m, int(e)) for p, m, e in f["zeilen"])
        if f["art"] == "kauf":
            z.append('  { name = "%s", art = "kauf", zeilen = { %s }, kaufBis = %d, maxMenge = %d, kasse = %d, normal = %d, signal = "%s",' % (
                f["name"], zeilen, f["kaufBis"], f["maxMenge"], f["kasse"], f["normal"], f["signal"]))
            z.append("    soll = { ok = %s, menge = %d, summe = %d } }," % ("true" if s["ok"] else "false", s["menge"], s["summe"]))
        else:
            z.append('  { name = "%s", art = "einstellen", zeilen = { %s }, ab = %d, hoch = %d, leer = %d, soll = { preis = %d } },' % (
                f["name"], zeilen, f["ab"], f["hoch"], f["leer"], s["preis"]))
    z += ["}", ""]
    return "\n".join(z)
