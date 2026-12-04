"""Backtest der Wirtschaftsengine (doku\\Wirtschaftsengine-Backtest-2026-12-01.md). Eine Messlatte neben dem Live-Betrieb, keine
Schranke: Die Engine empfiehlt weiter live; der Backtest sagt, wie gut sie damit gelegen haette. Nur lesen, nichts speichern.

Ablauf (lauf): Fuer jeden Zeitpunkt t von `von` bis `bis` im Abstand `schritt` rechnet die Engine jede Einheit mit dem Wissen bis t
(engine.rechne mit bis=t; lager.Markt(bis=t), Preise, Kennzahlen und Orderbuch nur bis t). Danach wird die Entscheidung am Horizont
t + horizont_tage gegen das gemessen, was wirklich kam. Reichen die Daten nicht bis zum Horizont, endet die Messung am Datenende
und der Schritt ist als gekuerzt markiert.

Wissensstand (wissen):
  "zeit"     Ein Datenpunkt gilt als bekannt ab seiner eigenen Zeit plus Verzug (Stundenpunkt +1 Std., Tagespunkt +1 Tag +1 Std.).
             Die Preishistorie seit dem 14.11. wurde erst am 29./30.11. geholt (bekannt_seit); ohne diese Rekonstruktion saehe die
             Engine vor dem 29.11. gar nichts. Kennzahlen, Orderbuch und TSM-Staende bleiben beim echten bekannt_seit.
  "bekannt"  streng: nur, was das Programm zu t wirklich kannte.
Bestand und Gold: der letzte Stand vor t; gibt es keinen, gilt der erste spaetere (Annahme, im Schritt markiert).
Beides geschieht ueber TEMP-Views auf der Verbindung (sie verdecken die Tabellen gleichen Namens), die Datenbank bleibt unberuehrt.

Ausgang je Entscheidung, getrennt und nie vermischt (Plan, Abschnitt 6):
  belegt     eigene Buchungen (Verkauf, Kauf) der Items der Einheit zwischen t und Horizont
  simuliert  jeder Plan (gewaehlt, alle Alternativen, Basislinien) auf dem echten Preisverlauf: Verkauf je Tag zum dann billigsten
             Angebot minus 1 Kupfer, hoechstens anteil_absatz x Verkaeufe je Tag (Kennzahl des Tages, sonst die der Engine, sonst 1),
             Gebuehren wie bewertung.netto; was am Ende uebrig ist, zaehlt mit dem echten Preis am Horizont (nie unter dem Haendler).
             Kaeufe kosten, was die Engine zu t aus dem Orderbuch errechnet hat.
  preis      nur die Bewegung des billigsten Angebots bis zum Horizont
Basislinien: immer_verkaufen (alles Freie jetzt einstellen), immer_halten (nichts tun).

Kennzahlen je Einheit und gesamt (kennzahlen): Trefferquote (gewaehlt >= beste Alternative im Nachhinein; streng und mit der
Wesentlichkeit als Toleranz), Gold gegen die Basislinien (Mittel je Entscheidung), Kalibrierung (erwarteter gegen realisierten
Vorteil gegen Nichtstun; Erwartungspreis e_h gegen den Preis am Horizont, Anteil innerhalb 1 und 2 sigma), Flattern (Wechsel der
Wirkung ohne und mit Hysterese), Urteile (sicher, nichts, gleichwertig, unklar) und wie oft sie im Nachhinein stimmten.
"""

import bisect
import contextlib
import math
import time

from . import bewertung

TAG = 86400
VERZUG_STUNDE = 3600
VERZUG_TAG = TAG + 3600
ALT_STUNDEN = 72
ABSATZ = ("vorsichtig", "engine")
VERKAUFEN = ("verkaufen", "verarbeiten_verkaufen", "haendler")
URTEILE = ("sicher", "unsicher", "nichts", "gleichwertig", "unklar")


# ---------------------------------------------------------------------------
# Wissensstand: TEMP-Views und Markt-Zwischenspeicher
# ---------------------------------------------------------------------------

def _spalten(con, tabelle):
    return [z[1] for z in con.execute("PRAGMA main.table_info(%s)" % tabelle)]


@contextlib.contextmanager
def wissensstand(con, wissen="zeit"):
    """Legt die TEMP-Views fuer den Wissensstand an und entfernt sie danach (Modulkopf). Die Datenbank selbst bleibt unberuehrt."""
    if wissen not in ("zeit", "bekannt"):
        raise ValueError("wissen muss 'zeit' oder 'bekannt' sein")
    views = []

    def view(name, sql):
        con.execute("DROP VIEW IF EXISTS temp.%s" % name)
        con.execute("CREATE TEMP VIEW %s AS %s" % (name, sql))
        views.append(name)
    try:
        if wissen == "zeit":
            sp = [s for s in _spalten(con, "oeff_preis") if s != "bekannt_seit"]
            view("oeff_preis", "SELECT %s, MIN(bekannt_seit, zeit + CASE aufloesung WHEN 'd' THEN %d ELSE %d END) AS bekannt_seit FROM main.oeff_preis"
                 % (", ".join(sp), VERZUG_TAG, VERZUG_STUNDE))
        sp = [s for s in _spalten(con, "bestand_aufnahme") if s != "bekannt_seit"]
        view("bestand_aufnahme", "SELECT %s, CASE WHEN a.id=(SELECT MIN(x.id) FROM main.bestand_aufnahme x WHERE x.quelle=a.quelle AND x.charakter=a.charakter) "
             "THEN MIN(a.bekannt_seit, 0) ELSE a.bekannt_seit END AS bekannt_seit FROM main.bestand_aufnahme a" % ", ".join("a." + s for s in sp))
        sp = [s for s in _spalten(con, "gold_stand") if s != "bekannt_seit"]
        if sp:
            view("gold_stand", "SELECT %s, CASE WHEN g.zeit=(SELECT MIN(x.zeit) FROM main.gold_stand x WHERE x.quelle=g.quelle AND x.charakter=g.charakter) "
                 "THEN MIN(g.bekannt_seit, 0) ELSE g.bekannt_seit END AS bekannt_seit FROM main.gold_stand g" % ", ".join("g." + s for s in sp))
        yield
    finally:
        for v in views:
            con.execute("DROP VIEW IF EXISTS temp.%s" % v)


