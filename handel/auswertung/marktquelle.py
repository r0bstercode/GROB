"""Marktwerte ueber eine austauschbare Quelle (VT7e, doku\\Autonomie-Marktquelle-2026-12-01.md). Hier wird nur gelesen und gerechnet.

Je Item liefert die Marktquelle die Groessen, die die Auswertungen brauchen, jede mit Herkunft, Guete und Zeit:
  min    billigstes Angebot jetzt (Kupfer je Stueck)
  n      Anzahl Angebote jetzt
  akt    Preis des juengsten Stands (TSM: Marktwert dieses Scans; oeffentlich: 10. Perzentil der Angebote)
  mv14   Normalpreis ueber 14 Tage
  h60    Langzeitwert ueber 60 Tage
  N      die vorsichtigere der beiden: min(mv14, h60) (wie lager.Markt)
  rmv    Normalpreis der Region (nur TSM)
  vpt    Verkaeufe je Tag
  vq     Verkaufsquote (Anteil 0..1; mit Robs eigener Erfahrung als rechnen.Quote)

Herkunft: tsm | oeffentlich | scan | eigen | geschaetzt. Guete: gemessen | geschaetzt | fehlt. Ein fehlender Wert ist nie eine
Ausnahme, sondern ein Wert mit wert=None und guete 'fehlt' samt Grund.

Rangfolge je Groesse:
  1. TSM-Preisdatei, wenn ihr Stand frisch ist (dann genau die Werte wie lager.Markt, damit sich fuer Rob nichts aendert).
  2. Oeffentliche Marktquelle (oeff_*): Preise des juengsten Marktstands; Normalpreis und Langzeitwert aus dem eigenen
     Stundenverlauf (ab VERLAUF_AB_TAGE Tagen), sonst die Kennzahl des Anbieters, auf TSM geeicht (KALIB_*).
  3. Eigene AH-Scans des Addons (scan, scan_zeile).
  4. Ein alter TSM-Stand (Guete geschaetzt, Grund: alt).
Verkaufszahlen ohne TSM: Kennzahl des Anbieters geeicht, sonst verschwundene Angebote mit Abschlag, sonst eigene Verkaeufe;
immer 'geschaetzt'. Die Eichwerte sind am 01.12.2026 an Robs Daten gemessen (7.425 Items mit beiden Quellen).

ohne_tsm (Parameter oder [markt] ohne_tsm in den Einstellungen): rechnet, als gaebe es keine Preisdatei. Damit laesst sich
auf Robs Daten vergleichen (abgleich). Kennt die Datenbank keinen einzigen TSM-Stand, rechnet die Marktquelle von selbst ohne TSM
(ohne_tsm_wirksam); sobald es einen gibt, gelten wieder die Schalter.
"""

import math
import statistics
import time

from . import rechnen

HERKUENFTE = ("tsm", "oeffentlich", "scan", "eigen", "geschaetzt")
GUETEN = ("gemessen", "geschaetzt", "fehlt")
GROESSEN = ("min", "n", "akt", "mv14", "h60", "N", "rmv", "vpt", "vq")

# Wie lager.Markt.FELDER: Tag der Preisdatei -> (Tabelle, Spalten, Kurznamen)
TSM_FELDER = {
    "AUCTIONDB_NON_COMMODITY_DATA": ("preis_stunde", ("min_buyout", "num_auctions", "mv_recent"), ("min", "n", "akt")),
    "AUCTIONDB_NON_COMMODITY_SCAN_STAT": ("markt_stunde", ("market_value",), ("mv14",)),
    "AUCTIONDB_NON_COMMODITY_HISTORICAL": ("preis_tag", ("historical",), ("h60",)),
    "AUCTIONDB_REGION_STAT": ("preis_tag", ("region_market_value",), ("rmv",)),
    "AUCTIONDB_REGION_SALE": ("preis_tag", ("region_sale", "region_sold_per_day_t", "region_sale_percent_t"), ("rsale", "vpt_t", "vq_t")),
}
TSM_GROESSE = {"min": "min", "n": "n", "akt": "akt", "mv14": "mv14", "h60": "h60", "rmv": "rmv", "vpt": "vpt_t", "vq": "vq_t"}

# Frische: Stundenwerte der Preisdatei gelten 6 Stunden, Tageswerte 3 Tage. Aelter heisst: eine andere Quelle geht vor, wenn sie neuer ist.
TSM_FRISCH_STUNDE = 6 * 3600
TSM_FRISCH_TAG = 3 * 86400
TSM_STUNDENWERTE = ("min", "n", "akt", "mv14")
OEFF_ALT = 72 * 3600            # ein Marktstand der oeffentlichen Quelle gilt hoechstens so lange als "jetzt" (wie engine.preise.ALT_STUNDEN)
OEFF_FRISCH = 3 * 3600          # juenger: gemessen; aelter (bis OEFF_ALT): geschaetzt
KENNZAHL_ALT = 7 * 86400
SCAN_ALT = 72 * 3600
VERLAUF_AB_TAGE = 7             # ab so vielen Tagen eigenem Stundenverlauf rechnet das Programm Normal- und Langzeitwert selbst
VERLAUF_VOLL_TAGE = 14          # ab so vielen Tagen gilt ein Normalpreis als gemessen
EIGEN_VERKAUF_TAGE = 30

