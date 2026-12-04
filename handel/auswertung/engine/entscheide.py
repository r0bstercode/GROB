"""Die Entscheidung einer Einheit (Plan Wirtschaftsengine, Abschnitte 2 bis 4): alle Aufteilungen der Menge durchrechnen, die beste
waehlen, Grenzpreis, Rueckfall, Vorteil, Datenqualitaet. Nur rechnen; gespeichert wird in halte.py.

Aufteilung (ein "Plan") einer Warenkette Rohstoff R -> Produkt P, alle Mengen ganze Stueck bzw. Herstellungen:
  Pflicht   Bedarf (Listen, Festlegung) bleibt liegen; fehlt Produkt, wird es hergestellt (kb) oder fertig gekauft (f). Hart.
  frei      Rohstoff ueber dem Bedarf: verkaufen (xs), Haendler (xh), verarbeiten und verkaufen (ks), Rest halten.
            Produkt ueber dem Bedarf: verkaufen (ys), Haendler (yh), Rest halten.
  Zukauf    Rohstoff kaufen, verarbeiten, verkaufen (b, Investition): Topf Handel und Gold; was bis zum Horizont nicht
            absetzbar ist, zaehlt nur mit dem Haendlerpreis (Liquiditaet). Bei einer Einheit ohne Rezept: kaufen und halten.
Wert eines Plans = Summe der Bewertungen (bewertung.py) minus Kaeufe (Orderbuch, Haendlerzutaten). Gesucht wird in Bloecken
(0, Bedarf, Viertel, Absatzgrenzen, alles); kein Solver.

Jeder Plan bekommt eine Bezeichnung nach seinem groessten freien Teil: verkaufen, haendler, verarbeiten_verkaufen, kaufen_jetzt,
sonst halten. Die Alternativen sind der beste Plan je Bezeichnung, dazu verarbeiten_behalten und roh_verkaufen_fertig_kaufen
(wie der Bedarf gedeckt wird) und nichts (Referenz: alles halten, nichts kaufen).

Urteil: nichts (Vorteil gegen Halten unter der Wesentlichkeit max(50 s, 2 %)), gleichwertig (Halten auf einer Seite und Vorteil
innerhalb einer Streuung der gehaltenen Menge), unklar (verkauft wuerde ein Item mit duennen Daten), sonst sicher. In den ersten
drei Faellen ist die Wirkung "halten", und der Grenzpreis sagt, ab wann die andere Seite gewinnt.

Raidtermin (S16, _raidtermin): Vor einem Raidtermin aus ereignisse.toml wird ein Raid-Verbrauchsgut nicht verkauft, sondern gehalten
("halten bis Raidstart"); ab dem Vorabend (fall.raid_kipp) wieder eingestellt, mit der laengsten Laufzeit. Zahlen und Fenster in fall.raid_lage.
"""

import math
import time

from . import bewertung, preise

ETIKETTEN = ("verkaufen", "haendler", "halten", "verarbeiten_verkaufen", "kaufen_jetzt")
VORRANG = ("verarbeiten_verkaufen", "verkaufen", "kaufen_jetzt", "haendler")
WORT = dict(verkaufen="verkaufen", haendler="zum Händler", halten="halten", verarbeiten_verkaufen="verarbeiten und verkaufen",
            kaufen_jetzt="zukaufen (Investition)", verarbeiten_behalten="für den Bedarf herstellen",
            roh_verkaufen_fertig_kaufen="roh verkaufen und fertig kaufen", nichts="nichts tun", gleichwertig="gleichwertig, halten möglich",
            unklar="unklar, halten möglich")


