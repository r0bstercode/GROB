"""Sprache der fertig formulierten Texte (Saetze, Gruende, Stichworte), die das Programm baut.

Die Seite bleibt deutsch. Der Export nach Daten.lua laeuft in der Sprache des Spiels ([spiel] sprache in einstellungen.toml:
"auto" liest textLocale aus der Config.wtf des Clients, "de" oder "en" setzen sie fest). Die geltende Sprache gilt je Thread bzw.
Kontext (contextvars, wie rechenlauf): Eine Seite, die zur selben Zeit in einem anderen Thread rechnet, bleibt deutsch.

    with sprache.mit_sprache("en"):
        ...                                  # alles hier drin formuliert englisch
    sprache.t("%d Stück kaufen", "buy %d")   # der Text der geltenden Sprache (Platzhalter setzt der Aufrufer selbst ein)

Geldbetraege sehen in beiden Sprachen gleich aus (handel\\geld.py, "893g 48s"); Namen von Items, Rezepten, Charakteren, Listen und
Profilen bleiben, wie sie sind.

Gespeicherte Texte (Datenbank, Merkzettel) entstehen in der Sprache ihres Laufs. Wer einen solchen Text in einer anderen Sprache
zeigen will, bildet ihn neu (aus den gespeicherten Zahlen) oder uebersetzt ihn mit uebersetze() nach einer Liste bekannter Muster;
was dabei nicht erkannt wird, faellt weg statt in der falschen Sprache zu erscheinen.
"""

import contextlib
import contextvars
import re

DE, EN = "de", "en"
SPRACHEN = (DE, EN)
EINSTELLUNG = ("auto", DE, EN)          # erlaubte Werte fuer [spiel] sprache
STANDARD = DE

_SPRACHE = contextvars.ContextVar("sprache", default=STANDARD)


def normal(s):
    """"de"/"en" (auch "deDE", "enUS", "EN" ...); alles andere -> STANDARD."""
    s = str(s or "").strip().lower()
    if s.startswith("en"):
        return EN
    if s.startswith("de"):
        return DE
    return STANDARD


def aktuell():
    """Die geltende Sprache in diesem Thread bzw. Kontext: "de" oder "en"."""
    return _SPRACHE.get()


def englisch():
    return _SPRACHE.get() == EN


@contextlib.contextmanager
def mit_sprache(s):
    """Ein Block, in dem die Texte in der Sprache s entstehen. Danach gilt wieder die vorige (auch nach einer Ausnahme)."""
    marke = _SPRACHE.set(normal(s))
    try:
        yield
    finally:
        _SPRACHE.reset(marke)


def t(de, en):
    """Der Text der geltenden Sprache. Platzhalter setzt der Aufrufer danach ein: t("%d Stück", "%d pcs") % n."""
    return en if _SPRACHE.get() == EN else de


def wort(tabelle, schluessel, standard=None):
    """Ein Wort aus einer Tabelle {schluessel: (de, en)}; unbekannt -> standard (sonst der Schluessel selbst)."""
    paar = tabelle.get(schluessel)
    if paar is None:
        return schluessel if standard is None else standard
    return t(*paar)


def mehrzahl(n, de_eins, de_mehr, en_eins, en_mehr):
    """Ein Wort in Einzahl oder Mehrzahl nach n, in der geltenden Sprache."""
    return t(de_eins if n == 1 else de_mehr, en_eins if n == 1 else en_mehr)


def datum(iso):
    """Ein Datum JJJJ-MM-TT kurz: deutsch "9.12.", englisch "Dec 9"."""
    import datetime
    d = datetime.date.fromisoformat(str(iso)[:10])
    if englisch():
        return "%s %d" % (("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[d.month - 1], d.day)
    return "%d.%d." % (d.day, d.month)


# ---------------------------------------------------------------------------
# Gespeicherte Texte: bekannte deutsche Muster -> englisch
# ---------------------------------------------------------------------------

def _muster(de):
    """Ein deutsches Format ("Preisverlauf erst %d von %d Tagen") als regulaerer Ausdruck mit Gruppen fuer die Platzhalter."""
    teile = re.split(r"(%[ds])", de)
    aus = []
    for teil in teile:
        if teil == "%d":
            aus.append(r"(-?\d+)")
        elif teil == "%s":
            aus.append(r"(.+?)")
        else:
            aus.append(re.escape(teil.replace("%%", "%")))
    return re.compile("^" + "".join(aus) + "$")


def uebersetze(text, paare, teil=None):
    """Einen gespeicherten Text in die geltende Sprache: paare [(de, en)] sind Formate mit %d/%s in derselben Reihenfolge.
    teil(wert) uebersetzt die %s-Teile (z. B. eine Dauer); ohne teil bleiben sie, wie sie sind. Deutsch: text unveraendert.
    Englisch: der erste passende Eintrag; ein Text, der schon englisch ist (passt auf ein en-Format), bleibt. Passt nichts: None."""
    if text is None or not englisch():
        return text
    s = str(text)
    for de, en in paare:
        if _muster(en).match(s):
            return s
    for de, en in paare:
        m = _muster(de).match(s)
        if m is None:
            continue
        werte, i = [], 0
        for art in re.findall(r"%[ds]", de):
            w = m.group(i + 1)
            i += 1
            if art == "%d":
                werte.append(int(w))
            else:
                w2 = teil(w) if teil else w
                if w2 is None:
                    break
                werte.append(w2)
        else:
            return en % tuple(werte)
    return None


# ---------------------------------------------------------------------------
# Sprache des Spiels
# ---------------------------------------------------------------------------

def aus_config_wtf(pfad):
    """Die Sprache aus einer Config.wtf (Zeile SET textLocale "enUS"): "deDE" -> "de", jede andere Angabe -> "en".
    Datei fehlt, ist nicht lesbar oder nennt keine Sprache -> "de"."""
    try:
        with open(pfad, encoding="utf8", errors="replace") as f:
            for zeile in f:
                m = re.match(r'\s*SET\s+textLocale\s+"?([A-Za-z_]+)"?', zeile, re.IGNORECASE)
                if m:
                    return DE if m.group(1).lower() == "dede" else EN
    except OSError:
        pass
    return DE


def config_wtf(konfig):
    """Pfad der Config.wtf im Spielordner aus [pfade] wow."""
    return konfig.wow / "WTF" / "Config.wtf"


def spiel(konfig):
    """Die Sprache fuer Daten.lua nach [spiel] sprache: "de", "en" oder bei "auto" (Standard) aus der Config.wtf des Clients."""
    try:
        wert = str(((getattr(konfig, "werte", None) or {}).get("spiel") or {}).get("sprache") or "auto").strip().lower()
    except Exception:
        wert = "auto"
    if wert in SPRACHEN:
        return wert
    try:
        return aus_config_wtf(config_wtf(konfig))
    except Exception:
        return DE
