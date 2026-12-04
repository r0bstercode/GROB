"""Lagerverkauf (S1) und Herstellen aus dem Lager (S2) nach Plan 7.4 und 7.7. Hier wird nur gelesen und gerechnet.

Jede Empfehlung traegt die Zahlen, aus denen sie entstand ("warum"), mit Markt, Einheit und Zeit des Stands.
Kaufempfehlungen gibt es hier nicht.
"""

import copy
import math
import re

from .. import abfragen, rechenlauf
from . import marktquelle, rechnen

MIN_POSTENWERT = 2000          # Regel 5: Posten unter 20 Silber
HALTEN_UNTER = 0.85            # Regel 6: akt < 0,85 x N
HALTEN_AB_VQ = 0.40
PREIS_BAND = (0.85, 1.15)      # ohne Pruefung am AH: akt nur in diesem Band um N als Preis nehmen
ANTEIL_TAGESMENGE = 0.25       # je Einstellung hoechstens 25 % der regionalen Tageszahl
SCAN_GUELTIG = 3600            # eine Handeingabe gilt eine Stunde
# Mit geprueftem Orderbuch: knapp unter dem billigsten fremden Angebot, auch wenn der Markt ueber dem Ueblichen steht.
# Gekappt wird erst hier, als Schutz vor einem einzelnen ueberteuerten Angebot (Entscheidung vom 29.11.2026, von Rob uebertragen).
OBERGRENZE_MIT_SCAN = 1.5
S2_MIN_VORTEIL = 10000         # 1 g
S2_MIN_VQ = 0.25
S2_MIN_VPT = 1.0