# Eichung an Robs Daten vom 01.12.2026 (doku\\Autonomie-Marktquelle-2026-12-01.md, Abschnitt 3):
KALIB_MV = 1.05                 # Kennzahl market_value des Anbieters liegt im Median 5 % ueber TSMs Normalpreis
KALIB_HV = 1.10                 # historical_value im Median 10 % ueber TSMs Langzeitwert
KALIB_VPT = 6.6                 # sold_per_day des Anbieters ist im Median 6,6-mal TSMs Regionsverkaeufe je Tag (Umlisten zaehlt mit)
KALIB_VERSCHWUNDEN = 8.0        # verschwundene Menge je Tag im Median 8-mal TSMs Regionsverkaeufe
# Verkaufsquote aus sold_per_day des Anbieters (roh): Median der TSM-Quote je Band, 7.425 Items.
VQ_BAENDER = ((1, 0.06), (3, 0.12), (10, 0.20), (30, 0.30), (100, 0.35), (300, 0.38), (1000, 0.41), (float("inf"), 0.59))
# Feiner mit den Angeboten des juengsten Marktstands (Paket B, 01.12.2026): Verhaeltnis sold_per_day / Auktionen in Baendern
# VQ_VERHAELTNIS. Viele Angebote bei wenig Absatz heisst: Das meiste laeuft ab (z. B. Eggscilloscope Prototype: 2 Verkaeufe auf 10
# Angebote, TSM 0,021, Band allein 0,12, hier 0,083). (Band, Verhaeltnisband) -> Median der TSM-Quote, nur Zellen mit mindestens 30
# Items (7.045 Items mit Angeboten); fehlt die Zelle oder gibt es keine Angebote, gilt das Band allein. Gegen TSM (abgleich, halbe-halbe
# geprueft): gleiche Chance-Klasse 3.139 -> 3.324 von 7.425 (42 % -> 45 %), mittlerer Fehler der Chance 0,128 -> 0,123, vq auf
# +-25 % 34,7 % -> 36,3 %; langsame Items (sold_per_day unter 3) seltener zu hoch (Haelften: 20 % -> 18 %, 19 % -> 12 %).
VQ_VERHAELTNIS = (0.1, 0.3, 1, 3)
VQ_ZELLEN = {(0, 0): 0.025, (0, 1): 0.06, (0, 2): 0.115, (1, 1): 0.083, (1, 2): 0.124, (1, 3): 0.189, (2, 1): 0.133, (2, 2): 0.174,
             (2, 3): 0.218, (2, 4): 0.234, (3, 1): 0.165, (3, 2): 0.232, (3, 3): 0.312, (3, 4): 0.368, (4, 2): 0.301, (4, 3): 0.338,
             (4, 4): 0.415, (5, 3): 0.431, (5, 4): 0.332, (6, 3): 0.466, (6, 4): 0.401, (7, 4): 0.588}

GRUND_TSM_FEHLT = "keine Verkaufszahlen der Region (TSM fehlt)"


class Wert:
    """Eine Groesse eines Items mit Herkunft, Guete, Zeit des Stands (Unix-Sekunden) und Grund (ein einfacher Satz oder None)."""

    __slots__ = ("wert", "herkunft", "guete", "zeit", "grund")

    def __init__(self, wert, herkunft=None, guete="fehlt", zeit=None, grund=None):
        self.wert, self.herkunft, self.zeit, self.grund = wert, herkunft, zeit, grund
        self.guete = "fehlt" if wert is None else guete

    def alter(self, jetzt):
        return None if self.zeit is None else max(0, jetzt - self.zeit)

    def als_dict(self):
        return dict(wert=self.wert, herkunft=self.herkunft, guete=self.guete, zeit=self.zeit, grund=self.grund)

    def __repr__(self):
        return "Wert(%r, %s, %s)" % (self.wert, self.herkunft, self.guete)


def FEHLT(grund):
    return Wert(None, None, "fehlt", None, grund)


def ohne_tsm_aus(konfig):
    """Der Schalter [markt] ohne_tsm (fehlt er, gilt False)."""
    try:
        return bool(konfig["markt"].get("ohne_tsm", False))
    except Exception:
        return False


def tsm_da(con, konfig):
    """Gibt es in der Datenbank ueberhaupt einen brauchbaren Stand der TSM-Preisdatei (ausgewertet, nicht abweichend) fuer unseren
    Realm oder unsere Region? Unabhaengig vom Wissensstand: Ein Nutzer mit TSM bleibt auch im Rueckblick bei den Schaltern."""
    try:
        markt = konfig["markt"]
        return con.execute("SELECT 1 FROM stand WHERE ausgewertet>0 AND abweichend=0 AND markt IN (?, ?) AND tag IN (%s) LIMIT 1"
                           % ",".join("?" * len(TSM_FELDER)), (markt["realm"], markt["region"]) + tuple(TSM_FELDER)).fetchone() is not None
    except Exception:
        return False


def ohne_tsm_wirksam(con, konfig):
    """Rechnet die Marktquelle ohne TSM? Ja mit dem Schalter [markt] ohne_tsm, und von selbst, wenn es keinen einzigen TSM-Stand gibt
    (der Normalfall eines Nutzers ohne TSM; sonst stuende ueberall "fehlt")."""
    return ohne_tsm_aus(konfig) or not tsm_da(con, konfig)


