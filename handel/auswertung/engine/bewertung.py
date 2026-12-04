"""Eine Bewertung fuer alle Alternativen (Plan Wirtschaftsengine, Abschnitt 2): was eine Menge bis zum Horizont an Gold bringt.

Alle Betraege in Kupfer fuer die ganze Menge. Eigene Ware kostet nichts extra: Ihr Wert steckt darin, dass sie in jeder
Alternative irgendwo hingeht (verkaufen, verarbeiten, halten). Was fuer sie bezahlt wurde, zaehlt nicht (Sunk Cost).

  verkaufen(pb, q)   jetzt einstellen, 1 Kupfer unter dem billigsten Angebot. Absetzbar bis zum Horizont ist hoechstens
                     anteil x Verkaeufe je Tag x Tage; der Rest bleibt liegen und zaehlt mit dem Haltewert.
                     Netto = Erloes nach Provision minus erwartete verlorene Einstellgebuehren (rechnen, wie empfehlungen._netto).
  halten(pb, q)      bis zum Horizont liegen lassen, dann verkaufen: Netto zum erwarteten Preis e_h minus lambda x sigma_H je Stueck
                     (Unsicherheitsabschlag); nie weniger als der Haendler. sigma_H = Streuung je Tag x Wurzel der Tage, hoechstens
                     x 3 (Backtest 1.12.2026: sigma ist die Streuung von Tag zu Tag; geschaetzte Streuung bleibt unskaliert). Lagerkosten 0, Kapitalbindung keine (eigene Ware bindet
                     keinen Topf, Entscheidung vom 1.12.2026).
  haendler(pb, q)    q x Haendlerpreis, sicher.
  einkauf(pb, q)     Orderbuchkosten ueber die Preisstufen (preise.einkauf).
"""

import math

from .. import rechnen
from . import preise

SIGMA_FAKTOR_MAX = 3.0


def sigma_faktor(tage):
    """Streuung je Tag -> Streuung bis zum Horizont: Wurzel der Tage, hoechstens SIGMA_FAKTOR_MAX."""
    return min(SIGMA_FAKTOR_MAX, math.sqrt(max(0.0, float(tage))))


def netto(menge, stueckpreis, chance, haendlerpreis):
    """Erwartetes Netto eines Postens bei 24 Std. Laufzeit: Provision einmal, verlorene Gebuehren (1 - p) / p mal Gebuehr."""
    if menge <= 0 or not stueckpreis:
        return 0
    d = rechnen.gebuehr(haendlerpreis, menge, 24)
    return rechnen.netto_aus_brutto(int(menge * stueckpreis)) - int(round((1 - chance) / chance * d))


def absetzbar(pb, menge, tage, anteil):
    """Wie viele Stueck bis zum Horizont verkauft werden koennen. Ohne Absatzzahl: ein Stueck je Tag (Annahme)."""
    if menge <= 0:
        return 0
    if pb.get("vpt") is None:
        return min(menge, max(1, int(tage)))
    return min(menge, max(1, int(pb["vpt"] * anteil * tage)))


class Bewertung:
    """Bewertet Mengen fuer einen Fall mit festem Horizont, lambda und Absatzanteil. Ergebnisse sind je (Item, Menge) zwischengespeichert."""

    def __init__(self, preise_je_item, tage, lam, anteil):
        self.pb = preise_je_item
        self.tage = tage
        self.lam = lam
        self.anteil = anteil
        self.f_sigma = sigma_faktor(tage)
        self._cache = {}

    def _c(self, art, item, q, f):
        k = (art, item, q)
        if k not in self._cache:
            self._cache[k] = f()
        return self._cache[k]

    def halten(self, item, q):
        pb = self.pb[item]
        if q <= 0:
            return 0

        def f():
            hw = q * pb["H"]
            if not pb.get("e_h"):
                return hw
            w = netto(q, pb["e_h"], pb["chance"], pb["H"]) - int(self.lam * self.sigma(item) * q)
            return max(w, hw)
        return self._c("halten", item, q, f)

    def verkaufen(self, item, q):
        """dict(wert, verkauft, rest, preis, netto)."""
        pb = self.pb[item]
        if q <= 0:
            return dict(wert=0, verkauft=0, rest=0, preis=None, netto=0)

        def f():
            preis = preise.verkaufspreis(pb)
            if preis is None:
                return dict(wert=self.halten(item, q), verkauft=0, rest=q, preis=None, netto=0)
            n = absetzbar(pb, q, self.tage, self.anteil)
            ne = netto(n, preis, pb["chance"], pb["H"])
            return dict(wert=ne + self.halten(item, q - n), verkauft=n, rest=q - n, preis=preis, netto=ne)
        return self._c("verkaufen", item, q, f)

    def haendler(self, item, q):
        return max(0, q) * self.pb[item]["H"]

    def einkauf(self, item, q):
        return self._c("einkauf", item, q, lambda: preise.einkauf(self.pb[item], q))

    def zutat(self, item, q, vorstufe=None):
        """Kosten von q Stueck einer zugekauften Zutat: Orderbuch, oder selbst herstellen aus der Vorstufe (zweite Stufe), wenn das
        billiger ist oder das Orderbuch nicht reicht. vorstufe: dict(ausbeute, zutaten[(item, menge)]). Gibt dict(kupfer, rest, selbst) zurueck."""
        if q <= 0:
            return dict(kupfer=0, rest=0, selbst=False)

        def f():
            x = self.einkauf(item, q)
            ah = dict(kupfer=x["kupfer"], rest=x["rest"], selbst=False)
            if not vorstufe or any(i not in self.pb for i, _ in vorstufe["zutaten"]):
                return ah
            n = -(-q // max(1, vorstufe["ausbeute"]))
            k, rest = 0, 0
            for i, m in vorstufe["zutaten"]:
                y = self.einkauf(i, n * m)
                k += y["kupfer"]
                rest += y["rest"]
            if rest:
                return ah
            if ah["rest"] or k < ah["kupfer"]:
                return dict(kupfer=k, rest=0, selbst=True)
            return ah
        return self._c("zutat", item, q, f)

    def sigma(self, item):
        """Streuung je Stueck bis zum Horizont (sigma_H); eine geschaetzte Streuung (ohne Tagesreihe) gilt schon als Ganzes."""
        pb = self.pb[item]
        s = pb.get("sigma") or 0
        return int(s if pb.get("sigma_geschaetzt") else s * self.f_sigma)