def raster(hoechstens, extra=(), teile=8):
    """Mengen, die durchgerechnet werden: 0, Bruchteile, alles und besondere Punkte (Bedarf, Absatzgrenze)."""
    if hoechstens <= 0:
        return [0]
    w = {0, hoechstens}
    for i in range(1, teile):
        w.add(hoechstens * i // teile)
    for e in extra:
        if 0 <= e <= hoechstens:
            w.add(int(e))
    return sorted(w)


def _geld(k):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(k)


# Risiko ([engine] risiko, Robs Entscheidung vom 1.12.2026: "zum Start ist alles Spielgeld"): mutig halbiert den Unsicherheitsabschlag
# lambda und erlaubt bei duennen Daten eine kleine, als unsicher markierte Empfehlung, wenn der Vorteil klar ist; vorsichtig ist der MVP.
LIQUIDITAET_HAENDLER = 0.5      # Lagerposten ohne Absatz: Haendler, wenn er mindestens die Haelfte des Haltewerts bringt
RISIKO = dict(mutig=dict(lambda_faktor=0.5, unsicher=True), vorsichtig=dict(lambda_faktor=1.0, unsicher=False))   # lambda 1,0: mutig 0,5


def risiko(ke):
    return RISIKO.get(ke.get("risiko") or "vorsichtig", RISIKO["vorsichtig"])


def wirksames_lambda(ke):
    return float(ke["lambda"]) * risiko(ke)["lambda_faktor"]


class Rechnung:
    """Haelt Fall, Preisbilder und Einstellungen; bewertet Plaene."""

    def __init__(self, fall, pb, ke):
        self.fall, self.pb, self.ke = fall, pb, ke
        self.tage = fall["tage"]
        self.lam = wirksames_lambda(ke)
        self.bw = bewertung.Bewertung(pb, self.tage, self.lam, float(ke["anteil_absatz"]))
        self.anteil_zukauf = float(ke.get("anteil_absatz_zukauf", ke["anteil_absatz"]))
        self.max_einsatz = int(ke.get("wette_max_einsatz_kupfer") or 0)
        self.rolle = fall["einheit"].get("rolle") or "einheit"
        # Wesentlichkeit: eingetragene Einheiten max(50 s, 2 %), Auto-Einheiten (Lager, Kette, Wette) 1 g (Backtest 1.12.2026)
        self.wes_kupfer = int(ke["wesentlich_kupfer"]) if self.rolle == "einheit" else int(ke.get("wesentlich_kupfer_auto", ke["wesentlich_kupfer"]))
        self.zwischen = {i: v for i, v in (fall.get("zwischen") or {}).items() if all(z in pb for z, _ in v["zutaten"])}
        e = fall["einheit"]
        self.kette = e["art"] == "kette"
        je = fall["je"]
        self.zukauf_zutaten, self.weitere = [], []          # Haendlerzutaten je Herstellung, weitere AH-Zutaten (werden gekauft)
        if self.kette:
            self.P = e["produkt"]
            self.a = e["ausbeute"]
            eigen = [(i, n) for i, n in e["zutaten"] if not pb[i].get("HE")]
            self.zukauf_zutaten = [(i, n) for i, n in e["zutaten"] if pb[i].get("HE")]
            haupt = eigen[0] if eigen else e["zutaten"][0]
            self.R, self.mr = haupt[0], haupt[1]
            self.weitere = [(i, n) for i, n in eigen[1:]]
            self.haendler_je = sum(pb[i]["HE"] * n for i, n in self.zukauf_zutaten)
        else:
            self.R, self.mr, self.P, self.a, self.haendler_je = e["item"], 1, None, 1, 0
        r = je[self.R]
        self.r_tot, self.need_r = r["bestand"], r["bedarf"]
        self.r_frei = max(0, self.r_tot - self.need_r)
        self.r_fehlt = max(0, self.need_r - self.r_tot)
        if self.kette:
            p = je[self.P]
            self.p_tot, self.need_p = p["bestand"], p["bedarf"]
            self.p_ueber = max(0, self.p_tot - self.need_p)
            self.n_rest = max(0, self.need_p - self.p_tot)
        else:
            self.p_tot = self.need_p = self.p_ueber = self.n_rest = 0
        self.kann = bool(fall.get("kann")) if self.kette else False

    # --- Kosten je Herstellung ----------------------------------------------------------------------------------------
    def _weitere_kosten(self, herstellungen, bw=None):
        bw = bw or self.bw
        k, rest = 0, 0
        for i, n in self.weitere:
            x = bw.zutat(i, herstellungen * n, self.zwischen.get(i))
            k += x["kupfer"]
            rest += x["rest"]
        return k, rest

    # --- Wert eines Plans ---------------------------------------------------------------------------------------------
    def wert(self, p, bw=None):
        """p: dict(kb, f, ks, xs, xh, b, ys, yh). Gibt dict(wert, kosten, invest, ungedeckt, gehalten{item: n}, teile) zurueck."""
        bw = bw or self.bw
        R, P = self.R, self.P
        roh_rest = self.r_frei - (p["kb"] + p["ks"]) * self.mr - p["xs"] - p["xh"]
        v = bw.verkaufen(R, p["xs"])
        w = v["wert"] - bw.halten(R, v["rest"]) + bw.haendler(R, p["xh"])
        kosten, invest, ungedeckt = 0, 0, 0
        gehalten = {R: roh_rest + v["rest"]}
        risiko = {}
        if self.kette:
            herst = p["kb"] + p["ks"] + p["b"]
            haendler_k = herst * self.haendler_je
            weit, weit_rest = self._weitere_kosten(herst, bw)
            kosten += haendler_k + weit
            ungedeckt += weit_rest
            f = bw.einkauf(P, p["f"]) if p["f"] else None
            if f:
                kosten += f["kupfer"]
                ungedeckt += f["rest"]
            zuk = bw.einkauf(R, p["b"] * self.mr) if p["b"] else None
            if zuk:
                kosten += zuk["kupfer"]
                invest += zuk["kupfer"] + p["b"] * self.haendler_je + (weit * p["b"] // herst if herst else 0)
                if zuk["rest"]:
                    return None                                    # Zukauf nicht gedeckt: dieser Plan geht nicht
            ueber = self.p_ueber + max(0, p["kb"] * self.a - self.n_rest)
            prod_rest = ueber - p["ys"] - p["yh"]
            # Zugekauftes ist hoechstens mit anteil_absatz_zukauf absetzbar; was darueber liegt, zaehlt nur mit dem Haendler
            b_menge = p["b"] * self.a
            b_abs = min(b_menge, bewertung.absetzbar(bw.pb[P], b_menge, self.tage, self.anteil_zukauf)) if b_menge else 0
            menge_v = p["ys"] + p["ks"] * self.a + b_abs
            vp = bw.verkaufen(P, menge_v)
            # Unverkauftes geht zuerst auf die zugekaufte Menge; sie zaehlt dann nur mit dem Haendler (Liquiditaet bis zum Horizont).
            rest_inv = min(vp["rest"], b_abs)
            w_p = vp["wert"] - bw.halten(P, vp["rest"]) + bw.halten(P, vp["rest"] - rest_inv) + bw.haendler(P, rest_inv + b_menge - b_abs)
            w += w_p + bw.haendler(P, p["yh"]) + bw.halten(P, prod_rest)
            gehalten[P] = prod_rest + vp["rest"] - rest_inv
            # Preisrisiko des Zukaufs: was erst nach Tag 0 verkauft wird, traegt die Streuung bis zum Horizont (Backtest 1.12.2026)
            if b_abs:
                tag0 = bewertung.absetzbar(bw.pb[P], b_abs, 1, self.anteil_zukauf)
                risiko[P] = max(0, b_abs - rest_inv - tag0)
            # Die Haltewerte gehoeren zum Wert: Was liegen bleibt, ist am Horizont noch da (zum erwarteten Preis, mit Abschlag).
            w += bw.halten(R, roh_rest + v["rest"])
            w -= kosten
        else:
            if self.r_fehlt:
                f = bw.einkauf(R, self.r_fehlt)
                kosten += f["kupfer"]
                ungedeckt += f["rest"]
            if p["b"]:
                zuk = bw.einkauf(R, p["b"])
                if zuk["rest"]:
                    return None
                kosten += zuk["kupfer"]
                invest += zuk["kupfer"]
                # gekauft, um spaeter zu verkaufen: nur was bis zum Horizont absetzbar ist, zaehlt mit dem Haltewert, der Rest mit dem Haendler
                absatz = bewertung.absetzbar(bw.pb[R], p["b"], self.tage, self.anteil_zukauf)
                w += bw.halten(R, roh_rest + v["rest"] + absatz) + bw.haendler(R, p["b"] - absatz)
                gehalten[R] = roh_rest + v["rest"] + absatz
            else:
                w += bw.halten(R, roh_rest + v["rest"])
            w -= kosten
        return dict(wert=int(w), kosten=kosten, invest=invest, ungedeckt=ungedeckt, gehalten=gehalten, roh_rest=roh_rest, risiko=risiko)

    def zulaessig(self, p, r):
        if r is None:
            return False
        if r["kosten"] > self.fall["verfuegbar"]:
            return False
        if p["b"] and r["invest"] > self.fall["topf_handel"]:
            return False
        if p["b"] and self.max_einsatz and r["invest"] > self.max_einsatz:
            return False                                       # hoechstens wette_max_einsatz_kupfer je Zukauf
        return True

    @staticmethod
    def etikett(p, kette, mr=1):
        teile = dict(verkaufen=p["xs"] + p["ys"], haendler=p["xh"] + p["yh"], verarbeiten_verkaufen=p["ks"] * mr, kaufen_jetzt=p["b"] * mr)
        groesst = max(teile.values())
        if groesst <= 0:
            return "halten"
        return next(k for k in VORRANG if teile[k] == groesst)

    # --- Aufzaehlen ---------------------------------------------------------------------------------------------------
    def plaene(self):
        """Alle Plaene im Raster. Gibt [(p, r)] zurueck (nur zulaessige)."""
        aus = []
        pbR = self.pb[self.R]
        absatz_r = bewertung.absetzbar(pbR, 10 ** 9, self.tage, float(self.ke["anteil_absatz"]))
        max_c = self.r_frei // self.mr if (self.kette and self.kann) else 0
        kb_max = min(max_c, -(-self.n_rest // self.a)) if self.n_rest else 0
        kb_werte = raster(kb_max, teile=4)
        b_max = 0
        if self.fall["verfuegbar"] > 0 and (self.kette and self.kann or not self.kette) and pbR.get("akt"):
            # Zukauf hoechstens bis Topf und Gold zum Preis der ersten Stufe; das Orderbuch begrenzt zusaetzlich (rest > 0 faellt weg)
            preis = max(1, pbR["akt"]) * self.mr + self.haendler_je
            # Je Zukauf hoechstens wette_anteil_topf des Topfs (Wetten verteilen), und Liquiditaet: hoechstens wette_anteil_markt der
            # heute gelisteten Menge des Verkaufsguts (die Verkaeufe je Tag des Anbieters zaehlen Umlisten mit und sind zu hoch)
            topf = min(self.fall["topf_handel"], self.fall["verfuegbar"]) * float(self.ke.get("wette_anteil_topf", 0.25))
            if self.max_einsatz:
                topf = min(topf, self.max_einsatz)
            b_max = int(topf // max(1, preis))
            ziel = self.pb[self.P] if self.kette else pbR
            gelistet = ziel.get("menge") or 0
            kappe = max(1, int(gelistet * float(self.ke.get("wette_anteil_markt", 0.10)))) if gelistet else 5
            # und nicht mehr, als bis zum Horizont mit anteil_absatz_zukauf absetzbar ist (Backtest: 146-g-Salmon-Kauf)
            absatz_zuk = bewertung.absetzbar(ziel, 10 ** 9, self.tage, self.anteil_zukauf)
            b_max = min(b_max, -(-kappe // max(1, self.a)), -(-absatz_zuk // max(1, self.a)), 5000)
        absatz_p = bewertung.absetzbar(self.pb[self.P], 10 ** 9, self.tage, float(self.ke["anteil_absatz"])) if self.kette else 0
        ziel_zuk = self.pb[self.P] if self.kette else pbR
        b_extra = (bewertung.absetzbar(ziel_zuk, 10 ** 9, self.tage, self.anteil_zukauf) // max(1, self.a),)
        b_werte = raster(b_max, b_extra, teile=6)
        for kb in kb_werte:
            if self.kette:
                f = max(0, self.n_rest - kb * self.a)
            else:
                f = 0
            frei_roh = self.r_frei - kb * self.mr
            ks_werte = raster(frei_roh // self.mr, (absatz_p // max(1, self.a),), teile=8) if max_c else [0]
            ueber = self.p_ueber + max(0, kb * self.a - self.n_rest)
            for ks in ks_werte:
                rest_roh = frei_roh - ks * self.mr
                # Zukauf genau bis zur Absatzgrenze nach dem eigenen Verarbeiten (sonst faellt die Mischung aus eigen und zugekauft durchs Raster)
                b_hier = sorted(set(b_werte) | ({min(b_max, absatz_p // max(1, self.a) - ks)} if self.kette and b_max and absatz_p // max(1, self.a) > ks else set()))
                for xs in raster(rest_roh, (absatz_r,), teile=8):
                    for xh in sorted({0, rest_roh - xs}):
                        for b in b_hier:
                            for ys in raster(ueber, teile=4):
                                for yh in sorted({0, ueber - ys}):
                                    p = dict(kb=kb, f=f, ks=ks, xs=xs, xh=xh, b=b, ys=ys, yh=yh)
                                    r = self.wert(p)
                                    if self.zulaessig(p, r):
                                        aus.append((p, r))
        return aus


def _mix(rg, p, r):
    """Die Teile eines Plans fuer die Ausgabe: [dict(teil, item, menge, preis?, wert?)]."""
    pb, bw = rg.pb, rg.bw
    aus = []
    R, P = rg.R, rg.P
    if rg.need_r:
        aus.append(dict(teil="behalten", item=R, menge=min(rg.need_r, rg.r_tot), grund="Bedarf"))
    if rg.kette and rg.need_p and rg.p_tot:
        aus.append(dict(teil="behalten", item=P, menge=min(rg.need_p, rg.p_tot), grund="Bedarf"))
    if not rg.kette and rg.r_fehlt:
        k = bw.einkauf(R, rg.r_fehlt)
        aus.append(dict(teil="kaufen_fertig", item=R, menge=rg.r_fehlt, grenze=k["grenzpreis"] or pb[R].get("HE"), einsatz=k["kupfer"], grund="Bedarf"))
    if p["kb"]:
        aus.append(dict(teil="verarbeiten_behalten", item=P, menge=p["kb"] * rg.a, herstellungen=p["kb"], zutat=R, zutat_menge=p["kb"] * rg.mr, grund="Bedarf"))
    if p["f"]:
        k = bw.einkauf(P, p["f"])
        aus.append(dict(teil="kaufen_fertig", item=P, menge=p["f"], grenze=k["grenzpreis"] or pb[P].get("HE"), einsatz=k["kupfer"], grund="Bedarf"))
    if p["xs"]:
        v = bw.verkaufen(R, p["xs"])
        aus.append(dict(teil="verkaufen", item=R, menge=p["xs"], preis=v["preis"], netto=v["netto"], absetzbar=v["verkauft"]))
    if p["ys"]:
        v = bw.verkaufen(P, p["ys"])
        aus.append(dict(teil="verkaufen", item=P, menge=p["ys"], preis=v["preis"], netto=v["netto"], absetzbar=v["verkauft"]))
    if p["xh"]:
        aus.append(dict(teil="haendler", item=R, menge=p["xh"], netto=bw.haendler(R, p["xh"])))
    if p["yh"]:
        aus.append(dict(teil="haendler", item=P, menge=p["yh"], netto=bw.haendler(P, p["yh"])))
    if p["ks"]:
        aus.append(dict(teil="verarbeiten_verkaufen", item=P, menge=p["ks"] * rg.a, herstellungen=p["ks"], zutat=R, zutat_menge=p["ks"] * rg.mr,
                        preis=preise.verkaufspreis(pb[P])))
    if rg.kette and rg.weitere:
        for i, n in rg.weitere:
            for h, zukauf in ((p["kb"] + p["ks"], False), (p["b"], True)):
                if h <= 0:
                    continue
                x = bw.zutat(i, h * n, rg.zwischen.get(i))
                k = bw.einkauf(i, h * n)
                aus.append(dict(teil="kaufen_zutat", item=i, menge=h * n, grenze=None if x["selbst"] else (k["grenzpreis"] or pb[i].get("akt")), einsatz=x["kupfer"],
                                selbst=x["selbst"], fuer_zukauf=zukauf, vorstufe=rg.zwischen[i]["name"] if x["selbst"] else None,
                                vorstufe_zutaten=[(z, m) for z, m in rg.zwischen[i]["zutaten"]] if x["selbst"] else None))
    if p["b"]:
        k = bw.einkauf(R, p["b"] * rg.mr)
        aus.append(dict(teil="kaufen_jetzt", item=R, menge=p["b"] * rg.mr, grenze=k["grenzpreis"] or pb[R].get("akt"),
                        einsatz=(k["kupfer"] + p["b"] * rg.haendler_je) if rg.kette else r["invest"], einsatz_gesamt=r["invest"],
                        herstellungen=p["b"] if rg.kette else None))
    for item, n in sorted(r["gehalten"].items()):
        if n > 0:
            aus.append(dict(teil="halten", item=item, menge=n, erwartet=pb[item].get("e_h")))
    return aus


def _sigma_diff(rg, r1, r2):
    """Streuung des Unterschieds zweier Plaene: gehaltene Mengen und Zugekauftes, das erst nach Tag 0 verkauft wird, tragen
    Preisrisiko bis zum Horizont (sigma_H)."""
    s = 0.0
    r1r, r2r = r1.get("risiko") or {}, r2.get("risiko") or {}
    for item in set(r1["gehalten"]) | set(r2["gehalten"]) | set(r1r) | set(r2r):
        d = abs(r1["gehalten"].get(item, 0) + r1r.get(item, 0) - r2["gehalten"].get(item, 0) - r2r.get(item, 0))
        s += (rg.bw.sigma(item) * d) ** 2
    return int(math.sqrt(s))


def _risiko(rg, r):
    """Preisrisiko eines Plans bis zum Horizont: Summe sigma_H x (gehaltene Menge + Zugekauftes, das nach Tag 0 verkauft wird)."""
    rr = r.get("risiko") or {}
    return sum(rg.bw.sigma(i) * (r["gehalten"].get(i, 0) + rr.get(i, 0)) for i in set(r["gehalten"]) | set(rr))


def _schluessel(rg, a, b):
    """Das Item, dessen Preis zwischen zwei Bezeichnungen entscheidet (fuer den Grenzpreis)."""
    for x in (a, b):
        if x in ("verarbeiten_verkaufen", "kaufen_jetzt") and rg.kette:
            return rg.P
    for x in (a, b):
        if x == "verkaufen":
            return rg.R if rg.r_frei or not rg.kette else rg.P
    return rg.R


def _wert_bei(rg, p, item, akt):
    pb2 = dict(rg.pb)
    pb2[item] = preise.mit_preis(rg.pb[item], akt)
    bw = bewertung.Bewertung(pb2, rg.tage, rg.lam, float(rg.ke["anteil_absatz"]))
    r = rg.wert(p, bw)
    return r["wert"] if r else None


def _preis_fuer(rg, item, f_ziel, p_w, p_c, richtung_suche):
    """Sucht den aktuellen Preis von item, bei dem V(c) - V(w) = f_ziel. richtung_suche: 1 = nach oben, -1 = nach unten. None ohne Treffer."""
    akt = rg.pb[item].get("akt")
    if not akt:
        return None

    def f(s):
        a = _wert_bei(rg, p_c, item, akt * s)
        b = _wert_bei(rg, p_w, item, akt * s)
        return None if a is None or b is None else a - b - f_ziel
    lo, hi = (1.0, 8.0) if richtung_suche > 0 else (0.05, 1.0)
    flo, fhi = f(lo), f(hi)
    if flo is None or fhi is None or (flo > 0) == (fhi > 0):
        return None
    for _ in range(40):
        mid = (lo + hi) / 2
        fm = f(mid)
        if fm is None:
            return None
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return int(round(akt * (lo + hi) / 2))


def _graue_ware(rg, aus, hinweis="graue Ware"):
    """Graue Ware (Itemqualitaet 0) mit Haendlerpreis: immer zum Haendler (das Haendlerurteil der alten Regel bleibt). Ebenso weisse
    Ware im Lager, deren Haendlerpreis ueber dem AH-Netto liegt (Backtest 1.12.2026, Vorschlag 8)."""
    p = dict(kb=0, f=0, ks=0, xs=0, xh=rg.r_frei, b=0, ys=0, yh=0)
    r = rg.wert(p)
    h = rg.bw.haendler(rg.R, rg.r_frei)
    alt = [dict(name="haendler", wort=WORT["haendler"], wert=r["wert"], menge=rg.r_frei, mix=_mix(rg, p, r), plan=p, sigma=0, ausgeschlossen=None,
                hinweis=hinweis, duenn=False)]
    for name in ("verkaufen", "halten", "verarbeiten_verkaufen", "kaufen_jetzt", "nichts"):
        alt.append(dict(name=name, wort=WORT.get(name, name), wert=None, menge=None, mix=None, sigma=None, ausgeschlossen="%s geht zum Händler" % hinweis,
                        hinweis=None, duenn=False))
    aus.update(alternativen=alt, aktion="haendler", wirkung="haendler", urteil="sicher", kopf="haendler", zweitbeste=None, plan=p, mix=_mix(rg, p, r),
               wert=r["wert"], vorteil=0, vorteil_kopf=0, sigma=0, schwelle=rg.wes_kupfer, wesentlich=rg.wes_kupfer,
               grund=("Graue Ware: zum Händler, bringt %s." if hinweis == "graue Ware" else "Händler bringt mehr als das Auktionshaus: %s.") % _geld(h),
               warteschlange=[])
    return aus


def _klein(rg, p, anteil):
    """Derselbe Plan in kleiner Menge (unsicheres Urteil): verkaufte, verarbeitete und zugekaufte Teile auf anteil, mindestens 1."""
    q = dict(p)
    for k in ("xs", "ys", "ks", "b"):
        if q[k] > 0:
            q[k] = max(1, int(math.ceil(q[k] * anteil)))
    r = rg.wert(q)
    return (q, r) if rg.zulaessig(q, r) else (p, rg.wert(p))


def datenstand_von(fall, pb):
    """Datenstand einer Entscheidung: der schwaechste Zustand ihrer Items (Preisbild datenstand) mit dessen Grund; bei mehreren Items
    mit dem Itemnamen davor. Preisbilder ohne datenstand (feste Bilder in Tests) zaehlen nicht. Gibt (zustand, grund) zurueck."""
    from .. import datenstand
    da = [(i, pb[i]) for i in fall["items"] if i in pb and pb[i].get("datenstand")]
    if not da:
        return None, None
    i, p = max(da, key=lambda x: datenstand.RANG.get(x[1]["datenstand"], 2))
    grund = p.get("datenstand_grund")
    if grund and len(da) > 1:
        grund = "%s: %s" % (p.get("name") or i, grund)
    return p["datenstand"], grund


def entscheide(fall, pb, ke):
    """Die Entscheidung als dict (Modulkopf). pb: {item: Preisbild}. ke: [engine]-Einstellungen. Traegt datenstand und
    datenstand_grund (datenstand_von)."""
    aus = _entscheide(fall, pb, ke)
    aus["datenstand"], aus["datenstand_grund"] = datenstand_von(fall, pb)
    return aus


def _entscheide(fall, pb, ke):
    rg = Rechnung(fall, pb, ke)
    annahmen = list(fall["annahmen"]) + [a for i in fall["items"] for a in pb[i]["annahmen"]]
    haendler_besser = (rg.rolle == "lager" and pb[rg.R].get("item_qualitaet") == 1 and pb[rg.R]["H"] > 0 and rg.r_frei > 0 and
                       bool(pb[rg.R].get("akt")) and (bewertung.netto(rg.r_frei, max(preise.verkaufspreis(pb[rg.R]), pb[rg.R].get("e_h") or 0),
                                                                      pb[rg.R]["chance"], pb[rg.R]["H"]) <= rg.r_frei * pb[rg.R]["H"]))
    if not rg.kette and (pb[rg.R].get("item_qualitaet") == 0 or haendler_besser) and pb[rg.R]["H"] > 0 and rg.r_frei > 0 and not rg.r_fehlt:
        aus = dict(einheit=fall["einheit"]["kennung"], name=fall["einheit"]["name"], art="item", zeit=fall["jetzt"], bis=fall["bis"],
                   horizont_bis=fall["horizont_bis"], annahmen=annahmen, grenzpreis=None, umschlag_preis=None, umschlag_richtung=None, schluessel_item=rg.R,
                   rueckfall=None, qualitaet=pb[rg.R]["qualitaet"], qualitaet_je_item={rg.R: pb[rg.R]["qualitaet"]}, lambda_wirksam=rg.lam,
                   risiko_einstellung=ke.get("risiko") or "vorsichtig")
        return _graue_ware(rg, aus, "graue Ware" if pb[rg.R].get("item_qualitaet") == 0 else "weiße Ware")
    plaene = rg.plaene()
    if rg.kette:
        annahmen += ["%s: %d × %s je Herstellung beim Händler" % (rg.fall["einheit"]["name"], n, pb[i]["name"]) for i, n in rg.zukauf_zutaten]
        if rg.weitere:
            annahmen.append("Weitere Zutaten werden über das Orderbuch gekauft: %s" % ", ".join(pb[i]["name"] for i, _ in rg.weitere))
    aus = dict(einheit=fall["einheit"]["kennung"], name=fall["einheit"]["name"], art=fall["einheit"]["art"], zeit=fall["jetzt"], bis=fall["bis"],
               horizont_bis=fall["horizont_bis"], annahmen=annahmen, alternativen=[], mix=[], aktion="halten", wirkung="halten", urteil="unklar",
               vorteil=0, zweitbeste=None, grenzpreis=None, umschlag_preis=None, umschlag_richtung=None, schluessel_item=rg.R, rueckfall=None,
               sigma=0, schwelle=0, qualitaet=min((pb[i]["qualitaet"] for i in fall["items"]), key=("keine", "duenn", "ok").index),
               qualitaet_je_item={i: pb[i]["qualitaet"] for i in fall["items"]}, grund="", warteschlange=[], plan=None, lambda_wirksam=rg.lam,
               risiko_einstellung=ke.get("risiko") or "vorsichtig")
    if not plaene:
        aus.update(urteil="unklar", aktion="unklar", grund="Kein zulässiger Plan: Bedarf, Gold oder Preise fehlen.")
        aus["warteschlange"] = [i for i in fall["items"] if pb[i]["qualitaet"] != "ok"]
        return aus
    # Bedarf zuerst: Plaene, die den Bedarf ganz decken, gehen vor (hart)
    min_ungedeckt = min(r["ungedeckt"] for _, r in plaene)
    if min_ungedeckt:
        annahmen.append("Bedarf nicht ganz deckbar: %d Stück fehlen auch beim besten Plan" % min_ungedeckt)
    plaene = [(p, r) for p, r in plaene if r["ungedeckt"] == min_ungedeckt]
    # Wer ein Item mit duennen Daten verkaufen muesste, ist kein sicheres Urteil (Abschnitt 4): Solche Plaene zaehlen nur in
    # bester_alle (Hinweis in der Liste), im Rennen um das Urteil (bester) nur die uebrigen.
    def duenn_plan(p):
        verkauft = ([rg.R] if p["xs"] or (p["b"] and not rg.kette) else []) + ([rg.P] if rg.kette and (p["ys"] or p["ks"] or p["b"]) else [])
        return [i for i in verkauft if pb[i]["qualitaet"] != "ok"]
    bester, bester_alle = {}, {}
    for p, r in plaene:
        e = Rechnung.etikett(p, rg.kette, rg.mr)
        if e not in bester_alle or r["wert"] > bester_alle[e][1]["wert"]:
            bester_alle[e] = (p, r)
        if not duenn_plan(p) and (e not in bester or r["wert"] > bester[e][1]["wert"]):
            bester[e] = (p, r)
    alt = []

    def eintrag(name, pr, ausgeschlossen=None, hinweis=None):
        d = dict(name=name, wort=WORT.get(name, name), wert=None, menge=None, mix=None, sigma=None, ausgeschlossen=ausgeschlossen, hinweis=hinweis, duenn=False)
        if pr and not ausgeschlossen:
            p, r = pr
            d.update(wert=r["wert"], mix=_mix(rg, p, r), plan=p, sigma=_sigma_diff(rg, r, bester["halten"][1]) if "halten" in bester else None)
            dn = duenn_plan(p)
            if dn:
                d["duenn"] = True
                d["hinweis"] = (d["hinweis"] + "; " if d["hinweis"] else "") + "Daten dünn: %s" % ", ".join(pb[i]["name"] for i in dn)
            elif name in bester_alle and bester_alle[name][1]["wert"] > r["wert"]:
                d["hinweis"] = (d["hinweis"] + "; " if d["hinweis"] else "") + "mit dünnen Daten bis %s" % _geld(bester_alle[name][1]["wert"])
        alt.append(d)
    pbR, pbP = pb[rg.R], (pb[rg.P] if rg.kette else None)
    gruende = dict(verkaufen=None if (pbR.get("akt") or (pbP and pbP.get("akt"))) else "keine Preisdaten",
                   haendler=None if (pbR["H"] or (pbP and pbP["H"])) else "der Händler nimmt es nicht",
                   verarbeiten_verkaufen=None if rg.kette else "kein Rezept in dieser Einheit",
                   kaufen_jetzt=None)
    if rg.kette and not rg.kann:
        gruende["verarbeiten_verkaufen"] = "kein Charakter kann das Rezept"
    elif rg.kette and not pbP.get("akt"):
        gruende["verarbeiten_verkaufen"] = "kein Preis für das Produkt"
    if not (rg.r_frei or rg.p_ueber):
        for k in ("verkaufen", "haendler", "verarbeiten_verkaufen"):
            gruende[k] = gruende[k] or "kein freier Bestand über dem Bedarf"
    if fall["verfuegbar"] <= 0:
        gruende["kaufen_jetzt"] = "kein Gold verfügbar" if fall["gold"] is not None else "Gold unbekannt"
    elif not pbR.get("akt") and not pbR.get("HE"):
        gruende["kaufen_jetzt"] = "kein Preis für den Zukauf"
    elif rg.kette and not rg.kann:
        gruende["kaufen_jetzt"] = "kein Charakter kann das Rezept"
    for name in ETIKETTEN:
        g = gruende.get(name)
        if name in bester_alle and not g:
            hinweis = None
            if name == "kaufen_jetzt":
                absatz = bewertung.absetzbar(pbP if rg.kette else pbR, 10 ** 9, rg.tage, float(ke["anteil_absatz"]))
                hinweis = "bis zum Horizont absetzbar: %d Stück" % absatz
            eintrag(name, bester.get(name) or bester_alle[name], hinweis=hinweis)
        elif name == "kaufen_jetzt" and not g:
            eintrag(name, None, ausgeschlossen="Topf Handel (%s), Gold (%s) oder Orderbuch reichen für keinen Zukauf" % (_geld(fall["topf_handel"]), _geld(fall["verfuegbar"])))
        else:
            eintrag(name, None, ausgeschlossen=g or "kein zulässiger Plan")
    if rg.n_rest:
        selbst = [(p, r) for p, r in plaene if p["f"] == 0]
        fertig = [(p, r) for p, r in plaene if p["kb"] == 0]
        eintrag("verarbeiten_behalten", max(selbst, key=lambda x: x[1]["wert"]) if selbst else None,
                ausgeschlossen=None if selbst else ("kein Charakter kann das Rezept" if not rg.kann else "zu wenig eigener Rohstoff"))
        eintrag("roh_verkaufen_fertig_kaufen", max(fertig, key=lambda x: x[1]["wert"]) if fertig else None,
                ausgeschlossen=None if fertig else "fertig nicht genug zu kaufen oder Gold fehlt")
    nichts = dict(kb=0, f=0, ks=0, xs=0, xh=0, b=0, ys=0, yh=0)
    if rg.n_rest or rg.r_fehlt:
        eintrag("nichts", None, ausgeschlossen="Bedarf von %d Stück muss gedeckt werden" % (rg.n_rest or rg.r_fehlt))
    else:
        rn = rg.wert(nichts)
        eintrag("nichts", (nichts, rn) if rn else None, hinweis="Referenz: alles halten, nichts kaufen")
    aus["alternativen"] = alt

    # Beste Bezeichnung und zweitbeste (nur Plaene ohne duenne Verkaufsdaten)
    rang_alle = sorted(((k, v) for k, v in bester_alle.items() if not gruende.get(k)), key=lambda x: -x[1][1]["wert"])
    rang = sorted(((k, v) for k, v in bester.items() if not gruende.get(k)), key=lambda x: -x[1][1]["wert"])
    duenn = duenn_plan(rang_alle[0][1][0]) if rang_alle else []
    if not rang:
        rang = rang_alle[:1]
    kopf, (p_best, r_best) = rang[0]
    zweit = rang[1] if len(rang) > 1 else None
    halten = bester.get("halten")
    v_halten = halten[1]["wert"] if halten else None
    posten = max(abs(v_halten or 0), abs(r_best["wert"]))
    wesentlich = max(rg.wes_kupfer, int(float(ke["wesentlich_anteil"]) * posten))
    aus["wesentlich"] = wesentlich
    # Mutig (Abschnitt Risiko): Liegt ein Plan mit duennen Daten klar vorn – mehr als Wesentlichkeit und Streuung ueber Halten und
    # mehr als die Wesentlichkeit ueber dem besten sicheren Plan –, gibt es statt Schweigen eine kleine, unsichere Empfehlung.
    unsicher = False
    # Nicht fuer Lagerposten: dort stimmte das rechnerisch Beste bei duennen Daten nur in 49 % (Backtest 1.12.2026); sie bleiben vorsichtig.
    if risiko(ke)["unsicher"] and rg.rolle != "lager" and duenn and halten and rang_alle[0][0] != "halten":
        k_all, (p_all, r_all) = rang_alle[0]
        mehr = r_all["wert"] - v_halten
        sig_all = _sigma_diff(rg, r_all, halten[1])
        wes_all = max(rg.wes_kupfer, int(float(ke["wesentlich_anteil"]) * max(abs(v_halten), abs(r_all["wert"]))))
        # Die Streuung zaehlt nur gegen Plaene mit mehr Preisrisiko als Halten (Zukauf); Verkaufen senkt es (wie beim Urteil unten)
        if mehr > max(wes_all, sig_all if _risiko(rg, r_all) > _risiko(rg, halten[1]) else 0) and r_all["wert"] - r_best["wert"] > wes_all:
            anteil = float(ke.get("unsicher_anteil", 0.34))
            p_k, r_k = _klein(rg, p_all, anteil)
            rang = [(k_all, (p_k, r_k))] + [x for x in rang if x[0] != k_all]
            kopf, (p_best, r_best) = rang[0]
            zweit = rang[1] if len(rang) > 1 else None
            unsicher = True
            aus["unsicher_voll"] = dict(name=k_all, mehr=mehr, sigma=sig_all, anteil=anteil)
            annahmen.append("Unsicher: %s mit dünnen Daten (%s) bringt rechnerisch %s mehr als halten (Streuung %s); kleine Menge (%d %%) zum Lernen"
                            % (WORT.get(k_all), ", ".join(pb[i]["name"] for i in duenn), _geld(mehr), _geld(sig_all), round(anteil * 100)))
    vorteil = r_best["wert"] - (zweit[1][1]["wert"] if zweit else r_best["wert"])
    urteil, wirkung = "sicher", kopf
    sig = 0
    if kopf != "halten" and halten:
        sig = _sigma_diff(rg, r_best, halten[1])
        gegen_halten = r_best["wert"] - v_halten
        aus["gegen_halten"] = gegen_halten
        if gegen_halten < wesentlich:
            urteil, wirkung = "nichts", "halten"
        elif gegen_halten <= sig and _risiko(rg, r_best) > _risiko(rg, halten[1]):
            # Gleichwertig nur, wenn der Plan mehr Preisrisiko traegt als Halten (Zukauf). Wer verkauft oder verarbeitet, senkt das
            # Risiko; die Streuung spricht dann nicht fuers Halten (Backtest 1.12.2026: Righteous Orb, Halten kostete 4,2 g je Entscheidung).
            urteil, wirkung = "gleichwertig", "halten"
    elif kopf == "halten" and zweit:
        sig = _sigma_diff(rg, r_best, zweit[1][1])
        if vorteil < wesentlich:
            urteil = "nichts"
        elif vorteil <= sig:
            urteil = "gleichwertig"
    vorn_duenn = bool(duenn) and rang_alle[0][1][1]["wert"] > r_best["wert"] and not unsicher
    if unsicher:
        urteil, wirkung = "unsicher", kopf
    elif duenn_plan(p_best):                                     # nur duenne Plaene uebrig
        urteil, wirkung = "unklar", "halten"
    elif vorn_duenn and wirkung == "halten":
        urteil = "unklar"                                         # rechnerisch vorn waere ein Plan mit duennen Daten
    if vorn_duenn:
        aus["duenn_vorn"] = dict(name=rang_alle[0][0], mehr=rang_alle[0][1][1]["wert"] - r_best["wert"], items=duenn)
        annahmen.append("%s wäre rechnerisch %s vorn, aber die Daten von %s sind dünn" % (WORT.get(rang_alle[0][0]), _geld(aus["duenn_vorn"]["mehr"]),
                                                                                        ", ".join(pb[i]["name"] for i in duenn)))
    # Lagerposten mit duennen Daten und kaum Absatz (unter einem Stueck bis zum Horizont): zum Haendler, wenn er mindestens
    # LIQUIDITAET_HAENDLER des Haltewerts bringt (Backtest 1.12.2026: der Haendler war bei Lagerposten oft die beste Wahl)
    liquiditaet = False
    if rg.rolle == "lager" and urteil == "unklar" and halten and "haendler" in bester and not gruende.get("haendler") and v_halten > 0:
        vpt = pbR.get("vpt")
        if vpt is not None and vpt * float(ke["anteil_absatz"]) * rg.tage < 1 and bester["haendler"][1]["wert"] >= LIQUIDITAET_HAENDLER * v_halten:
            kopf, (p_best, r_best) = "haendler", bester["haendler"]
            zweit = ("halten", halten)
            vorteil = r_best["wert"] - v_halten
            urteil, wirkung, liquiditaet = "sicher", "haendler", True
    aus["warteschlange"] = sorted({i for i in fall["items"] if pb[i]["qualitaet"] != "ok"})
    p_w, r_w = (p_best, r_best) if wirkung == kopf else halten
    gegner = (zweit[0] if zweit else None) if wirkung == kopf else kopf
    p_c, r_c = (bester[gegner] if gegner in bester else (None, None))
    aus.update(aktion={"sicher": kopf, "unsicher": kopf, "nichts": "nichts", "gleichwertig": "gleichwertig", "unklar": "unklar"}[urteil] if not (urteil == "nichts" and kopf == "halten") else "halten",
               wirkung=wirkung, urteil=urteil, kopf=kopf, zweitbeste=gegner, plan=p_w, mix=_mix(rg, p_w, r_w), wert=r_w["wert"],
               vorteil=(r_w["wert"] - r_c["wert"]) if r_c else 0, vorteil_kopf=vorteil, sigma=sig)
    # Grenzpreis: wo die Gegenseite gleichzieht; Umschlag: wo sie um die Schwelle vorn liegt (Hysterese, Abschnitt 5)
    schwelle = max(wesentlich, int(float(ke["hysterese_sigma"]) * sig), sig if "halten" in (wirkung, gegner) else 0)
    aus["schwelle"] = schwelle
    if p_c is not None:
        item = _schluessel(rg, wirkung, gegner)
        aus["schluessel_item"] = item
        jetzt_diff = r_c["wert"] - r_w["wert"]                        # <= 0, wenn die Wirkung auch rechnerisch vorn liegt
        oben = _wert_bei(rg, p_c, item, (pb[item].get("akt") or 0) * 1.5)
        oben_w = _wert_bei(rg, p_w, item, (pb[item].get("akt") or 0) * 1.5)
        steigt = oben is not None and oben_w is not None and (oben - oben_w) > jetzt_diff
        richtung = 1 if steigt else -1
        g = _preis_fuer(rg, item, 0, p_w, p_c, richtung if jetzt_diff < 0 else -richtung)
        u = _preis_fuer(rg, item, schwelle, p_w, p_c, richtung)
        aus.update(grenzpreis=g, umschlag_preis=u, umschlag_richtung="ueber" if steigt else "unter")
        if u is not None:
            aus["rueckfall"] = "%s %s je Stück %s: %s statt %s" % ("über" if steigt else "unter", _geld(u), pb[item]["name"], WORT.get(gegner, gegner),
                                                                    WORT.get(wirkung, wirkung))
    if urteil == "unklar":
        h = sum(pb[i]["H"] * fall["je"][i]["bestand"] for i in fall["items"] if i in (rg.R, rg.P))
        aus["rueckfall"] = "Daten zu dünn (%s): halten; sonst Händler %s" % (", ".join(pb[i]["name"] for i in duenn), _geld(h))
    # Erwarteter Gewinn gegen Halten (bei Halten: gegen die naechste Alternative); bei einem Zukauf dazu Einsatz und hoechster Verlust
    # (alles Gekaufte nur zum Haendlerpreis los). Das sind die Zahlen der Wette (Rolle wette, umfang.zustaendig).
    aus["gewinn"] = (r_w["wert"] - v_halten) if (wirkung != "halten" and v_halten is not None) else max(0, aus["vorteil"])
    if wirkung == "kaufen_jetzt":
        einsatz = r_w["invest"]
        boden = rg.bw.haendler(rg.P, p_w["b"] * rg.a) if rg.kette else rg.bw.haendler(rg.R, p_w["b"])
        aus.update(einsatz=einsatz, max_verlust=max(0, einsatz - boden))
        # Gewinn der Wette ist nur, was der Zukauf selbst bringt (Plan ohne Zukauf als Vergleich): eigener Rohstoff, den der Plan
        # mitverarbeitet, gehoert womoeglich einer anderen Entscheidung (Rollout 1.12.2026: Dense Stone fuer Dense Weightstone).
        r0 = rg.wert(dict(p_w, b=0))
        if r0 is not None:
            aus["gewinn"] = min(aus["gewinn"], r_w["wert"] - r0["wert"])
    aus["grund"] = _grund(aus, rg, kopf)
    if liquiditaet:
        aus["grund"] = "Zum Händler: kaum Absatz (unter einem Stück bis zum Horizont) und dünne Daten; der Händler bringt %s, halten rechnerisch %s." % (
            _geld(r_best["wert"]), _geld(v_halten))
    _raidtermin(aus, rg, fall, pb)
    return aus


def _datum(iso):
    try:
        j, m, t = str(iso)[:10].split("-")
        return "%d.%d." % (int(t), int(m))
    except ValueError:
        return str(iso or "")


def _zeit(ts):
    """Zeitstempel als "8.12. 21:00" (Ortszeit)."""
    if ts is None:
        return "–"
    lt = time.localtime(ts)
    return "%d.%d. %02d:%02d" % (lt.tm_mday, lt.tm_mon, lt.tm_hour, lt.tm_min)


def beleg_text(beleg):
    """Der Beleg fuer "zum Raidstart teurer": "Vermutung" oder "beim letzten Termin +12 %" (deutsch; empfehlungen baut die Sprache selbst)."""
    if beleg and beleg.get("prozent") is not None:
        return "beim letzten Termin %+d %%" % beleg["prozent"]
    return "Vermutung"


def _raidtermin(aus, rg, fall, pb):
    """Raidtermin (S16, fall.raid_lage): Wuerde der gewaehlte Plan ein Raid-Verbrauchsgut am AH verkaufen (verkaufen, verarbeiten und
    verkaufen), heisst die Wirkung vor dem Termin "halten" (bis Raidstart): derselbe Plan ohne diese Verkaeufe. Das ist eine Regel, keine
    Rechnung: dass der Preis zum Raidstart steigt, kennt die Bewertung nicht (Beleg: Vermutung, bis ein Termin gemessen ist). Die Zahlen
    der Gegenseite bleiben sichtbar: was das Warten bindet (gehaltene Menge zum Einstellpreis) und was die Rechnung ohne Termin mehr
    saehe. Ab dem Kipp (Phase einstellen, Vorabend) bleibt der Verkauf; die Auktion laeuft ueber den Raidbeginn. Items mit "trotzdem jetzt
    einstellen" (Ausnahme) und Zukaeufe (Wetten) bleiben, wie sie sind. Bedarf ist im Plan schon behalten (Pflicht) und zaehlt hier nie.
    Setzt aus["raid"] (gespeichert in gewaehlt) und aus["pruefen_spaetestens"] (halte.speichere: naechste Pruefung spaetestens dann)."""
    lage = fall.get("raid")
    if not lage:
        return
    aus["pruefen_spaetestens"] = lage.get("pruefen_spaetestens")
    if not lage.get("phase"):
        return
    t = lage["termin"]
    raid = dict(termin={k: t.get(k) for k in ("kennung", "art", "titel", "titel_en", "beginn", "uhrzeit", "raidbeginn", "kipp",
                                                 "auktion_bis", "ende", "sicherheit")}, tage=lage["tage"],
                phase=lage["phase"], items=list(lage["items"]), ausnahme=list(lage.get("ausnahme") or []), laufzeit=lage.get("laufzeit"),
                beleg={i: b for i, b in (lage.get("beleg") or {}).items() if b}, halten=False, einstellen=False, trotzdem=False, verkauf={}, menge={},
                gebunden=0, kosten=0, ohne=None)
    laufzeit = lage.get("laufzeit") or 24
    # bis wann eine Auktion laeuft: jetzt eingestellt (Phase einstellen) oder ab dem Kipp eingestellt (Phase halten)
    raid["auktion_bis"] = (fall["jetzt"] + laufzeit * 3600) if lage["phase"] == "einstellen" else t.get("auktion_bis")
    aus["raid"] = raid
    p = aus.get("plan")
    if p is None or aus.get("wirkung") == "kaufen_jetzt":
        return
    raid_items = set(lage["items"])
    verkauf = {}
    if rg.R in raid_items and p["xs"]:
        verkauf[rg.R] = p["xs"]
    if rg.kette and rg.P in raid_items and (p["ys"] or p["ks"]):
        verkauf[rg.P] = p["ys"] + p["ks"] * rg.a
    if not verkauf:
        return
    raid["verkauf"] = verkauf
    wann = "heute" if lage["tage"] <= 0 else ("morgen" if lage["tage"] == 1 else "in %d Tagen" % lage["tage"])
    if lage["phase"] == "einstellen":
        raid["einstellen"] = True
        aus["grund"] = "Jetzt einstellen: Raidstart %s (%s), %d Std. Laufzeit, die Auktion läuft bis %s. %s" % (
            wann, _datum(t["beginn"]), laufzeit, _zeit(raid["auktion_bis"]), aus["grund"])
        return
    frei = [i for i in verkauf if i not in raid["ausnahme"]]
    if not frei:
        raid["trotzdem"] = True
        aus["grund"] = "Trotzdem jetzt einstellen (deine Wahl), obwohl Raidstart %s ist (%s). %s" % (wann, _datum(t["beginn"]), aus["grund"])
        return
    q = dict(p)
    if rg.R in frei:
        q["xs"] = 0
    if rg.kette and rg.P in frei:
        q["ys"], q["ks"] = 0, 0
    r_w, r_h = rg.wert(p), rg.wert(q)
    if r_w is None or r_h is None or not rg.zulaessig(q, r_h):
        aus["annahmen"].append("Raidtermin %s: Halten bis Raidstart ging nicht (kein zulässiger Plan ohne den Verkauf)" % _datum(t["beginn"]))
        return
    menge = {i: n - r_w["gehalten"].get(i, 0) for i, n in r_h["gehalten"].items() if n > r_w["gehalten"].get(i, 0)}
    gebunden = sum(n * (preise.verkaufspreis(pb[i]) or 0) for i, n in menge.items())
    ohne = aus["wirkung"]
    raid.update(halten=True, menge=menge, gebunden=int(gebunden), kosten=max(0, r_w["wert"] - r_h["wert"]), ohne=ohne)
    belege = sorted({beleg_text(raid["beleg"].get(i)) for i in frei})
    aus.update(aktion="halten", wirkung="halten", plan=q, mix=_mix(rg, q, r_h), wert=r_h["wert"], zweitbeste=ohne, vorteil=0, gewinn=0,
               grenzpreis=None, umschlag_preis=None, umschlag_richtung=None,
               rueckfall="ab %s: jetzt einstellen (%d Std., läuft bis %s)" % (_zeit(t["kipp"]), laufzeit, _zeit(t.get("auktion_bis"))))
    aus["annahmen"].append("Raidtermin %s (%s): Raid-Verbrauchsgut halten statt %s; zum Raidstart teurer ist %s" % (
        _datum(t["beginn"]), t.get("titel") or t.get("kennung"), WORT.get(ohne, ohne), ", ".join(belege)))
    aus["grund"] = ("Halten bis Raidstart (%s, %s): Raid-Verbrauchsgut, zum Raidstart wahrscheinlich teurer (%s). Das Warten bindet %s; "
                    "ohne den Termin hieße es %s (laut Rechnung %s mehr bis zum Horizont)." % (
                        wann, _datum(t["beginn"]), ", ".join(belege), _geld(gebunden), WORT.get(ohne, ohne), _geld(raid["kosten"])))


def _grund(d, rg, kopf):
    w = WORT.get(d["aktion"], d["aktion"])
    if d["urteil"] == "nichts":
        if kopf == "halten":
            return "Egal: halten bringt nur %s mehr als %s (unter der Wesentlichkeit von %s)." % (_geld(d["vorteil_kopf"]), WORT.get(d["zweitbeste"], d["zweitbeste"]),
                                                                                                 _geld(d["wesentlich"]))
        return "Egal: %s bringt nur %s mehr als halten (unter der Wesentlichkeit von %s)." % (WORT.get(kopf, kopf), _geld(d.get("gegen_halten") or 0), _geld(d["wesentlich"]))
    if d["urteil"] == "gleichwertig":
        mehr = d["vorteil_kopf"] if kopf == "halten" else d.get("gegen_halten") or 0
        return "Gleichwertig: %s liegt nur %s vorn, innerhalb der Streuung von %s; halten ist möglich." % (WORT.get(kopf, kopf), _geld(abs(mehr)), _geld(d["sigma"]))
    if d["urteil"] == "unklar":
        return "Unklar: %s wäre rechnerisch vorn, aber die Daten sind dünn; halten möglich, Daten werden gesammelt." % WORT.get(kopf, kopf)
    if d["urteil"] == "unsicher":
        u = d.get("unsicher_voll") or {}
        return "Unsicher (Daten dünn): %s bringt rechnerisch %s mehr als halten; nur eine kleine Menge (%d %%), um daraus zu lernen." % (
            w, _geld(u.get("mehr") or 0), round((u.get("anteil") or 0) * 100))
    return "%s: %s mehr als %s bis zum Horizont." % (w[:1].upper() + w[1:], _geld(d["vorteil"]), WORT.get(d["zweitbeste"], d["zweitbeste"] or "die nächste Alternative"))