def erweitert(con, konfig):
    """Rechnet die Marktquelle mit mehr als der Preisdatei (ohne TSM oder [markt] ergaenzen)? False heisst: genau wie vor der Umstellung
    (Vorgaben mit TSM-Stand). Fuer Verbraucher, die sich nur dann anders verhalten duerfen."""
    from . import lager
    return ohne_tsm_wirksam(con, konfig) or lager.ergaenzen_aus(konfig)


def item_id(schluessel):
    """'i:123' oder 'i:123::...' -> 123 (Varianten teilen sich beim Anbieter die Nummer), sonst None."""
    try:
        return int(schluessel[2:].split("::")[0]) if schluessel.startswith("i:") else None
    except (TypeError, ValueError, AttributeError):
        return None


def _tabelle_da(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _stuecke(liste, n=500):
    liste = list(liste)
    for i in range(0, len(liste), n):
        yield liste[i:i + n]


def tageswerte(punkte):
    """Stundenpunkte [(zeit, preis)] -> {tag: Median der Preise des Tages} (Tag = zeit // 86400)."""
    je = {}
    for zeit, preis in punkte:
        if preis:
            je.setdefault(zeit // 86400, []).append(preis)
    return {t: statistics.median(v) for t, v in je.items()}


def normalpreis_14(tage, grenze):
    """14-Tage-Wert wie TSMs Normalpreis: Mittel der Tageswerte, juengere Tage staerker (Gewicht 14 fuer heute bis 1 vor 13 Tagen)."""
    heute = grenze // 86400
    s = g = 0
    for t, w in tage.items():
        alter = heute - t
        if 0 <= alter < 14:
            s += (14 - alter) * w
            g += 14 - alter
    return int(round(s / g)) if g else None


def langzeit_60(tage, grenze):
    """60-Tage-Wert wie TSMs Langzeitwert: gleich gewichtetes Mittel der Tageswerte der letzten 60 Tage."""
    heute = grenze // 86400
    v = [w for t, w in tage.items() if 0 <= heute - t < 60]
    return int(round(statistics.mean(v))) if v else None


def verschwunden_je_tag(punkte):
    """Rueckgaenge der gelisteten Menge zwischen Stundenpunkten (hoechstens 2 h Abstand), je Tag. punkte: [(zeit, menge)] aufsteigend.
    Ein Rueckgang ist gekauft ODER abgebrochen ODER abgelaufen; darum nur mit Abschlag (KALIB_VERSCHWUNDEN) eine Schaetzung."""
    if len(punkte) < 2:
        return None
    summe = 0
    for (za, ma), (zb, mb) in zip(punkte, punkte[1:]):
        if zb - za <= 2 * 3600 and ma is not None and mb is not None:
            summe += max(0, ma - mb)
    tage = (punkte[-1][0] - punkte[0][0]) / 86400
    return summe / tage if tage >= 0.5 else None


def vq_aus_absatz(sold_per_day, auktionen=None):
    """Verkaufsquote aus sold_per_day des Anbieters (roh) nach VQ_BAENDER; mit der Zahl der Angebote im juengsten Marktstand feiner
    nach VQ_ZELLEN (fehlt die Zelle oder sind keine Angebote bekannt, gilt das Band)."""
    band = next(i for i, (grenze, _) in enumerate(VQ_BAENDER) if sold_per_day < grenze)
    if auktionen:
        verh = sold_per_day / max(1, auktionen)
        stufe = next((i for i, g in enumerate(VQ_VERHAELTNIS) if verh < g), len(VQ_VERHAELTNIS))
        zelle = VQ_ZELLEN.get((band, stufe))
        if zelle is not None:
            return zelle
    return VQ_BAENDER[band][1]


class Marktquelle:
    """Alle Marktwerte zu einem Wissensstand. Einmal bauen, dann werte()/zeile() je Item oder viele() fuer eine ganze Liste.

    jetzt: Zeitpunkt fuer die Frische (Standard: bis oder die Uhr). bis: Wissensstand fuer den Rueckblick (nur, was das Programm bis
    dahin kannte; wie lager.Markt). ohne_tsm: None = aus den Einstellungen. ergaenzen: fehlt ein Wert in einem frischen TSM-Stand,
    nimmt die naechste Quelle ihn (False: genau wie lager.Markt vor der Umstellung, auch Luecken und alte Staende; die oeffentliche
    Quelle wird dann gar nicht gelesen). Mit ohne_tsm gilt ergaenzen immer.
    """

    def __init__(self, con, konfig, jetzt=None, bis=None, ohne_tsm=None, ergaenzen=True):
        self.con, self.konfig, self.bis = con, konfig, bis
        self.grenze = bis if bis is not None else (jetzt if jetzt is not None else int(time.time()))
        self.jetzt = jetzt if jetzt is not None else self.grenze
        # ohne_tsm None: Schalter aus den Einstellungen, und von selbst ohne TSM, wenn die Datenbank keinen einzigen TSM-Stand kennt
        self.ohne_tsm_von_selbst = ohne_tsm is None and not ohne_tsm_aus(konfig) and not tsm_da(con, konfig)
        self.ohne_tsm = (ohne_tsm_aus(konfig) or self.ohne_tsm_von_selbst) if ohne_tsm is None else bool(ohne_tsm)
        self.ergaenzen = ergaenzen
        self.erweitern = self.ohne_tsm or ergaenzen       # False: genau wie lager.Markt
        self.werte_tsm, self.zeit_tsm = {}, {}
        if not self.ohne_tsm:
            self._lies_tsm()
        self.nr = {z[0]: z[1] for z in con.execute("SELECT schluessel, nr FROM item_schluessel")}
        self.item = {z[0]: z for z in con.execute("SELECT item_nr, name, quality, max_stack, vendor_sell, vendor_buy, is_bop, class_id, texture FROM item")}
        self.eigen = self._eigen()
        self.markt, self.oeff_stand, self.oeff_preis, self.kennzahl = None, None, {}, {}
        if self.erweitern:
            self._lies_oeffentlich()    # streng (ergaenzen=False mit TSM): nur die Preisdatei, die oeffentliche Quelle wird nicht gelesen
        self._verlauf, self._scans, self._oeff_item, self._eigen_verkauft = {}, {}, {}, None
        self.zeit = self._zeiten()

    # ------------------------------------------------------------------ Laden (wenige Abfragen fuer alle Items)

    def _lies_tsm(self):
        realm, region = self.konfig["markt"]["realm"], self.konfig["markt"]["region"]
        grenze = self.bis if self.bis is not None else 1 << 62
        for tag, (tabelle, spalten, namen) in TSM_FELDER.items():
            markt = realm if "NON_COMMODITY" in tag else region
            s = self.con.execute("SELECT id, download_time FROM stand WHERE tag=? AND markt=? AND ausgewertet>0 AND abweichend=0 AND bekannt_seit<=? "
                                 "ORDER BY download_time DESC, id DESC LIMIT 1", (tag, markt, grenze)).fetchone()
            if s is None:
                continue
            for n in namen:
                self.zeit_tsm[n] = s["download_time"]
            for z in self.con.execute("SELECT item_nr, %s FROM %s WHERE stand_id=?" % (", ".join(spalten), tabelle), (s["id"],)):
                d = self.werte_tsm.setdefault(z[0], {})
                for i, n in enumerate(namen):
                    d[n] = z[i + 1]

    def _eigen(self):
        if self.bis is not None:
            return {}                   # wie lager.Markt: im Rueckblick keine Verkaeufe aus der Zukunft
        from . import lager
        return lager.eigene_einstellungen(self.con, self.konfig)

    def _lies_oeffentlich(self):
        """Juengster vollstaendiger Marktstand (Preise je Item) und juengste Kennzahl je Item, je eine Abfrage."""
        self.markt, self.oeff_stand, self.oeff_preis, self.kennzahl = None, None, {}, {}
        try:
            from ..sammler import oeffentlich
            self.markt = oeffentlich.markt_lokal(self.con, self.konfig)
        except Exception:
            self.markt = None
        if self.markt is None:
            return
        mid, g = self.markt["id"], self.grenze
        s = self.con.execute("SELECT MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND vollstaendig=1 AND quellzeit<=? AND bekannt_seit<=?", (mid, g, g)).fetchone()[0]
        self.oeff_stand = s
        if s is not None:
            # Die Punkte eines Stands tragen nicht alle dieselbe Zeit (am 01.12.2026: 5.699 Items 161 s vor der Quellzeit, 1.347 genau
            # darauf; im Stand 1796073836 lagen 5.829 Items gut eine Stunde davor). Darum je Item der juengste Punkt nach dem
            # vorigen Stand, wie marktdaten.stand_fenster; ohne vorigen Stand die Stunde davor.
            vor = self.con.execute("SELECT MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND quellzeit<?", (mid, s - 5)).fetchone()[0]
            von = vor + 5 if vor is not None else s - 3600
            for z in self.con.execute("SELECT item_id, zeit, min_unit, p10_unit, auktionen, menge FROM oeff_preis WHERE markt_id=? AND aufloesung='h' "
                                      "AND zeit>? AND zeit<=? AND bekannt_seit<=? ORDER BY zeit", (mid, von, s + 5, g)):
                self.oeff_preis[z[0]] = tuple(z)
        for z in self.con.execute(
                "SELECT k.item_id, k.zeit, k.market_value, k.historical_value, k.sold_per_day, k.days_seen FROM oeff_kennzahl k JOIN "
                "(SELECT item_id, MAX(zeit) z FROM oeff_kennzahl WHERE markt_id=? AND zeit<=? AND bekannt_seit<=? GROUP BY item_id) l "
                "ON l.item_id=k.item_id AND l.z=k.zeit WHERE k.markt_id=?", (mid, g, g, mid)):
            self.kennzahl[z[0]] = tuple(z)

    def vorladen(self, schluessel):
        """Laedt Stundenverlauf, Scans und Stammdaten des Anbieters fuer viele Items auf einmal (statt je Item eine Abfrage)."""
        ids = {item_id(s) for s in schluessel} - {None}
        neu = ids - set(self._verlauf)
        if neu and self.markt is not None:
            seit = self.grenze - 60 * 86400
            for i in neu:
                self._verlauf[i] = []
            if len(neu) > 2000:
                zeilen = self.con.execute("SELECT item_id, zeit, p10_unit, menge FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit>? AND zeit<=? "
                                          "AND bekannt_seit<=? ORDER BY item_id, zeit", (self.markt["id"], seit, self.grenze, self.grenze))
                for z in zeilen:
                    if z[0] in neu:
                        self._verlauf[z[0]].append((z[1], z[2], z[3]))
            else:
                for teil in _stuecke(sorted(neu)):
                    for z in self.con.execute("SELECT item_id, zeit, p10_unit, menge FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit>? AND zeit<=? "
                                              "AND bekannt_seit<=? AND item_id IN (%s) ORDER BY item_id, zeit" % ",".join("?" * len(teil)),
                                              (self.markt["id"], seit, self.grenze, self.grenze) + tuple(teil)):
                        self._verlauf[z[0]].append((z[1], z[2], z[3]))
        elif neu:
            for i in neu:
                self._verlauf[i] = []
        offen = [s for s in schluessel if s not in self._scans]
        for s in offen:
            self._scans[s] = []
        if offen and _tabelle_da(self.con, "scan"):
            for teil in _stuecke(offen):
                for z in self.con.execute("SELECT s.id, s.item, s.zeit, z.preis, z.menge, z.eigene FROM scan s JOIN scan_zeile z ON z.scan_id=s.id "
                                          "WHERE s.zeit>? AND s.zeit<=? AND COALESCE(s.bekannt_seit, s.zeit)<=? AND s.item IN (%s) ORDER BY s.zeit, s.id, z.preis"
                                          % ",".join("?" * len(teil)), (self.grenze - 14 * 86400, self.grenze, self.grenze) + tuple(teil)):
                    lst = self._scans[z[1]]
                    if not lst or lst[-1][0] != z[0]:
                        lst.append((z[0], z[2], []))
                    if not z[5]:
                        lst[-1][2].append((z[3], z[4]))
        fehlen = [i for i in ids if i not in self._oeff_item]
        for i in fehlen:
            self._oeff_item[i] = None
        if fehlen and _tabelle_da(self.con, "oeff_item"):
            for teil in _stuecke(fehlen):
                for z in self.con.execute("SELECT item_id, name, sell_price, purchase_price FROM oeff_item WHERE item_id IN (%s)" % ",".join("?" * len(teil)), tuple(teil)):
                    self._oeff_item[z[0]] = tuple(z)

    def _eigene_verkaeufe(self):
        """Selbst verkaufte Stueck je Item in den letzten EIGEN_VERKAUF_TAGE Tagen (Buchhaltung), einmal fuer alle Items."""
        if self._eigen_verkauft is None:
            self._eigen_verkauft = {}
            try:
                for z in self.con.execute("SELECT item, SUM(quantity) FROM buchung WHERE realm=? AND art='verkauf' AND source='Auction' AND fehlt_seit IS NULL "
                                          "AND time>? AND time<=? GROUP BY item", (self.konfig["markt"]["tsm_realm"], self.grenze - EIGEN_VERKAUF_TAGE * 86400, self.grenze)):
                    for k in {z[0], z[0].split("::")[0]}:
                        self._eigen_verkauft[k] = self._eigen_verkauft.get(k, 0) + z[1]
            except Exception:
                pass
        return self._eigen_verkauft

    def _zeiten(self):
        """Wie lager.Markt.zeit (Kurzname -> Zeit des Stands); ohne TSM die Zeit des oeffentlichen Marktstands bzw. der Kennzahlen."""
        z = dict(self.zeit_tsm)
        if not self.erweitern:
            return z
        if self.oeff_stand is not None:
            for n in ("min", "n", "akt"):
                if n not in z or not self._tsm_frisch(n):
                    z[n] = max(z.get(n) or 0, self.oeff_stand)
        if self.kennzahl:
            k = max(v[1] for v in self.kennzahl.values())
            for n in ("mv14", "h60", "vpt_t", "vq_t"):
                if n not in z or not self._tsm_frisch(n):
                    z[n] = max(z.get(n) or 0, k)
        return z

    # ------------------------------------------------------------------ Quellen je Groesse

    def _tsm_frisch(self, n):
        t = self.zeit_tsm.get(n)
        if t is None:
            return False
        return self.jetzt - t <= (TSM_FRISCH_STUNDE if n in TSM_STUNDENWERTE else TSM_FRISCH_TAG)

    def _tsm(self, nr, groesse):
        """TSM-Wert einer Groesse: (Wert oder None, frisch)."""
        n = TSM_GROESSE[groesse]
        w = self.werte_tsm.get(nr, {}).get(n) if nr is not None else None
        if w is None:
            return None, self._tsm_frisch(n)
        if groesse in ("vpt", "vq"):
            w = w / 1000
        frisch = self._tsm_frisch(n)
        grund = None if frisch else "Preisdatei (TSM) ist %s alt" % _dauer(self.jetzt - self.zeit_tsm[n])
        return Wert(w, "tsm", "gemessen" if frisch else "geschaetzt", self.zeit_tsm[n], grund), frisch

    def _oeff_jetzt(self, iid, groesse):
        z = self.oeff_preis.get(iid)
        if z is None:
            return None
        wert = {"min": z[2], "akt": z[3], "n": z[4]}[groesse]
        if wert is None or self.grenze - z[1] > OEFF_ALT:
            return None
        frisch = self.jetzt - z[1] <= OEFF_FRISCH
        return Wert(wert, "oeffentlich", "gemessen" if frisch else "geschaetzt", z[1], None if frisch else "Marktstand ist %s alt" % _dauer(self.jetzt - z[1]))

    def _oeff_lang(self, iid, groesse):
        """mv14 oder h60 aus der oeffentlichen Quelle: eigener Stundenverlauf ab VERLAUF_AB_TAGE Tagen, sonst die geeichte Kennzahl."""
        pkt = self._verlauf.get(iid)
        if pkt is None:
            self.vorladen(["i:%d" % iid])
            pkt = self._verlauf.get(iid, [])
        if pkt:
            tage_spanne = (pkt[-1][0] - pkt[0][0]) / 86400
            if tage_spanne >= VERLAUF_AB_TAGE:
                tage = tageswerte([(p[0], p[1]) for p in pkt])
                w = normalpreis_14(tage, self.grenze) if groesse == "mv14" else langzeit_60(tage, self.grenze)
                if w:
                    # Ab 14 Tagen gilt auch der Langzeitwert als gemessen (60 Tage hat kaum ein Verlauf; Abweichung im Dokument).
                    voll = tage_spanne >= VERLAUF_VOLL_TAGE
                    grund = None if voll else "Preisverlauf erst %d von %d Tagen" % (int(tage_spanne), VERLAUF_VOLL_TAGE)
                    return Wert(w, "oeffentlich", "gemessen" if voll else "geschaetzt", pkt[-1][0], grund)
        k = self.kennzahl.get(iid)
        if k is None or self.grenze - k[1] > KENNZAHL_ALT:
            return None
        roh = k[2] if groesse == "mv14" else k[3]
        if not roh:
            return None
        w = int(round(roh / (KALIB_MV if groesse == "mv14" else KALIB_HV)))
        tage = k[5] or 0
        gut = groesse == "mv14" and tage >= VERLAUF_VOLL_TAGE
        return Wert(w, "oeffentlich", "gemessen" if gut else "geschaetzt", k[1],
                    None if gut else "Wert des Marktanbieters, auf TSM geeicht%s" % (" (%d Tage gesehen)" % tage if tage else ""))

    def _scan_wert(self, schluessel, groesse):
        lst = self._scans.get(schluessel)
        if lst is None:
            self.vorladen([schluessel])
            lst = self._scans.get(schluessel, [])
        if not lst:
            return None
        if groesse in ("min", "n", "akt"):
            sid, zeit, zeilen = lst[-1]
            if self.grenze - zeit > SCAN_ALT:
                return None
            if groesse == "n":
                return Wert(len(zeilen), "scan", "gemessen", zeit, "Preisstufen deiner letzten Prüfung am AH")
            if not zeilen:
                return None
            w = zeilen[0][0] if groesse == "min" else _p10(zeilen)
            return Wert(w, "scan", "gemessen", zeit, None)
        # mv14/h60 aus wenigen eigenen Pruefungen: immer geschaetzt
        tage = tageswerte([(zeit, _p10(zeilen)) for _, zeit, zeilen in lst if zeilen])
        w = normalpreis_14(tage, self.grenze) if groesse == "mv14" else langzeit_60(tage, self.grenze)
        if not w:
            return None
        return Wert(w, "scan", "geschaetzt", lst[-1][1], "aus %d eigenen Prüfungen am AH an %d Tagen" % (len(lst), len(tage)))

    def _absatz(self, schluessel, iid):
        """Verkaeufe je Tag ohne frische TSM-Zahl: Anbieter geeicht, sonst verschwundene Angebote, sonst eigene Verkaeufe."""
        k = self.kennzahl.get(iid) if iid is not None else None
        if k is not None and k[4] is not None and self.grenze - k[1] <= KENNZAHL_ALT:
            return Wert(round(k[4] / KALIB_VPT, 3), "oeffentlich", "geschaetzt", k[1], "Verkaufszahl geschätzt aus Angeboten: " + GRUND_TSM_FEHLT)
        if iid is not None:
            if iid not in self._verlauf:
                self.vorladen([schluessel])
            pkt = self._verlauf.get(iid, [])
            v = verschwunden_je_tag([(p[0], p[2]) for p in pkt])
            if v is not None:
                return Wert(round(v / KALIB_VERSCHWUNDEN, 3), "oeffentlich", "geschaetzt", pkt[-1][0], "aus verschwundenen Angeboten mit Abschlag: " + GRUND_TSM_FEHLT)
        eigen = self._eigene_verkaeufe()
        stueck = eigen.get(schluessel) or eigen.get(schluessel.split("::")[0])
        if stueck:
            return Wert(round(stueck / EIGEN_VERKAUF_TAGE, 3), "eigen", "geschaetzt", self.grenze,
                        "nur deine eigenen Verkäufe der letzten %d Tage (Untergrenze)" % EIGEN_VERKAUF_TAGE)
        return None

    def _quote(self, schluessel, iid):
        """Verkaufsquote ohne frische TSM-Zahl: aus der Kennzahl des Anbieters nach Baendern (geschaetzt)."""
        k = self.kennzahl.get(iid) if iid is not None else None
        if k is not None and k[4] is not None and self.grenze - k[1] <= KENNZAHL_ALT:
            z = self.oeff_preis.get(iid)
            auktionen = z[4] if z is not None and self.grenze - z[1] <= OEFF_ALT else None
            return Wert(vq_aus_absatz(k[4], auktionen), "oeffentlich", "geschaetzt", k[1], "Verkaufschance geschätzt: " + GRUND_TSM_FEHLT)
        return None

    # ------------------------------------------------------------------ Ergebnis je Item

    def werte(self, schluessel):
        """Alle Groessen eines Items: {groesse: Wert}. Nie eine Ausnahme; was fehlt, hat guete 'fehlt' und einen Grund."""
        nr = self.nr.get(schluessel)
        iid = item_id(schluessel)
        aus = {}
        for g in ("min", "n", "akt", "mv14", "h60", "rmv", "vpt", "vq"):
            aus[g] = self._waehle(schluessel, nr, iid, g)
        # Robs eigene Einstellungen tragen die Quote (rechnen.Quote), wie in lager.Markt
        eigen = self.eigen.get(schluessel) or self.eigen.get(schluessel.split("::")[0])
        vq = aus["vq"]
        if eigen and vq.wert is not None:
            vq.wert = rechnen.Quote(vq.wert, eigen[0], eigen[1])
        elif eigen and vq.wert is None and self.erweitern and rechnen.eigene_chance(eigen[0], eigen[1]) is not None:
            aus["vq"] = Wert(rechnen.Quote(eigen[0] / (eigen[0] + eigen[1]), eigen[0], eigen[1]), "eigen", "gemessen", self.grenze,
                             "deine eigene Verkaufsquote aus %d Angeboten" % (eigen[0] + eigen[1]))
        kandidaten = [w for w in (aus["mv14"], aus["h60"]) if w.wert]
        if kandidaten:
            klein = min(kandidaten, key=lambda w: w.wert)
            guete = "gemessen" if all(w.guete == "gemessen" for w in kandidaten) else "geschaetzt"
            grund = next((w.grund for w in kandidaten if w.grund), None)
            aus["N"] = Wert(klein.wert, klein.herkunft, guete, klein.zeit, grund)
        else:
            aus["N"] = FEHLT("kein Normalpreis bekannt")
        return aus

    def _waehle(self, schluessel, nr, iid, g):
        alt = None
        if not self.ohne_tsm:
            w, frisch = self._tsm(nr, g)
            if not self.erweitern:
                # streng: genau lager.Markt vor der Umstellung, auch bei altem Stand (Guete dann 'geschaetzt') und bei Luecken
                if w is not None:
                    return w
                return FEHLT("nicht im Stand der Preisdatei" if TSM_GROESSE[g] in self.zeit_tsm else "keine Preisdatei (TSM)")
            if w is not None and frisch:
                return w
            alt = w
        if g == "rmv":
            return alt or FEHLT("Normalpreis der Region gibt es nur aus der Preisdatei (TSM)")
        kandidat = None
        if iid is not None:
            if g in ("min", "n", "akt"):
                kandidat = self._oeff_jetzt(iid, g)
            elif g in ("mv14", "h60"):
                kandidat = self._oeff_lang(iid, g)
        if kandidat is None and g == "vpt":
            kandidat = self._absatz(schluessel, iid)
        if kandidat is None and g == "vq":
            kandidat = self._quote(schluessel, iid)
        if kandidat is None and g in ("min", "n", "akt", "mv14", "h60"):
            kandidat = self._scan_wert(schluessel, g)
        if kandidat is not None and "::" in schluessel and kandidat.herkunft == "oeffentlich":
            kandidat.guete = "geschaetzt"
            kandidat.grund = kandidat.grund or "Wert der Grundform (Varianten teilt sich der Marktanbieter)"
        if alt is not None and (kandidat is None or (alt.zeit or 0) > (kandidat.zeit or 0)):
            return alt                  # alter TSM-Stand, aber neuer als alles andere
        if kandidat is not None:
            return kandidat
        return FEHLT({"vpt": "keine Verkaufszahlen bekannt", "vq": "keine Verkaufsquote bekannt"}.get(g, "kein Preis bekannt"))

    def zeile(self, schluessel):
        """Wie lager.Markt.zeile (dieselben Schluessel, dieselben Werte bei frischer Preisdatei), dazu herkunft, guete, grund und zeiten
        je Groesse. Damit laesst sich lager.Markt in Welle 2 ohne Aenderung der Verbraucher auf die Marktquelle stellen."""
        nr = self.nr.get(schluessel)
        i = self.item.get(nr)
        w = self.werte(schluessel)
        o = None
        if self.erweitern and (i is None or not i["name"]):
            iid = item_id(schluessel)
            if iid is not None and iid not in self._oeff_item:
                self.vorladen([schluessel])
            o = self._oeff_item.get(iid) if iid is not None else None
        name = i["name"] if i and i["name"] else (o[1] if o and o[1] else schluessel)
        aus = dict(item=schluessel, name=name, qualitaet=i["quality"] if i else None,
                   stapel=i["max_stack"] if i else None, H=max(0, i["vendor_sell"] or 0) if i else max(0, (o[2] if o else 0) or 0),
                   HE=i["vendor_buy"] if i else (o[3] if o else None),
                   klasse=i["class_id"] if i else None, bop=bool(i["is_bop"]) if i else False, textur=i["texture"] if i else None)
        for g in ("min", "n", "akt", "mv14", "h60", "rmv", "vpt", "vq", "N"):
            aus[g] = w[g].wert
        eigen = self.eigen.get(schluessel) or self.eigen.get(schluessel.split("::")[0])
        aus["quote_eigen"] = eigen
        aus["im_stand"] = aus["min"] is not None or aus["n"] is not None
        aus["herkunft"] = {g: w[g].herkunft for g in GROESSEN}
        aus["guete"] = {g: w[g].guete for g in GROESSEN}
        aus["grund"] = {g: w[g].grund for g in GROESSEN if w[g].grund}
        aus["zeiten"] = {g: w[g].zeit for g in GROESSEN}
        return aus

    def viele(self, schluessel, als="werte"):
        """Massenabfrage: {schluessel: werte(...)} (als='zeile': zeile(...)). Laedt Verlauf und Scans fuer alle Items in wenigen Abfragen."""
        schluessel = list(dict.fromkeys(schluessel))
        if self.erweitern:
            # Verlauf und Scans nur fuer Items, die die frische Preisdatei nicht ganz abdeckt
            self.vorladen([s for s in schluessel if self.ohne_tsm or not self._tsm_deckt(s)])
        f = self.zeile if als == "zeile" else self.werte
        return {s: f(s) for s in schluessel}

    def _tsm_deckt(self, schluessel):
        nr = self.nr.get(schluessel)
        for g in ("min", "akt", "mv14", "h60", "vpt", "vq"):
            w, frisch = self._tsm(nr, g)
            if w is None or not frisch:
                return False
        return True


def _p10(zeilen):
    """10. Perzentil nach Menge aus [(preis, menge)] aufsteigend."""
    gesamt = sum(m for _, m in zeilen)
    if gesamt <= 0:
        return zeilen[0][0] if zeilen else None
    ziel, summe = max(1, math.ceil(gesamt * 0.10)), 0
    for preis, menge in zeilen:
        summe += menge
        if summe >= ziel:
            return preis
    return zeilen[-1][0]


def _dauer(sekunden):
    if sekunden < 2 * 3600:
        return "%d Minuten" % (sekunden // 60)
    if sekunden < 2 * 86400:
        return "%d Stunden" % (sekunden // 3600)
    return "%d Tage" % (sekunden // 86400)


# ---------------------------------------------------------------------- Abgleich: TSM gegen Ersatz auf denselben Daten

def _verteilung(paare):
    r = sorted(a / b for a, b in paare if a and b and a > 0 and b > 0)
    if not r:
        return dict(n=0)
    q = lambda p: r[min(len(r) - 1, int(p * len(r)))]
    return dict(n=len(r), median=round(statistics.median(r), 3), p10=round(q(0.10), 3), p90=round(q(0.90), 3),
                in_10=round(sum(1 for x in r if 0.9 <= x <= 1.1) / len(r), 3), in_25=round(sum(1 for x in r if 0.8 <= x <= 1.25) / len(r), 3),
                faktor_2=round(sum(1 for x in r if 0.5 <= x <= 2) / len(r), 3))


def _spearman(paare):
    p = [(a, b) for a, b in paare if a is not None and b is not None]
    if len(p) < 3:
        return None

    def rang(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0] * len(v)
        for k, i in enumerate(o):
            r[i] = k
        return r
    ra, rb = rang([x[0] for x in p]), rang([x[1] for x in p])
    m = (len(p) - 1) / 2
    c = sum((x - m) * (y - m) for x, y in zip(ra, rb))
    v = math.sqrt(sum((x - m) ** 2 for x in ra) * sum((y - m) ** 2 for y in rb))
    return round(c / v, 3) if v else None


def abgleich(con, konfig, jetzt=None, schluessel=None):
    """Vergleicht je Item die Werte mit TSM gegen die Werte ohne TSM (gleiche Datenbank, gleicher Zeitpunkt).

    Gibt dict(items, groessen{groesse: Verteilung des Verhaeltnisses ersatz/tsm}, vpt_rang (Spearman), chance_gleich, herkunft_ohne_tsm)
    zurueck. Verteilung: n, median, p10, p90, in_10/in_25 (Anteil innerhalb +-10 % / +-25 %), faktor_2.
    """
    mit = Marktquelle(con, konfig, jetzt=jetzt, ohne_tsm=False, ergaenzen=False)
    ohne = Marktquelle(con, konfig, jetzt=jetzt, ohne_tsm=True)
    if schluessel is None:
        schluessel = [s for s, nr in mit.nr.items() if nr in mit.werte_tsm and "::" not in s]
    a, b = mit.viele(schluessel), ohne.viele(schluessel)
    paare = {g: [] for g in ("min", "akt", "mv14", "h60", "N", "vpt", "vq")}
    herkunft, chance_gleich, chance_n, chance_fehler = {}, 0, 0, []
    for s in schluessel:
        for g in paare:
            t, e = a[s][g], b[s][g]
            if t.herkunft == "tsm" and t.wert is not None and e.wert is not None:
                paare[g].append((float(e.wert), float(t.wert)))
        for g in GROESSEN:
            h = b[s][g].herkunft or "fehlt"
            herkunft.setdefault(g, {})[h] = herkunft.setdefault(g, {}).get(h, 0) + 1
        t, e = a[s]["vq"], b[s]["vq"]
        if t.herkunft == "tsm" and t.wert is not None and e.wert is not None:
            chance_n += 1
            ct, ce = rechnen.chance(t.wert), rechnen.chance(e.wert)
            chance_gleich += ct == ce
            chance_fehler.append(abs(ct - ce))
    return dict(items=len(schluessel), groessen={g: _verteilung(p) for g, p in paare.items()},
                vpt_rang=_spearman([(math.log(x + 0.01), math.log(y + 0.01)) for x, y in paare["vpt"]]),
                chance_gleich=(chance_gleich, chance_n), chance_fehler=round(statistics.mean(chance_fehler), 3) if chance_fehler else None,
                herkunft_ohne_tsm=herkunft)