@contextlib.contextmanager
def markt_zwischenspeicher(con):
    """lager.Markt(bis=t) einmal je Stand statt je Einheit und Schritt. Schluessel: der juengste bis t bekannte TSM-Stand (Markt liest
    nur Staende mit bekannt_seit <= bis und die Stammdaten). Ohne bis wird nichts zwischengespeichert.

    Mit [markt] ergaenzen oder ohne_tsm liest der Markt auch die oeffentliche Quelle und eigene Scans und urteilt ueber die Frische
    zum Zeitpunkt t. Dann gehoeren der juengste bis t bekannte oeffentliche Marktstand, die juengste Kennzahl, der juengste Scan und
    die Stunde von t mit in den Schluessel (Frische ist damit auf hoechstens eine Stunde genau; die Grenzen liegen bei 3 und 6 Stunden)."""
    from .. import lager, marktquelle
    orig = lager.Markt
    speicher = {}
    zaehler = dict(gebaut=0, aus_speicher=0)

    def oeffentlich_bis(c, bis):
        aus = [bis // 3600]
        for sql in ("SELECT MAX(quellzeit) FROM oeff_stand WHERE vollstaendig=1 AND quellzeit<=? AND bekannt_seit<=?",
                    "SELECT MAX(zeit) FROM oeff_kennzahl WHERE zeit<=? AND bekannt_seit<=?",
                    "SELECT MAX(zeit) FROM scan WHERE zeit<=? AND COALESCE(bekannt_seit, zeit)<=?"):
            try:
                aus.append(c.execute(sql, (bis, bis)).fetchone()[0])
            except Exception:
                aus.append(None)                     # Tabelle fehlt in einer alten Datenbank
        return tuple(aus)

    def markt(c, konfig, bis=None):
        if bis is None or c is not con:
            return orig(c, konfig, bis=bis)
        k = c.execute("SELECT MAX(bekannt_seit), COUNT(*) FROM stand WHERE bekannt_seit<=?", (bis,)).fetchone()
        k = (k[0], k[1])
        if marktquelle.ohne_tsm_aus(konfig) or lager.ergaenzen_aus(konfig):
            k = k + oeffentlich_bis(c, bis)
        if k not in speicher:
            speicher.clear()                         # Schritte laufen vorwaerts: nur der juengste lohnt
            speicher[k] = orig(c, konfig, bis=bis)
            zaehler["gebaut"] += 1
        else:
            zaehler["aus_speicher"] += 1
        return speicher[k]
    lager.Markt = markt
    try:
        yield zaehler
    finally:
        lager.Markt = orig


# ---------------------------------------------------------------------------
# Echter Verlauf (fuer die Bewertung im Nachhinein; liest alles, auch nach t)
# ---------------------------------------------------------------------------

class Verlauf:
    """Stundenpreise (billigstes Angebot) und Verkaeufe je Tag je Item aus main.oeff_preis / main.oeff_kennzahl, im Speicher."""

    def __init__(self, con, markt_id, konfig=None, absatz="vorsichtig"):
        if absatz not in ABSATZ:
            raise ValueError("absatz muss %s sein" % " oder ".join(ABSATZ))
        self.con, self.mid, self.konfig, self.absatz = con, markt_id, konfig, absatz
        self._p, self._v, self._tsm = {}, {}, None

    @staticmethod
    def _id(item):
        try:
            return int(item[2:].split("::")[0])
        except (TypeError, ValueError):
            return None

    def _reihe_p(self, item):
        if item not in self._p:
            n = self._id(item)
            z = [] if n is None or self.mid is None else self.con.execute(
                "SELECT zeit, min_unit, menge FROM main.oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND min_unit>0 ORDER BY zeit",
                (self.mid, n)).fetchall()
            self._p[item] = ([r[0] for r in z], [r[1] for r in z], [r[2] for r in z])
        return self._p[item]

    def preis(self, item, zeit, alt_stunden=ALT_STUNDEN):
        """Billigstes Angebot zum Zeitpunkt (letzter Stundenpunkt davor, hoechstens alt_stunden alt; None = jedes Alter)."""
        zs, ps, _ = self._reihe_p(item)
        i = bisect.bisect_right(zs, zeit) - 1
        if i < 0 or (alt_stunden is not None and zeit - zs[i] > alt_stunden * 3600):
            return None
        return ps[i]

    def vpt(self, item, zeit):
        if item not in self._v:
            n = self._id(item)
            z = [] if n is None or self.mid is None else self.con.execute(
                "SELECT zeit, sold_per_day FROM main.oeff_kennzahl WHERE markt_id=? AND item_id=? AND sold_per_day IS NOT NULL ORDER BY zeit",
                (self.mid, n)).fetchall()
            self._v[item] = ([r[0] for r in z], [r[1] for r in z])
        zs, vs = self._v[item]
        i = bisect.bisect_right(zs, zeit) - 1
        return float(vs[i]) if i >= 0 and zeit - zs[i] <= 3 * TAG else None

    def menge(self, item, zeit):
        zs, _, ms = self._reihe_p(item)
        i = bisect.bisect_right(zs, zeit) - 1
        return ms[i] if i >= 0 and zeit - zs[i] <= ALT_STUNDEN * 3600 and ms[i] else None

    def tsm_vpt(self, item):
        """Verkaeufe je Tag der ganzen Region laut TSM (juengster Stand, im Nachhinein erlaubt)."""
        if self._tsm is None:
            self._tsm = {}
            if self.konfig is not None:
                try:
                    from .. import lager
                    self._tsm = lager.Markt(self.con, self.konfig)
                except Exception:
                    self._tsm = {}
        if not self._tsm:
            return None
        return self._tsm.zeile(item).get("vpt")

    def absatz_je_tag(self, item, zeit, pb):
        """Verkaeufe je Tag fuer die Simulation. engine: wie die Engine (Anbieter, sonst ihr Wert; hoechstens die gelistete Menge).
        vorsichtig: zusaetzlich hoechstens die TSM-Verkaeufe der ganzen Region (der Anbieter zaehlt Umlisten und Ablauf mit)."""
        v = self.vpt(item, zeit)
        if v is None:
            v = pb.get("vpt")
        if v is None:
            return None
        m = self.menge(item, zeit)
        if m:
            v = min(v, float(m))
        if self.absatz == "vorsichtig":
            r = self.tsm_vpt(item)
            if r is not None:
                v = min(v, float(r))
        return v


# ---------------------------------------------------------------------------
# Simulation eines Plans auf dem echten Verlauf
# ---------------------------------------------------------------------------

def struktur(e, eingaben):
    """Die Mengenstruktur einer Einheit wie entscheide.Rechnung, aus der Einheit und den gespeicherten Eingaben."""
    pr, be = eingaben["preise"], eingaben["bestand"]

    def b(i, k):
        return int((be.get(i) or {}).get(k) or 0)
    s = dict(kette=e["art"] == "kette", P=None, a=1, mr=1, haendler_je=0, weitere_je=0)
    if s["kette"]:
        eigen = [(i, n) for i, n in e["zutaten"] if not (pr.get(i) or {}).get("HE")]
        zuk = [(i, n) for i, n in e["zutaten"] if (pr.get(i) or {}).get("HE")]
        s["R"], s["mr"] = eigen[0] if eigen else e["zutaten"][0]
        s["haendler_je"] = sum(pr[i]["HE"] * n for i, n in zuk)
        s["weitere_je"] = sum(((pr.get(i) or {}).get("akt") or 0) * n for i, n in eigen[1:])      # Annahme: zum aktuellen Preis
        s["P"], s["a"] = e["produkt"], e.get("ausbeute") or 1
        s["p_ueber"] = max(0, b(s["P"], "bestand") - b(s["P"], "bedarf"))
        s["n_rest"] = max(0, b(s["P"], "bedarf") - b(s["P"], "bestand"))
        s["r_fehlt"] = 0
    else:
        s["R"] = e["item"]
        s["p_ueber"] = s["n_rest"] = 0
        s["r_fehlt"] = max(0, b(s["R"], "bedarf") - b(s["R"], "bestand"))
    s["r_frei"] = max(0, b(s["R"], "bestand") - b(s["R"], "bedarf"))
    return s


def verkaufe(verlauf, item, q, t, t_ende, pb, anteil):
    """Verkauf von q Stueck ab t bis t_ende auf dem echten Verlauf: je Tag zum dann billigsten Angebot - 1 Kupfer, so viel, wie der
    Absatz (anteil x Verkaeufe je Tag, mindestens 1 Stueck im ganzen Zeitraum) hergibt. Tag 0 zum Preis der Engine (akt - 1).
    Gibt (netto, verkauft) zurueck."""
    if q <= 0:
        return 0, 0
    tage = max(0.0, (t_ende - t) / TAG)
    netto, verkauft, summe, frei_bisher, k = 0, 0, 0.0, 0, 0
    while verkauft < q and k < max(1, math.ceil(tage)):
        tk = t + k * TAG
        if k == 0:
            preis = max(1, pb["akt"] - 1) if pb.get("akt") else None
        else:
            p = verlauf.preis(item, tk)
            preis = max(1, p - 1) if p else None
        vpt = verlauf.absatz_je_tag(item, tk, pb)
        dauer = min(1.0, tage - k) if tage > 0 else 1.0
        summe += (vpt * anteil if vpt is not None else 1.0) * dauer
        frei = max(1, int(summe + 1e-9))
        n = min(q - verkauft, frei - frei_bisher)
        frei_bisher = frei
        if preis and n > 0:
            netto += bewertung.netto(n, preis, pb.get("chance") or 0.67, pb.get("H") or 0)
            verkauft += n
        k += 1
    return netto, verkauft


def endwert(verlauf, item, n, t_ende, pb):
    """Wert von n gehaltenen Stueck am Ende: Netto zum echten billigsten Angebot, nie unter dem Haendler. None ohne jeden Preis."""
    if n <= 0:
        return 0
    h = n * (pb.get("H") or 0)
    p = verlauf.preis(item, t_ende, alt_stunden=None)
    if p is None:
        return None
    return max(h, bewertung.netto(n, p, pb.get("chance") or 0.67, pb.get("H") or 0))


def _einsatz(mix, teil):
    return sum(int(x.get("einsatz") or 0) for x in (mix or []) if x.get("teil") == teil)


def simuliere(verlauf, s, p, mix, pr, t, t_ende, tage_horizont, anteil, gekuerzt=False):
    """Wert eines Plans p (dict kb, f, ks, xs, xh, b, ys, yh wie entscheide.Rechnung) auf dem echten Verlauf: dict(wert, erloes, kosten,
    endwert, verkauft, gehalten) oder dict(wert=None, fehlt=Grund). Kaeufe kosten, was die Engine zu t errechnet hat (Einsatz im Mix);
    ohne Mix (Basislinien) Menge x aktueller Preis."""
    p = dict(dict(kb=0, f=0, ks=0, xs=0, xh=0, b=0, ys=0, yh=0), **(p or {}))
    R, P, mr, a = s["R"], s["P"], s["mr"], s["a"]
    pbR, pbP = pr.get(R) or {}, (pr.get(P) or {}) if P else {}
    roh_rest = s["r_frei"] - (p["kb"] + p["ks"]) * mr - p["xs"] - p["xh"]
    if roh_rest < 0:
        return dict(wert=None, fehlt="Plan braucht mehr Rohstoff als frei ist")
    erloes, verkauft, gehalten = 0, {}, {}
    n, v = verkaufe(verlauf, R, p["xs"], t, t_ende, pbR, anteil)
    erloes += n + p["xh"] * (pbR.get("H") or 0)
    verkauft[R] = v
    gehalten[R] = roh_rest + p["xs"] - v
    if s["kette"]:
        f_k = _einsatz(mix, "kaufen_fertig") if mix is not None else p["f"] * (pbP.get("akt") or 0)
        b_k = _einsatz(mix, "kaufen_jetzt") if mix is not None else p["b"] * mr * (pbR.get("akt") or 0)
        kosten = (p["kb"] + p["ks"]) * (s["haendler_je"] + s["weitere_je"]) + f_k + b_k
        ueber = s["p_ueber"] + max(0, p["kb"] * a - s["n_rest"])
        prod_rest = ueber - p["ys"] - p["yh"]
        if prod_rest < 0:
            return dict(wert=None, fehlt="Plan verkauft mehr Produkt als da ist")
        menge_v = p["ys"] + (p["ks"] + p["b"]) * a
        n, v = verkaufe(verlauf, P, menge_v, t, t_ende, pbP, anteil) if menge_v else (0, 0)
        rest = menge_v - v
        # Unverkauftes geht zuerst auf die Zukaufmenge und dann zum Haendler (wie die Engine); bei gekuerztem Horizont bleibt es liegen
        rest_inv = 0 if gekuerzt else min(rest, p["b"] * a)
        erloes += n + (p["yh"] + rest_inv) * (pbP.get("H") or 0)
        verkauft[P] = v
        gehalten[P] = prod_rest + rest - rest_inv
    else:
        f_k = _einsatz(mix, "kaufen_fertig") if mix is not None else s["r_fehlt"] * (pbR.get("akt") or 0)
        b_k = _einsatz(mix, "kaufen_jetzt") if mix is not None else p["b"] * (pbR.get("akt") or 0)
        kosten = f_k + b_k
        if p["b"]:
            absatz = p["b"] if gekuerzt else bewertung.absetzbar(pbR, p["b"], tage_horizont, anteil)
            gehalten[R] += absatz
            erloes += (p["b"] - absatz) * (pbR.get("H") or 0)
    ende = 0
    for item, n in gehalten.items():
        w = endwert(verlauf, item, n, t_ende, pr.get(item) or {})
        if w is None:
            return dict(wert=None, fehlt="kein Preis für %s am Ende" % ((pr.get(item) or {}).get("name") or item))
        ende += w
    return dict(wert=int(erloes + ende - kosten), erloes=int(erloes), kosten=int(kosten), endwert=int(ende), verkauft=verkauft, gehalten=gehalten)


def basis_plaene(s):
    """Die Basislinien als Plaene: immer_verkaufen (alles Freie jetzt einstellen) und immer_halten (nichts tun)."""
    deckung = dict(f=s["n_rest"]) if s["kette"] else {}
    return dict(immer_verkaufen=dict(xs=s["r_frei"], ys=s["p_ueber"], **deckung), immer_halten=dict(**deckung))


# ---------------------------------------------------------------------------
# Belegt: eigene Buchungen
# ---------------------------------------------------------------------------

def belegt(con, items, t, t_ende):
    aus = {}
    for item in items:
        v = con.execute("SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(price*quantity),0) FROM main.buchung WHERE art='verkauf' AND fehlt_seit IS NULL "
                        "AND item=? AND time>? AND time<=?", (item, t, t_ende)).fetchone()
        k = con.execute("SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(price*quantity),0) FROM main.buchung WHERE art='kauf' AND fehlt_seit IS NULL "
                        "AND item=? AND time>? AND time<=?", (item, t, t_ende)).fetchone()
        if v[0] or k[0]:
            aus[item] = dict(verkauft=v[0], erloes=v[1], gekauft=k[0], kupfer=k[1])
    return aus


# ---------------------------------------------------------------------------
# Ein Schritt
# ---------------------------------------------------------------------------

def bewerte(con, verlauf, e, d, daten_ende, anteil, erstes_wissen):
    """Bewertet eine Entscheidung d (engine.rechne) im Nachhinein. Gibt den Schritt-Datensatz zurueck (Modulkopf)."""
    t = d["bis"] if d.get("bis") is not None else d["zeit"]
    eing = d["eingaben"]
    pr = eing["preise"]
    s = struktur(e, eing)
    t_ende = max(t, min(d["horizont_bis"], daten_ende))
    tage_h = max(1 / 24, (d["horizont_bis"] - t) / TAG)
    gekuerzt = d["horizont_bis"] > daten_ende
    alt = {a["name"]: a for a in d["alternativen"]}
    erwartet, sim = {}, {}
    for name, a in alt.items():
        if a.get("ausgeschlossen") or a.get("wert") is None or a.get("plan") is None:
            continue
        erwartet[name] = a["wert"]
        sim[name] = simuliere(verlauf, s, a["plan"], a.get("mix"), pr, t, t_ende, tage_h, anteil, gekuerzt)["wert"]
    gew = simuliere(verlauf, s, d.get("plan"), d.get("mix"), pr, t, t_ende, tage_h, anteil, gekuerzt) if d.get("plan") else dict(wert=None, fehlt="kein Plan")
    basis = {k: simuliere(verlauf, s, p, None, pr, t, t_ende, tage_h, anteil, gekuerzt)["wert"] for k, p in basis_plaene(s).items()}
    werte = {k: v for k, v in sim.items() if v is not None}
    beste = max(werte, key=lambda k: werte[k]) if werte else None
    g = gew["wert"]
    wes = d.get("wesentlich") or 0
    r = dict(t=t, einheit=d["einheit"], wirkung=d["wirkung"], aktion=d["aktion"], urteil=d["urteil"], kopf=d.get("kopf"),
             rechnerisch=(d.get("duenn_vorn") or {}).get("name") or d.get("kopf"), zweitbeste=d.get("zweitbeste"), qualitaet=d["qualitaet"],
             wert=d.get("wert"), wesentlich=wes, sigma=d.get("sigma") or 0, horizont_bis=d["horizont_bis"], ende=t_ende, gekuerzt=gekuerzt,
             tage=round((t_ende - t) / TAG, 2), erwartet=erwartet, sim=sim, gewaehlt_sim=g, gewaehlt_fehlt=gew.get("fehlt"), basis=basis, beste=beste,
             beste_sim=werte.get(beste), treffer=None, treffer_tol=None, label_richtig=None, rechnerisch_richtig=None)
    if g is not None and beste is not None:
        r["treffer"] = g >= werte[beste]
        r["treffer_tol"] = g >= werte[beste] - wes
    # Kalibrierung: Vorteil gegen Nichtstun (erwartet von der Engine, realisiert in der Simulation)
    ref = "nichts" if "nichts" in erwartet else ("halten" if "halten" in erwartet else None)
    if ref and g is not None and sim.get(ref) is not None and d.get("wert") is not None:
        r["vorteil_erwartet"] = d["wert"] - erwartet[ref]
        r["vorteil_real"] = g - sim[ref]
    # Urteil im Nachhinein
    gegner = d.get("zweitbeste")
    if g is not None and gegner in werte:
        diff = g - werte[gegner]
        r["diff_gegner"] = diff
        r["label_richtig"] = {"nichts": abs(diff) < max(1, wes), "gleichwertig": abs(diff) <= max(r["sigma"], wes)}.get(d["urteil"])
    if d["urteil"] in ("sicher", "unsicher"):                      # eine Empfehlung stimmt, wenn nichts im Nachhinein wesentlich besser war
        r["label_richtig"] = r["treffer_tol"]
    if r["rechnerisch"] in werte and "halten" in werte and r["rechnerisch"] != "halten":
        r["rechnerisch_richtig"] = werte[r["rechnerisch"]] >= werte["halten"]
    # Preis: nur die Bewegung; Erwartung e_h gegen den Preis am Horizont
    r["preis"] = {}
    for item, p in pr.items():
        if not p.get("akt"):
            continue
        nach = verlauf.preis(item, t_ende)
        r["preis"][item] = dict(akt=p["akt"], e_h=p.get("e_h"), sigma=p.get("sigma"), mv=p.get("mv"), lang=p.get("lang"), trend=p.get("trend"),
                                vpt=p.get("vpt"), nachher=nach, qualitaet=p.get("qualitaet"),
                                prozent=round(100.0 * (nach - p["akt"]) / p["akt"], 1) if nach else None)
    k = d.get("schluessel_item")
    pk = r["preis"].get(k) or {}
    if pk.get("nachher"):
        r["richtung_richtig"] = (pk["nachher"] <= pk["akt"]) if d["wirkung"] in VERKAUFEN else (pk["nachher"] >= pk["akt"]) if d["wirkung"] == "halten" else None
    r["belegt"] = belegt(con, sorted(pr), t, t_ende)
    # Annahmen: Bestand/Gold aus einer spaeteren Aufnahme
    aufn = [i for x in eing["bestand"].values() for i in (x.get("aufnahmen") or [])]
    r["bestand_angenommen"] = any(erstes_wissen["aufnahme"].get(i, 0) > t for i in aufn)
    r["gold_angenommen"] = eing.get("gold_zeit") is not None and erstes_wissen["gold"] is not None and t < erstes_wissen["gold"]
    # Kein Blick nach vorn: alle Eingaben stammen von vor t
    r["vorgriff"] = [i for i, p in pr.items() if (p.get("stand_bis") or 0) > t or (p.get("zeit") or 0) > t]
    return r


# ---------------------------------------------------------------------------
# Lauf
# ---------------------------------------------------------------------------

def lauf(con, konfig, von, bis, schritt=3600, einheiten=None, wissen="zeit", hysterese=True, absatz="vorsichtig"):
    """Backtest von `von` bis `bis` (Unix-Sekunden) im Abstand `schritt` (Modulkopf). einheiten: Kennungen/Namen oder None (die
    Einheiten der Engine). Gibt dict(von, bis, schritt, wissen, daten_ende, einheiten{kennung: dict(name, schritte, kennzahlen)},
    gesamt, laufzeit, annahmen, fehler) zurueck. Liest nur."""
    from .. import marktdaten
    from .. import engine
    from . import fall as _fall, halte as _halte
    t_start = time.perf_counter()
    m = marktdaten.markt(con, konfig)
    mid = m["id"] if m else None
    daten_ende = con.execute("SELECT MAX(zeit) FROM main.oeff_preis WHERE markt_id=? AND aufloesung='h'", (mid,)).fetchone()[0] if mid else None
    daten_ende = daten_ende or bis
    ke = engine.einstellungen(konfig)
    anteil = float(ke["anteil_absatz"])
    eingetragen = engine.einheiten(con, konfig)
    fest = None if einheiten is None else [x for x in (_fall.einheit(con, n) for n in einheiten) if x]
    mit_kontext = hasattr(engine, "kontext")
    erstes_wissen = dict(aufnahme={z[0]: z[1] for z in con.execute("SELECT id, bekannt_seit FROM main.bestand_aufnahme")},
                         gold=con.execute("SELECT MIN(bekannt_seit) FROM main.gold_stand").fetchone()[0])
    verlauf = Verlauf(con, mid, konfig, absatz)
    aus = dict(von=von, bis=bis, schritt=schritt, wissen=wissen, absatz=absatz, daten_ende=daten_ende, einstellungen={k: v for k, v in ke.items() if k != "einheiten"},
               einheiten={}, fehler=[], annahmen=[])
    zeit_engine = zeit_bewertung = 0.0
    alle_einheiten = {}
    with wissensstand(con, wissen), markt_zwischenspeicher(con) as zaehler:
        t = von
        while t <= bis:
            # Ein Kontext je Schritt (Preisdatei, Markt, Bestand, Preisbilder einmal); Einheiten: was die Engine zu t haette
            a = time.perf_counter()
            k = engine.kontext(con, konfig, t, bis=t) if mit_kontext else None
            liste = fest if fest is not None else _universum(k, eingetragen)
            zeit_engine += time.perf_counter() - a
            for e in liste:
                alle_einheiten.setdefault(e["kennung"], e)
                eintrag = aus["einheiten"].setdefault(e["kennung"], dict(name=e["name"], rolle=e.get("rolle") or "einheit", schritte=[]))
                try:
                    a = time.perf_counter()
                    d = engine.rechne(con, konfig, t, e, bis=t, kontext=k) if k is not None else engine.rechne(con, konfig, t, e, bis=t)
                    zeit_engine += time.perf_counter() - a
                    if d is None:
                        continue
                    a = time.perf_counter()
                    r = bewerte(con, verlauf, e, d, daten_ende, anteil, erstes_wissen)
                    if hysterese:
                        vorher = eintrag.get("_offen")
                        h = _halte.hysterese(d, vorher)
                        h["id"] = len(eintrag["schritte"]) + 1
                        eintrag["_offen"] = h
                        r["gehalten"] = h["wirkung"]
                        r["gehalten_aktion"] = h["aktion"]
                        r["beibehalten"] = h.get("beibehalten") or 0
                        if h.get("beibehalten") and h.get("plan"):
                            s = struktur(e, d["eingaben"])
                            r["gehalten_sim"] = simuliere(verlauf, s, h["plan"], h.get("mix"), d["eingaben"]["preise"], t, r["ende"],
                                                          max(1 / 24, (d["horizont_bis"] - t) / TAG), anteil, r["gekuerzt"])["wert"]
                        else:
                            r["gehalten_sim"] = r["gewaehlt_sim"]
                    zeit_bewertung += time.perf_counter() - a
                    eintrag["schritte"].append(r)
                except Exception as x:                   # ein kaputter Schritt haelt den Lauf nicht auf
                    aus["fehler"].append("%s %d: %s: %s" % (e["kennung"], t, type(x).__name__, x))
            t += schritt
        aus["markt"] = dict(zaehler)
    for k, eintrag in aus["einheiten"].items():
        eintrag.pop("_offen", None)
        eintrag["kennzahlen"] = kennzahlen(eintrag["schritte"])
        eintrag["belegt_zeitraum"] = belegt(con, sorted(_items(alle_einheiten.get(k))), von, max(bis, daten_ende))
    alle = [r for x in aus["einheiten"].values() for r in x["schritte"]]
    aus["gesamt"] = kennzahlen(alle)
    # Nur die Entscheidungen, die etwas tun (nicht halten): dort entsteht oder verschwindet Gold; dazu je Rolle (einheit, lager, kette)
    aus["aktiv"] = kennzahlen([r for r in alle if r["wirkung"] != "halten"])
    for k in ("flattern", "flattern_aktion", "flattern_mit_hysterese", "flattern_aktion_mit_hysterese"):
        aus["aktiv"].pop(k, None)                      # Wechsel gibt es nur in der Folge je Einheit, nicht in einer Auswahl
    aus["je_rolle"] = {}
    for x in aus["einheiten"].values():
        aus["je_rolle"].setdefault(x.get("rolle") or "einheit", []).extend(x["schritte"])
    aus["je_rolle"] = {k: kennzahlen(v) for k, v in aus["je_rolle"].items()}
    n = len(alle)
    aus["laufzeit"] = dict(sekunden=round(time.perf_counter() - t_start, 2), engine=round(zeit_engine, 2), bewertung=round(zeit_bewertung, 2),
                           entscheidungen=n, ms_je_entscheidung=round(1000 * (time.perf_counter() - t_start) / n, 1) if n else None)
    if wissen == "zeit":
        aus["annahmen"].append("Wissensstand rekonstruiert: Preis-Stundenpunkte gelten ab Zeit + 1 Std., Tagespunkte ab Zeit + 25 Std.; "
                               "Kennzahlen, Orderbuch und TSM-Stände nach echtem bekannt_seit")
    if any(r["bestand_angenommen"] for r in alle):
        aus["annahmen"].append("Bestand vor der ersten Bestandsaufnahme: erste spätere Aufnahme angenommen (%d Entscheidungen)"
                               % sum(1 for r in alle if r["bestand_angenommen"]))
    if any(r["gold_angenommen"] for r in alle):
        aus["annahmen"].append("Gold vor dem ersten Goldstand: erster späterer Stand angenommen")
    aus["annahmen"].append("Bedarf und Listen nach heutigem Stand (wie engine.rechne mit bis)")
    return aus


def _items(e):
    if not e:
        return set()
    return set(([e["produkt"]] + [z for z, _ in e["zutaten"]]) if e["art"] == "kette" else [e["item"]])


def _universum(k, eingetragen):
    """Die Einheiten, die die Engine zum Zeitpunkt des Kontexts rechnen wuerde (umfang.universum; ohne den Rollout die eingetragenen).
    Im Rueckblick ohne Wetten: Deren Vorauswahl braucht den juengsten Marktstand (umfang.uebersicht ist im Rueckblick leer)."""
    if k is None:
        return eingetragen
    try:
        from . import umfang
    except ImportError:
        return eingetragen
    return umfang.universum(k, eingetragen)


# ---------------------------------------------------------------------------
# Kennzahlen
# ---------------------------------------------------------------------------

def _quote(xs):
    xs = [x for x in xs if x is not None]
    return (round(sum(1 for x in xs if x) / len(xs), 3), len(xs)) if xs else (None, 0)


def _mittel(xs):
    xs = [x for x in xs if x is not None]
    return int(sum(xs) / len(xs)) if xs else None


def _korrelation(a, b):
    if len(a) < 3:
        return None
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    return round(sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb), 3)


