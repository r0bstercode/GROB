"""Merkzettel fuer genau einen Rechenlauf (z. B. ein Export der Daten.lua).

Ein Export ruft dieselben Rechnungen viele Male mit denselben Argumenten auf (Versorgungsstand, Buff-Beweise, Marktquelle,
Vorlagen). Innerhalb von

    with rechenlauf.einmal():
        ...

rechnet eine mit @gemerkt markierte Funktion je Argumentsatz nur einmal; der zweite Aufruf bekommt das gemerkte Ergebnis. Beim
Verlassen des Blocks (auch nach einer Ausnahme) ist der Merkzettel weg. Ausserhalb eines Laufs (Seiten, Tests, Dienst) rechnet
jede Funktion wie immer.

Voraussetzung: Waehrend des Laufs aendert sich nichts, was die Funktionen lesen (keine Schreibvorgaenge in der Datenbank, keine
geaenderten Dateien, keine geaenderte Konfiguration). Der Merkzettel gilt je Thread bzw. Kontext (contextvars): Seiten, die in einem
anderen Thread zur selben Zeit rechnen, sehen ihn nicht.

Schluessel: die geltende Sprache (handel\\sprache.py; ein Ergebnis mit deutschen Texten gilt nie fuer einen englischen Aufruf) und
die Argumente nach der Signatur gebunden, Vorgaben ergaenzt (f(a) und f(a, AUTO) sind derselbe Aufruf). Zahlen, Texte, None und Wahrheitswerte zaehlen nach Wert und Typ, kleine Tupel, Listen und dicts daraus (zusammen hoechstens KLEIN Eintraege, z. B.
eine Profilzeile oder der Markt aus marktdaten.markt) nach Inhalt, alles andere (Verbindung, Konfiguration, Markt-Objekt, grosse
Listen, Merkzeichen wie versorgung.AUTO) nach Identitaet. Die Argumente bleiben bis zum Ende des Laufs gehalten, damit keine
Identitaet neu vergeben wird. Ein Argument, das nach Identitaet zaehlt, darf waehrend des Laufs nicht veraendert werden (sonst gilt
das alte Ergebnis weiter).

kopie=True: Das Ergebnis ist veraenderbar und Aufrufer duerfen es aendern. Gemerkt wird dann eine tiefe Kopie, und jeder weitere
Aufruf bekommt eine eigene tiefe Kopie davon. Die Argumente selbst (und was sie enthalten) werden dabei nicht kopiert.
"""

import contextlib
import contextvars
import copy
import functools
import inspect

from . import sprache

_LAUF = contextvars.ContextVar("rechenlauf", default=None)


@contextlib.contextmanager
def einmal():
    """Ein Rechenlauf mit eigenem Merkzettel. Verschachtelt: der aeussere Lauf gilt weiter (innen kein neuer Merkzettel)."""
    if _LAUF.get() is not None:
        yield
        return
    marke = _LAUF.set({})
    try:
        yield
    finally:
        _LAUF.reset(marke)


def aktiv():
    """True, solange ein Rechenlauf laeuft (in diesem Thread bzw. Kontext)."""
    return _LAUF.get() is not None


def anzahl():
    """Wie viele Ergebnisse der laufende Rechenlauf gemerkt hat (0 ohne Lauf). Fuer Tests."""
    lauf = _LAUF.get()
    return len(lauf) if lauf is not None else 0


_WERTE = (str, int, float, bool, bytes, type(None))
KLEIN = 200                       # Behaelter mit hoechstens so vielen Eintraegen (zusammen, auch verschachtelt) zaehlen nach Inhalt


class _ZuGross(Exception):
    pass


def _inhalt(x, rest):
    """Schluessel nach Inhalt fuer Werte und Tupel, Listen und dicts daraus; rest[0]: wie viele Eintraege noch gehen."""
    t = type(x)
    if t in _WERTE:
        return (t, x)
    if t in (tuple, list, dict):
        rest[0] -= len(x)
        if rest[0] < 0:
            raise _ZuGross
        if t is dict:
            return (t, tuple((_inhalt(k, rest), _inhalt(w, rest)) for k, w in x.items()))
        return (t, tuple(_inhalt(y, rest) for y in x))
    raise _ZuGross


def _teil(x):
    """Der Schluesselteil eines Arguments: nach Inhalt (Modulkopf), sonst nach Identitaet."""
    try:
        return _inhalt(x, [KLEIN])
    except _ZuGross:
        return ("id", id(x))


def _kopierer(kopie):
    """Die Kopierfunktion (wert, halt) -> Kopie fuer gemerkt(kopie=...), oder None (keine Kopie)."""
    if not kopie:
        return None
    if callable(kopie):
        return lambda wert, halt: kopie(wert)
    return lambda wert, halt: copy.deepcopy(wert, {id(a): a for a in halt})     # die Argumente selbst bleiben, was sie sind


def gemerkt(fn=None, *, kopie=False):
    """Dekorator: merkt das Ergebnis im laufenden Rechenlauf (Modulkopf). Ohne Lauf ein gewoehnlicher Aufruf. Ausnahmen werden nicht
    gemerkt: der naechste Aufruf rechnet neu. kopie: False (das Ergebnis wird geteilt; nur fuer Ergebnisse, die niemand aendert),
    True (tiefe Kopie) oder eine Funktion wert -> Kopie (schneller als die tiefe Kopie, wenn der Aufbau bekannt ist). Laesst sich ein
    Ergebnis nicht kopieren, wird es nicht gemerkt (der naechste Aufruf rechnet wie ohne Lauf)."""
    if fn is None:
        return lambda f: gemerkt(f, kopie=kopie)
    name = "%s.%s" % (fn.__module__, fn.__qualname__)
    kopiere = _kopierer(kopie)
    signatur = inspect.signature(fn)

    @functools.wraps(fn)
    def huelle(*args, **kw):
        lauf = _LAUF.get()
        if lauf is None:
            return fn(*args, **kw)
        try:
            gebunden = signatur.bind(*args, **kw)
        except TypeError:
            return fn(*args, **kw)            # falscher Aufruf: dieselbe Ausnahme wie ohne Lauf
        gebunden.apply_defaults()             # f(con, k) und f(con, k, AUTO) sind derselbe Aufruf
        werte = tuple(gebunden.arguments.values())
        schluessel = (name, sprache.aktuell()) + tuple(_teil(w) for w in werte)    # Texte je Sprache (handel\sprache.py) getrennt
        halt = werte
        if schluessel in lauf:
            wert = lauf[schluessel][0]
            return kopiere(wert, halt) if kopiere else wert
        wert = fn(*args, **kw)
        if kopiere is None:
            lauf[schluessel] = (wert, halt)
        else:
            try:
                lauf[schluessel] = (kopiere(wert, halt), halt)
            except Exception:
                pass                      # nicht kopierbar: nicht merken
        return wert
    huelle.ungemerkt = fn
    return huelle
