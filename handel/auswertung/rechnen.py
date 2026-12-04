"""Rechenkern nach Plan 7.2. Alles in ganzen Kupfer und fuer das ganze Geschaeft, nie je Stueck mal Menge.

Gemessen (doku\\Erkundung.md): Einstellgebuehr = Haendlerpreis x Menge x 2,5 % je Stunde, abgerundet, mindestens 1 Kupfer.
Belegt an einer Abrechnung vom 29.11.2026 (doku\\M0-Fotos\\A4-...): 5 % Provision vom Bruttoerloes, auf ganze Kupfer abgerundet;
die Einstellgebuehr kommt beim Verkauf zurueck. 1 g 50 s 95 c Preis, 7 s 54 c Provision, 5 s 87 c Gebuehr zurueck, 1 g 49 s 28 c ausgezahlt.
"""

from collections import deque

LAUFZEITEN = (2, 8, 24)
PROVISION_PROZENT = 5

# Verkaufschance je Einstellung nach regionaler Verkaufsquote, aus Robs Buchungen (Plan 7.2). Obergrenze der Klasse, Chance p.
CHANCE = ((0.10, 0.17), (0.25, 0.45), (0.40, 0.67), (0.60, 0.79), (float("inf"), 0.93))

# Erzielbarer Verkaufspreis im Verhaeltnis zum Normalpreis (Plan 7.1)
S_NIEDRIG, S_MITTEL, S_HOCH = 0.85, 0.95, 1.02


