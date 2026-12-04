"""Probebetrieb fuer Kaufkandidaten: fasst zusammen, was Fenster, Stand.md und Wochenbericht dazu zeigen.

Drei Auswertungen bleiben getrennt (Plan 8.1): der beobachtete Preisverlauf nach einem Signal, das Papierkonto und die
eigenen Abschluesse. Nur eigene Abschluesse belegen Gewinn. Hier wird nur gelesen und gerechnet.
"""

from . import kandidaten, lager, papier


def lage(con, konfig, jetzt, markt=None):
    """Aktuelle Kandidaten, Stand des Live-Kontos, Status je Signalart und der Preisverlauf nach den Signalen."""
    markt = markt or lager.Markt(con, konfig)
    funde = kandidaten.finde(markt, konfig, jetzt, papier.verkauft_bis(con, jetzt), papier.scans_bis(con, jetzt))
    z = papier.lade(con)
    gibt_konto = z is not None
    if z is None:
        z = papier.neuer_zustand(konfig)
    return dict(funde=funde, zustand=z, gibt_konto=gibt_konto, konten=papier.uebersicht(z), status=papier.status_je_signal(z),
                preisverlauf=papier.preisverlauf(con, konfig, z, jetzt), markt=markt)


def gruende(funde):
    """Abgelehnte Kandidaten nach Art des Grunds gezaehlt."""
    aus = {}
    for k in funde["abgelehnt"]:
        g = k["grund"]
        art = ("Gewinn bei gesicherter Menge unter der Schwelle" if g.startswith("Mit der gesicherten") else
               "Mindestpreis über der Kaufgrenze" if g.startswith("Der Mindestpreis") else
               "ein Stück über dem Limit" if g.startswith("Ein Stück") else
               "laut Prüfung nichts bis zur Kaufgrenze" if g.startswith("Laut deiner") else "anderes")
        aus[art] = aus.get(art, 0) + 1
    return aus


def schwellenvergleich(con, konfig, werte=(0.80, 0.85, 0.90), von=0, bis=None):
    """Replay des Papierkontos mit verschiedenen Abschlaegen fuer die Preisdelle. Gibt je Wert Faelle und Ergebnis zurueck."""
    aus = []
    for w in werte:
        k = konfig.mit("order", "abschlag_delle", w)
        z = papier.replay(con, k, von, bis)
        u = papier.uebersicht(z)["normal"]
        aus.append(dict(abschlag=w, live=abs(w - konfig["order"]["abschlag_delle"]) < 1e-9, gelegenheiten=len(z["faelle"]), offen=u["offen"],
                        geschlossen=u["geschlossen"], ergebnis=u["ergebnis"], gebunden=u["gebunden"]))
    return aus