def _flattern(folge):
    return sum(1 for a, b in zip(folge, folge[1:]) if a != b)


def kennzahlen(schritte):
    """Kennzahlen ueber Schritte (Modulkopf). Gold je Entscheidung als Mittel (die Horizonte ueberlappen sich, Summen waeren aufgeblasen)."""
    voll = [r for r in schritte if not r["gekuerzt"]]
    aus = dict(schritte=len(schritte), voll=len(voll), gekuerzt=len(schritte) - len(voll),
               bewertet=sum(1 for r in schritte if r["treffer"] is not None))
    aus["treffer"], _ = _quote(r["treffer"] for r in schritte)
    aus["treffer_tol"], _ = _quote(r["treffer_tol"] for r in schritte)
    aus["treffer_voll"], aus["n_voll"] = _quote(r["treffer"] for r in voll)
    aus["treffer_tol_voll"], _ = _quote(r["treffer_tol"] for r in voll)
    aus["treffer_ok"], aus["n_ok"] = _quote(r["treffer"] for r in schritte if r["qualitaet"] == "ok")
    if any("gehalten_sim" in r for r in schritte):
        tg = [(r["gehalten_sim"] >= r["beste_sim"]) if r.get("gehalten_sim") is not None and r["beste_sim"] is not None else None for r in schritte]
        aus["treffer_mit_hysterese"], _ = _quote(tg)
    # Gold gegen die Basislinien (Mittel je Entscheidung, Kupfer)
    for b in ("immer_verkaufen", "immer_halten"):
        aus["gegen_" + b] = _mittel([r["gewaehlt_sim"] - r["basis"][b] for r in schritte if r["gewaehlt_sim"] is not None and r["basis"].get(b) is not None])
        aus["gegen_%s_voll" % b] = _mittel([r["gewaehlt_sim"] - r["basis"][b] for r in voll if r["gewaehlt_sim"] is not None and r["basis"].get(b) is not None])
    aus["verlust_gegen_beste"] = _mittel([r["beste_sim"] - r["gewaehlt_sim"] for r in schritte if r["gewaehlt_sim"] is not None and r["beste_sim"] is not None])
    # Kalibrierung: erwarteter gegen realisierten Vorteil gegen Nichtstun
    paare = [(r["vorteil_erwartet"], r["vorteil_real"]) for r in schritte if r.get("vorteil_erwartet") is not None]
    paare_v = [(r["vorteil_erwartet"], r["vorteil_real"]) for r in voll if r.get("vorteil_erwartet") is not None]
    aus["kalibrierung"] = dict(n=len(paare), erwartet=_mittel([a for a, _ in paare]), real=_mittel([b for _, b in paare]),
                               abweichung=_mittel([abs(a - b) for a, b in paare]), korrelation=_korrelation([a for a, _ in paare], [b for _, b in paare]),
                               n_voll=len(paare_v), erwartet_voll=_mittel([a for a, _ in paare_v]), real_voll=_mittel([b for _, b in paare_v]))
    # Erwartungspreis e_h gegen den Preis am Horizont (nur volle Horizonte: e_h gilt fuer den ganzen Horizont)
    fehler, in1, in2, je_item = [], [], [], {}
    for r in voll:
        for item, p in r["preis"].items():
            if p.get("e_h") and p.get("nachher") and p.get("sigma"):
                f = p["nachher"] - p["e_h"]
                fehler.append(f / p["akt"])
                in1.append(abs(f) <= p["sigma"])
                in2.append(abs(f) <= 2 * p["sigma"])
                je_item.setdefault(item, []).append((f / p["akt"], abs(f) / p["sigma"]))
    aus["erwartungspreis"] = dict(n=len(fehler), fehler_prozent=round(100 * sum(fehler) / len(fehler), 1) if fehler else None,
                                  betrag_prozent=round(100 * sum(abs(x) for x in fehler) / len(fehler), 1) if fehler else None,
                                  in_1_sigma=_quote(in1)[0], in_2_sigma=_quote(in2)[0],
                                  je_item={i: dict(n=len(v), fehler_prozent=round(100 * sum(x for x, _ in v) / len(v), 1),
                                                   z_median=round(sorted(z for _, z in v)[len(v) // 2], 2)) for i, v in je_item.items()})
    # Flattern
    aus["flattern"] = _flattern([r["wirkung"] for r in schritte])
    aus["flattern_aktion"] = _flattern([r["aktion"] for r in schritte])
    if any("gehalten" in r for r in schritte):
        aus["flattern_mit_hysterese"] = _flattern([r["gehalten"] for r in schritte])
        aus["flattern_aktion_mit_hysterese"] = _flattern([r["gehalten_aktion"] for r in schritte])
    # Urteile
    aus["urteile"] = {}
    for u in list(URTEILE) + sorted({r["urteil"] for r in schritte} - set(URTEILE)):
        rs = [r for r in schritte if r["urteil"] == u]
        if rs:
            q, n = _quote(r["label_richtig"] for r in rs)
            aus["urteile"][u] = dict(n=len(rs), richtig=q, bewertet=n)
    aus["rechnerisch_richtig"], aus["n_rechnerisch"] = _quote(r["rechnerisch_richtig"] for r in schritte if r["urteil"] == "unklar")
    aus["rechnerisch_richtig_voll"], aus["n_rechnerisch_voll"] = _quote(r["rechnerisch_richtig"] for r in voll if r["urteil"] == "unklar")
    aus["wirkungen"] = {}
    for r in schritte:
        aus["wirkungen"][r["aktion"]] = aus["wirkungen"].get(r["aktion"], 0) + 1
    aus["beste_im_nachhinein"] = {}
    for r in schritte:
        if r["beste"]:
            aus["beste_im_nachhinein"][r["beste"]] = aus["beste_im_nachhinein"].get(r["beste"], 0) + 1
    aus["richtung_richtig"], _ = _quote(r.get("richtung_richtig") for r in schritte)
    aus["vorgriff"] = sum(1 for r in schritte if r["vorgriff"])
    aus["belegt_schritte"] = sum(1 for r in schritte if r["belegt"])
    return aus


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

def _g(k):
    """Betrag nach der Geldregel (handel\\geld.py); ohne Betrag "-"."""
    from handel import geld
    return geld.text(k, leer="-")


def _p(q):
    return "-" if q is None else "%d %%" % round(100 * q)


def _z(t):
    return time.strftime("%d.%m. %H:%M", time.localtime(t)) if t else "-"


def text(e, alle=False):
    """Der Backtest als kurzer Text fuer die Konsole. alle=False: Einheiten, die nur halten, ausgeblendet (ausser eingetragenen)."""
    z = ["Backtest Wirtschaftsengine %s bis %s, Schritt %d min, Wissen %s, Absatz %s, Daten bis %s"
         % (_z(e["von"]), _z(e["bis"]), e["schritt"] // 60, e["wissen"], e.get("absatz", "-"), _z(e["daten_ende"])),
         "Laufzeit %.1f s (Engine %.1f s, Bewertung %.1f s), %s Entscheidungen, %s ms je Entscheidung; Markt gebaut %d, aus Speicher %d"
         % (e["laufzeit"]["sekunden"], e["laufzeit"]["engine"], e["laufzeit"]["bewertung"], e["laufzeit"]["entscheidungen"],
            e["laufzeit"]["ms_je_entscheidung"], e["markt"]["gebaut"], e["markt"]["aus_speicher"])]
    zeigen, still = [], 0
    for k, x in e["einheiten"].items():
        if alle or (x.get("rolle") or "einheit") == "einheit" or any(w not in ("halten", "nichts") for w in x["kennzahlen"]["wirkungen"]):
            zeigen.append((k, x))
        else:
            still += 1
    gesamt = [("gesamt", dict(name="Gesamt", kennzahlen=e["gesamt"]))]
    if e.get("aktiv"):
        gesamt.append(("aktiv", dict(name="Gesamt, nur Entscheidungen mit Wirkung (nicht halten)", kennzahlen=e["aktiv"])))
    for r, m in sorted((e.get("je_rolle") or {}).items()):
        gesamt.append(("rolle " + r, dict(name="Rolle %s" % r, kennzahlen=m)))
    if still:
        z.append("(%d Einheiten ohne jede Empfehlung außer halten/egal ausgeblendet; alle mit --alle oder --json)" % still)
    for k, x in zeigen + gesamt:
        m = x["kennzahlen"]
        if not m["schritte"]:
            z.append("\n%s (%s): keine Schritte" % (x["name"], k))
            continue
        z.append("\n%s (%s): %d Schritte, %d mit vollem Horizont, %d gekürzt; Wirkungen %s"
                 % (x["name"], k, m["schritte"], m["voll"], m["gekuerzt"], ", ".join("%s %d" % kv for kv in sorted(m["wirkungen"].items()))))
        z.append("  Treffer %s (mit Toleranz %s; voller Horizont %s von %d; Daten ok %s von %d; mit Hysterese %s)"
                 % (_p(m["treffer"]), _p(m["treffer_tol"]), _p(m["treffer_voll"]), m["n_voll"], _p(m["treffer_ok"]), m["n_ok"],
                    _p(m.get("treffer_mit_hysterese"))))
        z.append("  Gold je Entscheidung: gegen immer verkaufen %s, gegen immer halten %s, Abstand zur besten Alternative %s"
                 % (_g(m["gegen_immer_verkaufen"]), _g(m["gegen_immer_halten"]), _g(m["verlust_gegen_beste"])))
        c = m["kalibrierung"]
        z.append("  Vorteil gegen Nichtstun: erwartet %s, real %s, |Abweichung| %s, Korrelation %s (n %d)"
                 % (_g(c["erwartet"]), _g(c["real"]), _g(c["abweichung"]), c["korrelation"] if c["korrelation"] is not None else "-", c["n"]))
        p = m["erwartungspreis"]
        if p["n"]:
            z.append("  Erwartungspreis e_h: Fehler %s %% (Betrag %s %%), innerhalb 1 sigma %s, 2 sigma %s (n %d, volle Horizonte)"
                     % (p["fehler_prozent"], p["betrag_prozent"], _p(p["in_1_sigma"]), _p(p["in_2_sigma"]), p["n"]))
        if "flattern" in m:
            z.append("  Flattern: Wirkung %d, Aktion %d; mit Hysterese %s / %s" % (m["flattern"], m["flattern_aktion"], m.get("flattern_mit_hysterese", "-"),
                                                                                 m.get("flattern_aktion_mit_hysterese", "-")))
        z.append("  Urteile: " + ", ".join("%s %d (richtig %s von %d)" % (u, v["n"], _p(v["richtig"]), v["bewertet"]) for u, v in m["urteile"].items())
                 + ("; unklar, rechnerisch vorn hätte gestimmt: %s von %d (voller Horizont %s von %d)"
                    % (_p(m["rechnerisch_richtig"]), m["n_rechnerisch"], _p(m["rechnerisch_richtig_voll"]), m["n_rechnerisch_voll"]) if m["n_rechnerisch"] else ""))
        z.append("  Beste im Nachhinein: " + ", ".join("%s %d" % kv for kv in sorted(m["beste_im_nachhinein"].items())))
        if x.get("belegt_zeitraum"):
            z.append("  Belegt im Zeitraum: " + ", ".join("%s verkauft %d für %s, gekauft %d" % (i, b["verkauft"], _g(b["erloes"]), b["gekauft"])
                                                          for i, b in x["belegt_zeitraum"].items()))
        if m["vorgriff"]:
            z.append("  ACHTUNG: %d Schritte mit Eingaben nach t" % m["vorgriff"])
    if e["annahmen"]:
        z.append("\nAnnahmen: " + "; ".join(e["annahmen"]))
    if e["fehler"]:
        z.append("Fehler (%d): %s" % (len(e["fehler"]), "; ".join(e["fehler"][:5])))
    return "\n".join(z)