def gebuehr(haendlerpreis, menge, stunden):
    """Einstellgebuehr D fuer den ganzen Posten."""
    if stunden not in LAUFZEITEN:
        raise ValueError("Laufzeit muss 2, 8 oder 24 Stunden sein")
    return max(1, (int(haendlerpreis or 0) * int(menge) * stunden * 25) // 1000)


def netto_aus_brutto(brutto):
    """Erloes nach Provision: 5 % vom Bruttoerloes, genau einmal. Das Spiel rundet die Provision auf ganze Kupfer ab (Beleg A4)."""
    return brutto - (brutto * PROVISION_PROZENT) // 100


EIGEN_AB = 5      # ab so vielen eigenen Einstellungen eines Items (verkauft plus abgelaufen) gilt Robs eigene Quote


class Quote(float):
    """Die regionale Verkaufsquote eines Items, die zusaetzlich Robs eigene Erfahrung traegt.

    Als Zahl bleibt sie die regionale Quote; alle Schwellen (Ladenhueter, Halten) rechnen damit weiter. chance() nimmt aber
    die eigene Verkaufschance p, wenn es sie gibt: Wer einen Helm fuenfmal verkauft und fuenfmal ablaufen sah, weiss mehr
    als die Klassentabelle. verkauft und abgelaufen zaehlen Einstellungen laut TSM-Buchhaltung.
    """

    def __new__(cls, regional, verkauft, abgelaufen):
        q = super().__new__(cls, regional)
        q.verkauft, q.abgelaufen = verkauft, abgelaufen
        q.p = eigene_chance(verkauft, abgelaufen)
        return q

    def __reduce__(self):
        """Fuer copy.deepcopy (rechenlauf.gemerkt mit kopie) und pickle: dieselbe Quote mit derselben eigenen Erfahrung."""
        return Quote, (float(self), self.verkauft, self.abgelaufen)


def eigene_chance(verkauft, abgelaufen):
    """Robs eigene Verkaufschance je Einstellung, oder None bei weniger als EIGEN_AB Einstellungen. Geglaettet mit einem
    gedachten Verkauf und einem gedachten Ablauf, damit fuenf von fuenf nicht als sicher gilt: (verkauft + 1) / (n + 2)."""
    n = verkauft + abgelaufen
    if n < EIGEN_AB:
        return None
    return (verkauft + 1) / (n + 2)


def chance(vq):
    """Verkaufschance p je Einstellung fuer eine Verkaufsquote (Anteil 0..1). Traegt die Quote Robs eigene Erfahrung, gilt die."""
    if isinstance(vq, Quote) and vq.p is not None:
        return vq.p
    for grenze, p in CHANCE:
        if vq < grenze:
            return p
    return CHANCE[-1][1]


def fehlversuche(vq):
    """Erwartete Fehlversuche je Verkauf: R = (1 - p) / p."""
    p = chance(vq)
    return (1 - p) / p


def erwartetes_netto(menge, stueckpreis, vq, haendlerpreis, stunden=24):
    """Erwarteter Nettoerloes eines Postens: abgerundet(Menge x S x 0,95) - R x D. Gibt (netto, D, verlorene Gebuehren) zurueck."""
    d = gebuehr(haendlerpreis, menge, stunden)
    verloren = int(round(fehlversuche(vq) * d))
    return netto_aus_brutto(int(menge * stueckpreis)) - verloren, d, verloren


def laufzeit(menge, stueckpreis, vq, haendlerpreis):
    """Startregel aus Plan 7.7: 24 Stunden; 8 Stunden, wenn die Gebuehr fuer 24 Stunden ueber 10 % des erwarteten Nettoerloeses liegt."""
    netto, d, _ = erwartetes_netto(menge, stueckpreis, vq, haendlerpreis, 24)
    return 8 if netto <= 0 or d * 10 > netto else 24


class Posten:
    """Eine Ware mit ihren Kaeufen und Verkaeufen. Aeltester Einkauf wird zuerst ausgebucht.

    Einstand unbekannter Herkunft wird nicht geraten: Dann bleibt der Gewinn dieser Stueck offen.
    """

    def __init__(self):
        self.lose = deque()            # [menge, kupfer] je Kauf
        self.erloes = 0                # Nettoerloes aller Verkaeufe
        self.einstand_verkauft = 0     # ausgebuchter Einstand
        self.verkauft = 0
        self.verkauft_ohne_einstand = 0
        self.erloes_ohne_einstand = 0
        self.verlorene_gebuehren = 0
        self.porto = 0

    def kaufe(self, menge, kupfer_gesamt):
        if menge > 0:
            self.lose.append([menge, kupfer_gesamt])

    def verkaufe_netto(self, menge, netto_gesamt):
        """Bucht einen Verkauf mit dem Betrag, der wirklich ankam (so bucht TSM)."""
        self.erloes += netto_gesamt
        self.verkauft += menge
        rest = menge
        while rest > 0 and self.lose:
            los = self.lose[0]
            nimm = min(rest, los[0])
            anteil = los[1] * nimm // los[0] if nimm < los[0] else los[1]
            self.einstand_verkauft += anteil
            los[0] -= nimm
            los[1] -= anteil
            rest -= nimm
            if los[0] == 0:
                self.lose.popleft()
        if rest > 0:
            self.verkauft_ohne_einstand += rest
            self.erloes_ohne_einstand += netto_gesamt * rest // menge

    def verkaufe_brutto(self, menge, brutto_gesamt):
        self.verkaufe_netto(menge, netto_aus_brutto(brutto_gesamt))

    def verliere_gebuehr(self, kupfer):
        self.verlorene_gebuehren += kupfer

    @property
    def bestand(self):
        return sum(l[0] for l in self.lose)

    @property
    def einstand_bestand(self):
        return sum(l[1] for l in self.lose)

    @property
    def gewinn_offen(self):
        """True, wenn fuer verkaufte Stueck kein Einstand bekannt ist."""
        return self.verkauft_ohne_einstand > 0

    @property
    def realisierter_gewinn(self):
        """Nettoerloes - Einstand der verkauften Menge - verlorene Gebuehren - Porto. Nur fuer Stueck mit bekanntem Einstand."""
        return (self.erloes - self.erloes_ohne_einstand) - self.einstand_verkauft - self.verlorene_gebuehren - self.porto


def kaufbare_menge(orderbuch, preisgrenze, wunsch):
    """Wie viele Stueck eine Order hoechstens umfassen darf (Abnahmefall 2).

    orderbuch: Liste (stueckpreis, menge) aus einer Pruefung am AH, oder None, wenn es keine gibt.
    Ohne Pruefung ist nur ein Stueck gesichert. Mit Pruefung zaehlen nur Stueck bis zur Preisgrenze.
    """
    if wunsch <= 0:
        return 0
    if orderbuch is None:
        return 1
    da = sum(m for p, m in orderbuch if p <= preisgrenze)
    return min(wunsch, da)