def eigene_einstellungen(con, konfig):
    """Robs eigene Auktionen je Item laut TSM-Buchhaltung: item -> (verkaufte Einstellungen, abgelaufene Einstellungen).

    Ein Verkauf ist eine Buchung, ein Ablauf eine abgelaufene Auktion (Stueck durch Stapelgroesse). Abgebrochene zaehlen nicht:
    Das war Robs Entscheidung und sagt nichts ueber die Nachfrage. Varianten ('i:1::2:3') zaehlen zusaetzlich bei ihrer Grundform.
    """
    realm = konfig["markt"]["tsm_realm"]
    aus = {}

    def zaehle(item, stelle, n):
        for k in {item, item.split("::")[0]}:
            e = aus.setdefault(k, [0, 0])
            e[stelle] += n
    try:
        for z in con.execute("SELECT item, COUNT(*) FROM buchung WHERE realm=? AND art='verkauf' AND source='Auction' AND fehlt_seit IS NULL GROUP BY item", (realm,)):
            zaehle(z[0], 0, z[1])
        for z in con.execute("SELECT item, stack_size, quantity FROM auktion_ende WHERE realm=? AND art='abgelaufen' AND fehlt_seit IS NULL", (realm,)):
            zaehle(z[0], 1, max(1, z[2] // max(1, z[1])))
    except Exception:
        return {}                 # Datenbank ohne Buchhaltung
    return {k: tuple(v) for k, v in aus.items()}


def einstand_bestand(con, konfig, mengen):
    """Was Rob fuer das bezahlt hat, was im Lager liegt: item -> dict(stueck, kupfer, je_stueck). mengen: item -> Stueck im Bestand.

    Grundlage sind die Einkaeufe am AH laut TSM-Buchhaltung, die noch nicht wieder verkauft sind (bilanz.offene_lose).
    Dem Bestand gehoeren die juengsten davon, bis er gedeckt ist: Aelteres ist eher verarbeitet oder verbraucht, und das
    weiss die Buchhaltung nicht. stueck kann kleiner sein als der Bestand; der Rest ist gefunden, gefarmt oder von frueher,
    und sein Einstand bleibt unbekannt. Items ohne offenen Einkauf fehlen.
    """
    from . import bilanz
    try:
        lose = bilanz.offene_lose(con, konfig["markt"]["tsm_realm"])
    except Exception:
        return {}
    aus = {}
    for item, menge in mengen.items():
        rest, stueck, kupfer = menge, 0, 0
        for los in reversed(lose.get(item, [])):
            if rest <= 0:
                break
            if los[3] != "Auction":
                continue            # Haendlerware (Traenke, Werkzeug) ist Verbrauch und kein Handelseinkauf
            nimm = min(rest, los[0])
            stueck += nimm
            kupfer += los[1] * nimm // los[0]
            rest -= nimm
        if stueck > 0 and kupfer > 0:
            aus[item] = dict(stueck=stueck, kupfer=kupfer, je_stueck=-(-kupfer // stueck))
    return aus


class Markt:
    """Die neuesten Marktwerte aller Items (Plan 7.1), als duenne Huelle um marktquelle.Marktquelle (Paket A, VT7f).

    Mit den Vorgaben ([markt] ohne_tsm = false, ergaenzen = false) liefert zeile() genau die Werte der Preisdatei wie vor der
    Umstellung (auch bei altem Stand und mit Luecken). ergaenzen = true fuellt Luecken und alte Staende aus der oeffentlichen
    Quelle und eigenen Scans; ohne_tsm = true rechnet, als gaebe es keine Preisdatei. zeile() traegt dazu herkunft, guete, grund
    und zeiten je Groesse.
    """

    FELDER = marktquelle.TSM_FELDER

    def __init__(self, con, konfig, bis=None, jetzt=None):
        """bis: nur Staende, die dem Programm bis zu diesem Zeitpunkt bekannt waren (fuer das Replay, Plan 8.2). None = alles.
        Im Replay bleibt die eigene Erfahrung aussen vor (die Marktquelle laesst sie weg): Sie enthielte Verkaeufe aus der Zukunft.
        jetzt: Zeitpunkt fuer Frische und Alter der Staende (None = die Uhr); Tests mit festen Daten geben ihren Zeitpunkt mit."""
        self.quelle = _quelle(con, konfig, jetzt, bis, ergaenzen_aus(konfig))
        self.zeit = self.quelle.zeit       # Kurzname des Tags -> Zeit des Stands
        self.nr = self.quelle.nr
        self.item = self.quelle.item
        self.eigen = self.quelle.eigen

    @property
    def werte(self):
        """Die Rohwerte der Preisdatei: item_nr -> dict (fuer Altnutzer; leer mit ohne_tsm)."""
        return self.quelle.werte_tsm

    def zeile(self, schluessel):
        """Alle Groessen eines Items als dict. Fehlende Werte sind None. Dazu herkunft, guete, grund, zeiten je Groesse."""
        return self.quelle.zeile(schluessel)

    def werte_von(self, schluessel):
        """{groesse: marktquelle.Wert} mit Herkunft, Guete, Zeit und Grund (marktquelle.Marktquelle.werte)."""
        return self.quelle.werte(schluessel)

    def viele(self, schluessel, als="werte"):
        """Massenabfrage fuer eine Liste: {schluessel: werte_von(...)} bzw. mit als='zeile' {schluessel: zeile(...)}, in wenigen Abfragen."""
        return self.quelle.viele(schluessel, als=als)


@rechenlauf.gemerkt
def _quelle(con, konfig, jetzt, bis, ergaenzen):
    """Die Marktquelle fuer Markt; in einem Rechenlauf (rechenlauf.einmal) einmal je Argumentsatz. Sie wird nach dem Bau nur noch
    gelesen (was sie nachlaedt, haelt sie selbst fest), darf also von allen Markt-Objekten des Laufs geteilt werden. Ohne jetzt gilt
    die Uhr beim ersten Bau im Lauf."""
    return marktquelle.Marktquelle(con, konfig, jetzt=jetzt, bis=bis, ergaenzen=ergaenzen)


def ergaenzen_aus(konfig):
    """Der Schalter [markt] ergaenzen (fehlt er, gilt False: nur die Preisdatei, wie vor der Umstellung)."""
    try:
        return bool(konfig["markt"].get("ergaenzen", False))
    except Exception:
        return False


def neuester_scan(con, schluessel, jetzt):
    """Juengste Pruefung am AH fuer ein Item, wenn sie noch gilt: dict mit zeit und zeilen [(preis, menge, eigene)], sonst None."""
    s = con.execute("SELECT id, zeit, abgeschnitten, anzahl, quelle FROM scan WHERE item=? ORDER BY zeit DESC, id DESC LIMIT 1", (schluessel,)).fetchone()
    if s is None or jetzt - s["zeit"] > SCAN_GUELTIG:
        return None
    zeilen = [(z["preis"], z["menge"], z["eigene"]) for z in con.execute("SELECT preis, menge, eigene FROM scan_zeile WHERE scan_id=? ORDER BY preis, lfd", (s["id"],))]
    return dict(zeit=s["zeit"], zeilen=zeilen, abgeschnitten=bool(s["abgeschnitten"]), anzahl=s["anzahl"], quelle=s["quelle"])


def markierungen(con):
    """Letzte Festlegung je Item: verkaufen, behalten oder reserviert."""
    return {z[0]: z[1] for z in con.execute("SELECT item, zustand FROM markierung WHERE id IN (SELECT MAX(id) FROM markierung GROUP BY item)")}


def festlegungen(con):
    """Letzte Festlegung je Item mit Menge: item -> (zustand, menge). menge nur bei 'reserviert'; None heisst alle."""
    return {z[0]: (z[1], z[2]) for z in con.execute("SELECT item, zustand, menge FROM markierung WHERE id IN (SELECT MAX(id) FROM markierung GROUP BY item)")}


def freie_menge(gesamt, festlegung):
    """Wie viele Stueck eines Postens verplant werden duerfen: verkaufen, verarbeiten, einstellen. Der Rest ist Eigenbedarf."""
    if not festlegung:
        return gesamt
    zustand, menge = festlegung
    if zustand == "behalten":
        return 0
    if zustand == "reserviert":
        return max(0, gesamt - menge) if menge else 0
    return gesamt


def raid_bedarf(con, konfig=None):
    """Fuer Listen zurueckgelegte Stueck je Item (listen.bedarf: Vorrat, Auffuell-Wagen, exklusiver und Zusatzbedarf).

    Mit konfig zaehlt auch der Mindestbestand der Vorratslisten (Profile, sonst versorgung.toml), soweit er erreichbar im Lager liegt.
    Ein Raid-Wagen fuellt denselben Vorrat auf: Je Item gilt die groessere der beiden Mengen, nicht ihre Summe.
    """
    from . import listen
    try:
        return listen.reservierung(con, konfig)
    except Exception:
        if konfig is None:
            return {}                 # Tabellen fehlen in einer Datenbank, die noch kein neuer Sammler geoeffnet hat
    try:
        return listen.reservierung(con, None)   # Katalog fehlt oder ist kaputt: dann gelten nur die Listen selbst
    except Exception:
        return {}


def freier_bestand(con, konfig=None):
    """Wie bestand_je_item, aber nur mit den freien Mengen. Was reserviert, behalten oder fuer einen Raid vorgesehen ist, fehlt.
    Mit konfig fehlt auch der Mindestbestand der Versorgung (raid_bedarf)."""
    fest = festlegungen(con)
    raid = raid_bedarf(con, konfig)
    aus = {}
    for item, b in bestand_je_item(con).items():
        frei = max(0, freie_menge(b["menge"], fest.get(item)) - raid.get(item, 0))
        if frei > 0:
            aus[item] = dict(menge=frei, gesamt=b["menge"], orte=b["orte"])
    return aus


def einkauf(menge, haendler=None, zeilen=None, mindestpreis=None):
    """Was es kostet, menge Stueck zu kaufen, Stueck fuer Stueck aus der billigsten Quelle.

    haendler: Einkaufspreis beim Haendler (unbegrenzt) oder None. zeilen: Orderbuch aus einer Pruefung (preis, menge, eigene) oder None.
    mindestpreis: Mindestpreis der Preisdatei; er traegt ohne Pruefung nur als Schaetzung, weil die Menge dazu unbekannt ist.
    Gibt dict(menge, kupfer, rest, quellen{name: stueck}, geschaetzt) zurueck. rest: was sich nicht decken laesst.
    """
    rest, kupfer, quellen = menge, 0, {}

    def nimm(quelle, n, preis):
        nonlocal rest, kupfer
        if n > 0:
            quellen[quelle] = quellen.get(quelle, 0) + n
            kupfer += n * preis
            rest -= n
    for preis, vorrat, eigene in sorted(zeilen or []):
        if rest <= 0 or (haendler and haendler <= preis):
            break
        if eigene == 0:
            nimm("AH, geprüft", min(rest, vorrat), preis)
    if rest > 0 and haendler:
        nimm("Händler", rest, haendler)
    geschaetzt = 0
    if rest > 0 and zeilen is None and mindestpreis:
        geschaetzt = rest
        nimm("AH, Mindestpreis der Preisdatei", rest, mindestpreis)
    return dict(menge=menge - rest, kupfer=kupfer, rest=rest, quellen=quellen, geschaetzt=geschaetzt)


def quellen_text(quellen):
    if len(quellen) == 1:
        return next(iter(quellen))
    return ", ".join("%d × %s" % (n, q) for q, n in quellen.items())


def bestand_je_item(con):
    """Handelbarer Bestand aller Charaktere laut der geltenden Aufnahme je Charakter (eigene Erfassung oder Syndicator, bestandswahl),
    ohne laufende Auktionen: item -> {menge, orte{(charakter, ort): menge}}."""
    from . import bestandswahl
    aus = {}
    for z in con.execute("SELECT b.item, b.menge, b.ort, a.charakter FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
                         "WHERE a.id IN " + bestandswahl.id_liste(con) + " "
                         "AND COALESCE(b.gebunden,0)=0 AND b.ort<>'auktion'"):
        d = aus.setdefault(z["item"], dict(menge=0, orte={}))
        d["menge"] += z["menge"]
        k = (z["charakter"], z["ort"])
        d["orte"][k] = d["orte"].get(k, 0) + z["menge"]
    return aus


def preisvorschlag(m, scan):
    """Verkaufspreis je Stueck nach Plan 7.7. Gibt (preis_oder_None, text) zurueck."""
    N, H = m["N"], m["H"]
    untergrenze = max(int(math.ceil(H * 1.10 / 0.95)), int(N * rechnen.S_NIEDRIG))
    if scan is not None:
        fremde = [p for p, menge, eigene in scan["zeilen"] if not eigene]
        if not fremde:
            preis = int(N * rechnen.S_HOCH)
            return preis, "Laut deiner Prüfung steht kein fremdes Angebot im AH; Preis am oberen Rand des Üblichen."
        preis = min(min(fremde) - 1, int(N * OBERGRENZE_MIT_SCAN))
        if preis < untergrenze:
            return None, "Der billigste fremde Preis (%d c) liegt unter deiner Untergrenze (%d c). Halten statt unterbieten." % (min(fremde), untergrenze)
        if preis < min(fremde) - 1:
            return preis, "Das billigste fremde Angebot liegt über 150 % des Normalpreises. Der Preis ist dort gekappt."
        return preis, "Ein Kupfer unter dem billigsten fremden Angebot aus deiner Prüfung."
    akt = m["akt"]
    if akt and PREIS_BAND[0] * N <= akt <= PREIS_BAND[1] * N:
        billigster = m["min"]
        if billigster and billigster < akt:
            # Die Preisdatei kennt ein billigeres Angebot. Wer darueber einstellt, verkauft erst, wenn es weg ist.
            if billigster - 1 >= untergrenze:
                return billigster - 1, "Ein Kupfer unter dem Mindestpreis der Preisdatei. Das Orderbuch ist nicht geprüft; wie viel zu diesem Preis liegt, ist unbekannt."
            return None, "Der Mindestpreis der Preisdatei (%d c) liegt unter deiner Untergrenze (%d c). Erst am AH prüfen, ob das nur ein einzelnes billiges Angebot ist." % (billigster, untergrenze)
        return max(int(akt), untergrenze), "Aktueller Wert laut TSM; er liegt im üblichen Band um den Normalpreis. Das Orderbuch ist nicht geprüft."
    return None, "Der aktuelle Wert liegt außerhalb des üblichen Bands. Erst am AH prüfen und die Preise hier eintippen."


def bewerte_posten(m, menge, scan=None):
    """S1 fuer einen Posten: die erste zutreffende Regel. Gibt ein dict mit aktion, regel, text und allen Rechenwerten zurueck."""
    aus = dict(m, menge=menge, regel=None, aktion=None, text="", preis=None, einstell_menge=None, laufzeit=None,
               netto=None, netto_spanne=None, gebuehr=None, verloren=None, haendler=menge * m["H"], vorteil=0, scan=scan)
    N, vq, H = m["N"], m["vq"], m["H"]
    if N is None or vq is None:
        aus.update(regel=2, aktion="pruefen", text="Kein Preis oder keine Verkaufszahlen in der Preisdatei. Selbst am AH prüfen.")
        return aus
    netto, d, verloren = rechnen.erwartetes_netto(menge, N * rechnen.S_MITTEL, vq, H, 24)
    spanne = tuple(rechnen.erwartetes_netto(menge, N * s, vq, H, 24)[0] for s in (rechnen.S_NIEDRIG, rechnen.S_MITTEL, rechnen.S_HOCH))
    aus.update(netto=netto, netto_spanne=spanne, gebuehr=d, verloren=verloren, p=rechnen.chance(vq), R=rechnen.fehlversuche(vq))
    if H > 0 and menge * H >= netto:
        aus.update(regel=3, aktion="haendler", vorteil=menge * H,
                   text="Der Händler zahlt sicher mindestens so viel, wie am AH nach Provision und erwarteten Gebühren bliebe.")
        return aus
    if vq < 0.10:
        aus.update(regel=4, aktion="haendler_oder_behalten", vorteil=menge * H,
                   text="Regional verkaufen sich weniger als 10 % der Einstellungen. Bei dir liefen in dieser Klasse 83 % ab.")
        return aus
    if menge * N < MIN_POSTENWERT:
        aus.update(regel=5, aktion="sammeln", vorteil=max(netto, menge * H),
                   text="Der Posten ist unter 20 Silber wert. Sammeln, bis es sich lohnt, oder zum Händler.")
        return aus
    if m["akt"] and m["akt"] < HALTEN_UNTER * N and vq >= HALTEN_AB_VQ:
        aus.update(regel=6, aktion="halten", text="Der Preis steht gerade deutlich unter dem Üblichen, und das Item verkauft sich sonst gut. Halten.")
        return aus
    preis, grund = preisvorschlag(m, scan)
    einstell = menge
    if m["vpt"]:
        einstell = max(1, min(menge, int(m["vpt"] * ANTEIL_TAGESMENGE)))
    if preis is None:
        aus.update(regel=7, aktion="halten" if scan is not None else "ah_pruefen", einstell_menge=einstell, text=grund, vorteil=netto - menge * H if scan is None else 0)
        return aus
    stunden = rechnen.laufzeit(einstell, preis, vq, H)
    n2, d2, v2 = rechnen.erwartetes_netto(einstell, preis, vq, H, stunden)
    aus.update(regel=7, aktion="ah", preis=preis, einstell_menge=einstell, laufzeit=stunden, text=grund,
               netto_einstellung=n2, gebuehr_einstellung=d2, verloren_einstellung=v2, vorteil=n2 - einstell * H)
    return aus


@rechenlauf.gemerkt(kopie=lambda e: (e[0], copy.deepcopy(e[1], {id(e[0]): e[0]})))
def lagerliste(con, konfig, jetzt):
    """S1 fuer den ganzen handelbaren Bestand. Gibt (markt, posten) zurueck; posten ist nach Vorteil sortiert. In einem Rechenlauf
    (rechenlauf.einmal) einmal gerechnet; jeder Aufrufer bekommt denselben Markt und eine eigene Kopie der Posten."""
    markt = Markt(con, konfig)
    fest = festlegungen(con)
    raid = raid_bedarf(con, konfig)
    posten = []
    for schluessel, b in bestand_je_item(con).items():
        m = markt.zeile(schluessel)
        frei = max(0, freie_menge(b["menge"], fest.get(schluessel)) - raid.get(schluessel, 0))
        teilweise = 0 < frei < b["menge"]
        # Ist ein Teil reserviert, wird nur der freie Rest bewertet und angeboten. Ist alles reserviert oder behalten,
        # bleibt der Posten sichtbar, erscheint aber in keiner Aktion.
        p = bewerte_posten(m, frei if teilweise else b["menge"], neuester_scan(con, schluessel, jetzt))
        p["orte"] = b["orte"]
        p["gesamt"] = b["menge"]
        p["reserviert"] = b["menge"] - frei
        p["raid"] = min(raid.get(schluessel, 0), b["menge"])
        p["markierung"] = None if teilweise or not fest.get(schluessel) else fest[schluessel][0]
        if frei == 0 and p["raid"] and p["markierung"] not in ("behalten", "reserviert"):
            # ganz fuer einen Raid oder den Mindestbestand der Versorgung vorgesehen: erscheint in keiner Aktion, auch wenn
            # "verkaufen" festgelegt ist (F4); verkauft wird erst, was ueber den Bedarf hinaus liegt
            p["markierung"] = "reserviert"
        p["verkaeufe"] = abfragen.bestaetigte_verkaeufe(con, schluessel)
        p["evidenz"] = "selbst verkauft" if p["verkaeufe"][0] else ("lokal angeboten" if m["im_stand"] else "nur regional")
        posten.append(p)
    engine_uebernehmen(con, konfig, jetzt, posten)
    posten.sort(key=lambda p: (-(p["vorteil"] or 0), p["name"]))
    return markt, posten


REGEL_ENGINE = 8          # Regel "8": das Urteil kommt aus der Wirtschaftsengine (doku\Wirtschaftsengine-Rollout-2026-12-01.md)
VQ_ERSATZ = 0.30          # ohne regionale Verkaufsquote (nur oeffentliche Daten): Klasse 0,25-0,40 wie engine.preise.CHANCE_ERSATZ


def engine_uebernehmen(con, konfig, jetzt, posten):
    """Wirtschaftsengine statt Regelkette (Rollout 1.12.2026): Fuer jedes Item, fuer das eine Engine-Entscheidung zustaendig ist,
    gilt ihr Urteil (verkaufen -> 'ah' mit Engine-Preis und -Menge, haendler, sonst 'halten' mit ihrem Grund). Festlegungen
    (behalten, reserviert) und Raidbedarf bleiben. Die alte Regel bleibt nur, wo die Engine nichts sagt (keine Preisdaten) und steht
    in regel_alt. Nie eine Ausnahme: ohne Engine bleibt alles, wie es ist."""
    try:
        from . import engine
        urteil = engine.posten_urteile(con, konfig, jetzt)
    except Exception:
        return posten
    for p in posten:
        x = urteil.get(p["item"])
        if not x or p.get("markierung") in ("behalten", "reserviert"):
            continue
        p["engine"] = x
        p["regel_alt"] = (p["regel"], p["aktion"])
        text = "Wirtschaftsengine (%s): %s" % (x.get("risiko") or x.get("urteil"), x.get("grund") or "")
        if x["aktion"] == "verkaufen" and x.get("preis"):
            n = max(1, min(int(x.get("menge") or 1), p["menge"] or 1))
            preis = int(x["preis"])
            if p.get("vq") is None:
                p["vq"] = VQ_ERSATZ
            if p.get("N") is None:
                p["N"] = preis
            stunden = rechnen.laufzeit(n, preis, p["vq"], p["H"])
            n2, d2, v2 = rechnen.erwartetes_netto(n, preis, p["vq"], p["H"], stunden)
            p.update(regel=REGEL_ENGINE, aktion="ah", preis=preis, einstell_menge=n, laufzeit=stunden, text=text, netto_einstellung=n2, gebuehr_einstellung=d2,
                     verloren_einstellung=v2, vorteil=n2 - n * p["H"])
        elif x["aktion"] == "haendler":
            p.update(regel=REGEL_ENGINE, aktion="haendler", preis=None, einstell_menge=None, text=text, vorteil=(p["menge"] or 0) * p["H"])
        else:
            p.update(regel=REGEL_ENGINE, aktion="halten", preis=None, einstell_menge=None, text=text, vorteil=0)
    return posten


# ---------------------------------------------------------------------------
# S2: Herstellen aus dem Lager
# ---------------------------------------------------------------------------

def bester_direkterloes(m, menge):
    """Was eine Zutat bringt, wenn man sie nicht verarbeitet: AH-Netto oder Haendler, das Bessere. Gibt (kupfer, weg) zurueck."""
    haendler = menge * m["H"]
    if m["N"] is None or m["vq"] is None:
        return haendler, "Händler"
    netto = rechnen.erwartetes_netto(menge, m["N"] * rechnen.S_MITTEL, m["vq"], m["H"], 24)[0]
    return (netto, "AH") if netto > haendler else (haendler, "Händler")


def herstellen(con, konfig, markt=None, bestand=None):
    """Fuer jedes bekannte Rezept, dessen Zutaten im freien Lager liegen oder beim Haendler zu kaufen sind: lohnt die Verarbeitung?

    Vorteil = Netto(Produkt) - bester direkter Erloes der eigenen Zutaten - Kaufpreis fehlender Haendlerzutaten (Plan 7.4, S2).
    Gerechnet wird nur mit freien Mengen: Was als behalten oder reserviert festgelegt ist, wird nicht verplant.
    Eine Zutat vom Haendler begrenzt die Charge nicht; gekauft wird nur, was ueber den eigenen Vorrat hinaus fehlt.
    """
    markt = markt or Markt(con, konfig)
    bestand = bestand if bestand is not None else freier_bestand(con, konfig)
    aus = []
    kann = {}
    for z in con.execute("SELECT zauber, charakter FROM rezept_kann"):
        kann.setdefault(z[0], []).append(z[1])
    for r in con.execute("SELECT * FROM rezept ORDER BY beruf, name").fetchall():
        zutaten = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (r["zauber"],)).fetchall()
        if not zutaten or not r["produkt"]:
            continue
        mal = None
        for z in zutaten:
            if markt.zeile(z["item"])["HE"]:
                continue                                       # beim Haendler zu haben: begrenzt nicht
            habe = bestand.get(z["item"], {}).get("menge", 0)
            mal = habe // z["menge"] if mal is None else min(mal, habe // z["menge"])
        if not mal:
            continue                                           # eine Zutat fehlt, oder alles kaeme vom Haendler
        prod = markt.zeile(r["produkt"])
        if prod["N"] is None or prod["vq"] is None:
            continue
        stueck = mal * r["ausbeute"]
        netto, d, verloren = rechnen.erwartetes_netto(stueck, prod["N"] * rechnen.S_MITTEL, prod["vq"], prod["H"], 24)
        aufgegeben = kauf = 0
        teile = []
        for z in zutaten:
            mz = markt.zeile(z["item"])
            n = mal * z["menge"]
            b = bestand.get(z["item"], {})
            eigen = min(n, b.get("menge", 0))
            fehlt = n - eigen
            if eigen:
                erloes, weg = bester_direkterloes(mz, eigen)
                aufgegeben += erloes
                teile.append(dict(item=z["item"], name=mz["name"], menge=eigen, kupfer=erloes, weg="sonst " + weg, haendler=eigen * mz["H"], orte=b.get("orte", {})))
            if fehlt:
                kauf += fehlt * mz["HE"]
                teile.append(dict(item=z["item"], name=mz["name"], menge=fehlt, kupfer=fehlt * mz["HE"], weg="beim Händler kaufen"))
        vorteil = netto - aufgegeben - kauf
        lohnt = vorteil >= max(S2_MIN_VORTEIL, aufgegeben // 10) and prod["vq"] >= S2_MIN_VQ and (prod["vpt"] or 0) >= S2_MIN_VPT
        aus.append(dict(zauber=r["zauber"], beruf=r["beruf"], rezept=r["name"], produkt=prod, mal=mal, stueck=stueck, netto=netto, gebuehr=d,
                        verloren=verloren, aufgegeben=aufgegeben, kauf=kauf, vorteil=vorteil, lohnt=lohnt, teile=teile, kann=kann.get(r["zauber"], [])))
    aus.sort(key=lambda x: -x["vorteil"])
    return aus


def herstellen_mit_zukauf(con, konfig, markt=None, jetzt=None):
    """Zweite Frage aus Plan 7.4, nur als Auskunft: Was bliebe, wenn alle Zutaten gekauft werden muessten?

    Je bekanntem Rezept und einer Herstellung: Netto(Produkt) gegen den Kaufpreis der Zutaten. Der Kaufpreis ist der Einkauf
    beim Haendler, sonst der billigste Preis aus einer gueltigen Pruefung am AH, sonst der Mindestpreis der Preisdatei.
    Das ist keine Empfehlung: Die Menge zum Mindestpreis ist ohne Pruefung unbekannt, und "Zutaten kaufen und herstellen"
    waere ein Kauf, der wie jeder andere erst ueber das Probekonto belegt sein muesste.
    """
    markt = markt or Markt(con, konfig)
    aus = []
    for r in con.execute("SELECT * FROM rezept ORDER BY beruf, name").fetchall():
        zutaten = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (r["zauber"],)).fetchall()
        if not zutaten or not r["produkt"]:
            continue
        prod = markt.zeile(r["produkt"])
        if prod["N"] is None or prod["vq"] is None:
            continue
        stueck = r["ausbeute"]
        netto, d, verloren = rechnen.erwartetes_netto(stueck, prod["N"] * rechnen.S_MITTEL, prod["vq"], prod["H"], 24)
        kosten, teile, vollstaendig, geschaetzt = 0, [], True, 0
        for z in zutaten:
            mz = markt.zeile(z["item"])
            scan = neuester_scan(con, z["item"], jetzt) if jetzt else None
            # Jedes Stueck aus der billigsten Quelle: Haendler oder die naechste gepruefte AH-Stufe. Ohne Pruefung traegt der
            # Mindestpreis der Preisdatei nur als Schaetzung, weil die Menge dazu unbekannt ist.
            k = einkauf(z["menge"], mz["HE"], scan["zeilen"] if scan else None, mz["min"])
            if k["rest"] > 0:
                vollstaendig = False
                break
            geschaetzt += k["geschaetzt"]
            teile.append(dict(item=z["item"], name=mz["name"], menge=z["menge"], preis=k["kupfer"] // z["menge"], kupfer=k["kupfer"], weg=quellen_text(k["quellen"]),
                              geschaetzt=k["geschaetzt"]))
            kosten += k["kupfer"]
        if not vollstaendig:
            continue
        marge = netto - kosten
        aus.append(dict(zauber=r["zauber"], beruf=r["beruf"], rezept=r["name"], produkt=prod, stueck=stueck, netto=netto, kosten=kosten, marge=marge,
                        anteil=(marge / kosten) if kosten else None, teile=teile, geschaetzt=geschaetzt,
                        erfuellt=marge >= max(S2_MIN_VORTEIL, kosten // 10) and prod["vq"] >= S2_MIN_VQ and (prod["vpt"] or 0) >= S2_MIN_VPT))
    aus.sort(key=lambda x: -x["marge"])
    return aus


# ---------------------------------------------------------------------------
# Die hoechstens drei Aktionen fuer "Jetzt"
# ---------------------------------------------------------------------------

def aktionen(posten, rezepte, hoechstens=3):
    """Waehlt die lohnendsten Aktionen aus. Behaltenes und Reserviertes bleibt aussen vor; je Item hoechstens eine Aktion."""
    kandidaten = []
    belegt = set()
    vorrang = set()
    for r in rezepte:
        if r["lohnt"]:
            # Vergleichbar mit den anderen Karten: was die Verarbeitung mehr bringt, als die Zutaten zum Haendler zu tragen.
            # Eine lohnende Verarbeitung geht dem Rohverkauf ihrer Zutaten vor.
            wert = r["netto"] - r["kauf"] - sum(t.get("haendler", 0) for t in r["teile"])
            kandidaten.append((wert, "verarbeiten", r))
            vorrang.update(t["item"] for t in r["teile"] if "haendler" in t)
    for p in posten:
        if p["markierung"] in ("behalten", "reserviert"):
            continue
        if p["item"] in vorrang:
            continue
        if p["aktion"] == "ah" and p["vorteil"] > 0:
            kandidaten.append((p["vorteil"], "ah", p))
        elif p["aktion"] == "haendler" and p["haendler"] >= MIN_POSTENWERT:
            kandidaten.append((p["haendler"], "haendler", p))
    kandidaten.sort(key=lambda k: -k[0])
    aus = []
    for wert, art, x in kandidaten:
        items = {t["item"] for t in x["teile"]} if art == "verarbeiten" else {x["item"]}
        if items & belegt:
            continue
        belegt |= items
        aus.append(dict(art=art, wert=wert, daten=x))
        if len(aus) == hoechstens:
            break
    return aus


def lies_orderbuch(text):
    """Liest eine Handeingabe: je Zeile 'Preis Menge', Preis als 1g 20s 5c, 1,2g, 39.5 (Gold) oder 395000c.

    Gibt eine Liste (preis_kupfer, menge) zurueck. Loest ValueError mit Zeilenangabe aus.
    """
    zeilen = []
    for nr, roh in enumerate(text.splitlines(), 1):
        z = roh.strip().lower()
        if not z:
            continue
        m = re.fullmatch(r"(.+?)(?:\s*[x×*]\s*|\s+)(\d+)\s*(?:stück|stk\.?)?", z)
        if not m:
            raise ValueError("Zeile %d: bitte 'Preis Menge' schreiben, zum Beispiel '39g 44s 79c 2'" % nr)
        preis = lies_preis(m.group(1))
        if preis is None or preis <= 0:
            raise ValueError("Zeile %d: Preis '%s' nicht verstanden" % (nr, m.group(1)))
        menge = int(m.group(2))
        if menge <= 0 or menge > 100000:
            raise ValueError("Zeile %d: Menge unplausibel" % nr)
        zeilen.append((preis, menge))
    if not zeilen:
        raise ValueError("Keine Preisstufe eingetragen")
    return sorted(zeilen)


def lies_preis(text):
    """Stueckpreis aus einer eingetippten Preisstufe: "39g 44s 79c", "44s", "0,26" (Gold), und wie in der Anzeige (Geldregel D-G3)
    mit Tausenderpunkt "1.234g 05s" = 1234 Gold. None, wenn nichts zu verstehen ist."""
    t = text.strip().lower().replace(" ", "")
    tsd = re.fullmatch(r"([1-9]\d{0,2}(?:\.\d{3})+)(g.*)", t)
    if tsd:
        t = tsd.group(1).replace(".", "") + tsd.group(2)
    m = re.fullmatch(r"(?:(\d+)g)?(?:(\d+)s)?(?:(\d+)c)?", t)
    if m and any(m.groups()):
        g, s, c = (int(x) if x else 0 for x in m.groups())
        if s > 99 or (c > 99 and (m.group(1) or m.group(2))):
            return None
        return g * 10000 + s * 100 + c
    m = re.fullmatch(r"(\d+(?:[.,]\d{1,4})?)g?", t)
    if m:
        return int(round(float(m.group(1).replace(",", ".")) * 10000))
    return None
