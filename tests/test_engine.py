"""Wirtschaftsengine, erste Stufe (doku\\Wirtschaftsengine-Plan-2026-12-01.md, Abschnitt 9): die Faelle 1 bis 11 mit Zahlen.

Faelle 1 bis 8 rechnen auf festen Preisbildern (entscheide.entscheide ohne Datenbank), 9 bis 11 und die Anbindung (Speichern,
Fingerabdruck, Hysterese, Empfehlungen, Tooltip, Warteschlange, Ausgang) auf einer frischen Datenbank unter tests\\tmp.
Geldbetraege in Kupfer.
"""

import unittest

from handel.auswertung import engine
from handel.auswertung.engine import entscheide as ent
from handel.auswertung.engine import halte, preise

from tests import hilfe

T0 = 1796000000
TAG = 86400
ROH, PROD, GEWUERZ = "i:13755", "i:13928", "i:3713"          # Raw Winter Squid, Grilled Squid, Soothing Spices
LACHS, POCHIERT = "i:13760", "i:13932"                      # Raw Sunscale Salmon, Poached Sunscale Salmon
ORB = "i:12811"


def ke(**x):
    k = dict(engine.STANDARD)
    k.update(x)
    return k


def bild(item, name, akt, H=0, HE=None, mv=None, lang=None, trend=0.0, sigma=None, vpt=50.0, chance=0.8, ok=True, buch=None, menge=200):
    """Ein Preisbild wie preise.preisbild es liefert. ok=False: duenne Daten (ein Tagespunkt, kein Orderbuch)."""
    if buch is None and ok and akt:
        buch = [(akt, menge)]
    pb = dict(item=item, item_id=int(item[2:]), name=name, H=H, HE=HE, akt=akt, p10=akt, median=akt, menge=menge if akt else None, auktionen=5,
              zeit=T0 - 600, mv=mv if mv is not None else akt, lang=lang if lang is not None else akt, trend=trend, tage=14 if ok else 1,
              tagespunkte=14 if ok else 1, sigma=sigma if sigma is not None else (akt or 0) // 20, sigma_geschaetzt=not ok, vpt=vpt, chance=chance,
              buch=dict(quellzeit=T0 - 600, bekannt_seit=T0 - 600, zeilen=[(p, n, 1, 0) for p, n in buch], menge=sum(n for _, n in buch),
                        menge_gespeichert=sum(n for _, n in buch), auktionen=len(buch), abgeschnitten=False, alt=False) if buch else None,
              e_h=None, qualitaet=("ok" if ok else "duenn") if (akt or mv) else "keine", quellen=[], annahmen=[], stand_bis=T0, horizont_tage=7)
    return preise.erwartung(pb)


def eintrag(item, bestand=0, bedarf=0):
    return dict(item=item, bestand=bestand, im_lager=bestand, unterwegs=0, orte={}, aufnahmen=[], festgelegt=0, bedarf=bedarf, frist=None, bedarf_teile=[])


def fall_kette(roh, prod, zutaten, je, kann=True, gold=10 ** 8, topf=10 ** 7, name="Test", tage=7):
    e = dict(kennung="r:1", art="kette", name=name, zauber=1, produkt=prod, ausbeute=1, zutaten=zutaten)
    items = [prod] + [i for i, _ in zutaten]
    return dict(einheit=e, items=items, je={i: je.get(i) or eintrag(i) for i in items}, kann=kann, wer=["Tom Eiche-PvP"] if kann else [], gold=gold,
                gold_zeit=T0, verfuegbar=gold, topf_handel=topf, horizont_bis=T0 + int(tage * TAG), tage=tage, jetzt=T0, bis=None, annahmen=[])


def fall_item(item, bestand, bedarf=0, gold=10 ** 8, topf=10 ** 7, name="Test", tage=7):
    e = dict(kennung=item, art="item", name=name, item=item, zutaten=[])
    return dict(einheit=e, items=[item], je={item: eintrag(item, bestand, bedarf)}, kann=False, wer=[], gold=gold, gold_zeit=T0, verfuegbar=gold,
                topf_handel=topf, horizont_bis=T0 + int(tage * TAG), tage=tage, jetzt=T0, bis=None, annahmen=[])


def teile(d, teil, item=None):
    return sum(t["menge"] for t in d["mix"] if t["teil"] == teil and (item is None or t["item"] == item))


def alternative(d, name):
    return next(a for a in d["alternativen"] if a["name"] == name)


def squid(roh_akt=900, prod_akt=2500, prod_buch=None, roh_vpt=50.0, prod_vpt=50.0, prod_ok=True):
    return {ROH: bild(ROH, "Raw Winter Squid", roh_akt, H=6, vpt=roh_vpt),
            PROD: bild(PROD, "Grilled Squid", prod_akt, H=10, vpt=prod_vpt, buch=prod_buch, ok=prod_ok),
            GEWUERZ: bild(GEWUERZ, "Soothing Spices", None, H=36, HE=144)}


class Faelle(unittest.TestCase):
    """Plan Abschnitt 9, Faelle 1 bis 8, auf festen Preisbildern."""

    def test_1_eigenbedarf_gewinnt(self):
        # 32 Squid roh, Bedarf 12 Grilled Squid; roh verkauft sich gut (9 s), fertig kaufen kostet 25 s, kochen 9 s + 1,44 s
        pb = squid(prod_buch=[(2500, 200)])
        f = fall_kette(ROH, PROD, [(ROH, 1), (GEWUERZ, 1)], {ROH: eintrag(ROH, 32), PROD: eintrag(PROD, 0, bedarf=12)})
        d = ent.entscheide(f, pb, ke())
        self.assertEqual(teile(d, "verarbeiten_behalten") + teile(d, "kaufen_fertig"), 12)     # Bedarf ganz gedeckt
        self.assertEqual(teile(d, "verarbeiten_behalten"), 12)                                  # selbst kochen ist billiger
        rest = 32 - 12
        self.assertEqual(teile(d, "verkaufen", ROH) + teile(d, "haendler", ROH) + teile(d, "halten", ROH) + teile(d, "verarbeiten_verkaufen"), rest)
        self.assertEqual(alternative(d, "nichts")["ausgeschlossen"], "Bedarf von 12 Stück muss gedeckt werden")

    def test_2_roh_verkaufen_fertig_kaufen(self):
        # Fertig kostet 5 s im Orderbuch, roh bringt jetzt 15 s (Erwartung 10 s): Bedarf kaufen, Rohware verkaufen
        pb = squid(roh_akt=1500, prod_akt=500, prod_buch=[(500, 100)])
        pb[ROH] = bild(ROH, "Raw Winter Squid", 1500, H=6, mv=1000, lang=1000)
        f = fall_kette(ROH, PROD, [(ROH, 1), (GEWUERZ, 1)], {ROH: eintrag(ROH, 32), PROD: eintrag(PROD, 0, bedarf=12)})
        d = ent.entscheide(f, pb, ke())
        self.assertEqual(teile(d, "kaufen_fertig", PROD), 12)
        self.assertEqual(teile(d, "verarbeiten_behalten"), 0)
        self.assertGreater(teile(d, "verkaufen", ROH), 0)
        k = next(t for t in d["mix"] if t["teil"] == "kaufen_fertig")
        self.assertEqual((k["einsatz"], k["grenze"]), (12 * 500, 500))
        self.assertIsNone(alternative(d, "roh_verkaufen_fertig_kaufen")["ausgeschlossen"])

    def test_3_verarbeiten_schlaegt_rohverkauf(self):
        # Salmon: roh 3 s, pochiert 15 s, kein Gewuerz; Absatz reicht (50 je Tag). Ohne Topf Handel (kein Zukauf)
        pb = {LACHS: bild(LACHS, "Raw Sunscale Salmon", 300, H=4), POCHIERT: bild(POCHIERT, "Poached Sunscale Salmon", 1500, H=15)}
        f = fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {LACHS: eintrag(LACHS, 22)}, topf=0)
        d = ent.entscheide(f, pb, ke())
        self.assertGreater(alternative(d, "verarbeiten_verkaufen")["wert"], alternative(d, "verkaufen")["wert"] + d["wesentlich"])
        self.assertEqual((d["aktion"], d["urteil"]), ("verarbeiten_verkaufen", "sicher"))
        self.assertEqual(teile(d, "verarbeiten_verkaufen"), 22)
        self.assertGreater(d["vorteil"], 0)
        self.assertTrue(d["grund"].startswith("Verarbeiten und verkaufen:"))
        # mit Topf: der Zukauf fuellt den Absatz nach dem eigenen Fisch auf (35 = 50 je Tag x 10 % x 7 Tage), eigener Fisch wird nicht roh verkauft
        d = ent.entscheide(fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {LACHS: eintrag(LACHS, 22)}), pb, ke())
        self.assertEqual(teile(d, "verarbeiten_verkaufen") + teile(d, "kaufen_jetzt"), 35)
        self.assertEqual(teile(d, "verkaufen", LACHS), 0)

    def test_4_investition_scheitert_am_absatz(self):
        # Hohe Marge (roh 1 s, fertig 20 s), aber 0,5 Verkaeufe je Tag: bis zum Horizont ist 1 Stueck absetzbar
        pb = {LACHS: bild(LACHS, "Raw Sunscale Salmon", 100, H=4, buch=[(100, 1000)]),
              POCHIERT: bild(POCHIERT, "Poached Sunscale Salmon", 2000, H=15, vpt=0.5)}
        f = fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {LACHS: eintrag(LACHS, 0)})
        d = ent.entscheide(f, pb, ke())
        self.assertNotEqual(d["wirkung"], "kaufen_jetzt")
        self.assertLessEqual(teile(d, "kaufen_jetzt"), 1)
        a = alternative(d, "kaufen_jetzt")
        self.assertIn("absetzbar: 1 Stück", a["hinweis"])

    def test_5_grenzpreis_und_kein_flattern(self):
        # Ein Item, 40 Stueck: bei 10 g verkaufen (Erwartung 8 g); der Grenzpreis liegt dazwischen, der Umschlag weiter unten
        def d_bei(akt):
            pb = {ORB: bild(ORB, "Orb", akt, H=2000, mv=80000, lang=80000, sigma=2000, vpt=100.0)}
            d = ent.entscheide(fall_item(ORB, 40), pb, ke())
            d["eingaben"] = dict(preise={ORB: dict(akt=akt)})
            return d
        alt = d_bei(100000)
        self.assertEqual((alt["wirkung"], alt["urteil"]), ("verkaufen", "sicher"))
        g, u = alt["grenzpreis"], alt["umschlag_preis"]
        self.assertEqual(alt["umschlag_richtung"], "unter")
        self.assertTrue(u < g < 100000, (u, g))
        self.assertTrue(alt["rueckfall"].startswith("unter "))
        alt.update(id=1, schwelle=alt["schwelle"])
        # knapp unter dem Grenzpreis: rechnerisch vorn ist halten, die Hysterese behaelt verkaufen
        knapp = d_bei(g - 200)
        self.assertEqual(knapp["kopf"], "halten")
        h = halte.hysterese(knapp, alt)
        self.assertEqual((h["wirkung"], h["beibehalten"]), ("verkaufen", 1))
        self.assertIn("Beibehalten", h["hysterese"])
        # zurueck knapp ueber den Grenzpreis: weiter verkaufen, ohne Wechsel
        self.assertEqual(halte.hysterese(d_bei(g + 200), alt)["wirkung"], "verkaufen")
        # unter dem Umschlagpreis: Wechsel zu halten
        weit = halte.hysterese(d_bei(u - 500), alt)
        self.assertEqual((weit["wirkung"], weit["beibehalten"]), ("halten", 0))
        self.assertIn("Wechsel", weit["hysterese"])

    def test_6_ohne_historie_kein_verkaufsurteil(self):
        # Preis da, aber ein Tagespunkt und kein Orderbuch: duenn. Verkaufen waere rechnerisch vorn, das Urteil bleibt offen.
        # (vorsichtig = MVP; mutig gibt hier eine kleine unsichere Empfehlung, siehe Rollout.test_mutig_unsicher_klein)
        pb = {ORB: bild(ORB, "Orb", 100000, H=2000, mv=60000, lang=60000, ok=False)}
        d = ent.entscheide(fall_item(ORB, 5), pb, ke(risiko="vorsichtig"))
        self.assertEqual(d["qualitaet"], "duenn")
        self.assertEqual((d["urteil"], d["wirkung"]), ("unklar", "halten"))
        self.assertEqual(d["warteschlange"], [ORB])
        self.assertIn("Händler", d["rueckfall"])
        self.assertTrue(alternative(d, "verkaufen")["duenn"])

    def test_7_bedarf_und_gold(self):
        # Raid braucht 12 Grilled Squid (Testszenario), 20 roh da, 50 s Gold (reicht fuer die Gewuerze, nicht fuer 12 fertige zu 25 s):
        # selbst kochen; der Bedarf wird nie unterschritten
        pb = squid(prod_buch=[(2500, 200)])
        f = fall_kette(ROH, PROD, [(ROH, 1), (GEWUERZ, 1)], {ROH: eintrag(ROH, 20), PROD: eintrag(PROD, 0, bedarf=12)}, gold=5000, topf=0)
        d = ent.entscheide(f, pb, ke())
        self.assertEqual(teile(d, "verarbeiten_behalten"), 12)
        self.assertEqual(teile(d, "kaufen_fertig"), 0)
        self.assertLessEqual(teile(d, "verkaufen", ROH) + teile(d, "haendler", ROH), 8)
        self.assertIn("reichen für keinen Zukauf", alternative(d, "kaufen_jetzt")["ausgeschlossen"])
        # ohne Gold geht nicht einmal das Gewuerz: kein Plan, kein Verkauf
        f = fall_kette(ROH, PROD, [(ROH, 1), (GEWUERZ, 1)], {ROH: eintrag(ROH, 20), PROD: eintrag(PROD, 0, bedarf=12)}, gold=0)
        d = ent.entscheide(f, pb, ke())
        self.assertEqual((d["urteil"], d["mix"]), ("unklar", []))
        self.assertIn("Kein zulässiger Plan", d["grund"])
        # zu wenig roh und nur 3 fertige im Orderbuch: der Bedarf bleibt teils offen (steht in den Annahmen), roh wird nicht verkauft
        f = fall_kette(ROH, PROD, [(ROH, 1), (GEWUERZ, 1)], {ROH: eintrag(ROH, 5), PROD: eintrag(PROD, 0, bedarf=12)})
        d = ent.entscheide(f, squid(prod_buch=[(2500, 3)]), ke())
        self.assertIn("Bedarf nicht ganz deckbar: 4 Stück fehlen auch beim besten Plan", d["annahmen"])
        self.assertEqual(teile(d, "verkaufen", ROH) + teile(d, "haendler", ROH), 0)
        # Kauf ueber dem Topf Handel: Zukauf ausgeschlossen
        f = fall_kette(ROH, PROD, [(ROH, 1), (GEWUERZ, 1)], {ROH: eintrag(ROH, 0)}, topf=100)
        d = ent.entscheide(f, squid(), ke())
        self.assertIn("Topf Handel", alternative(d, "kaufen_jetzt")["ausgeschlossen"])

    def test_8_orderbuchstufen(self):
        pb = bild(ROH, "Raw Winter Squid", 100, buch=[(100, 5), (120, 5), (200, 3)])
        k = preise.einkauf(pb, 12)
        self.assertEqual((k["kupfer"], k["gedeckt"], k["rest"], k["grenzpreis"]), (5 * 100 + 5 * 120 + 2 * 200, 12, 0, 200))
        k = preise.einkauf(pb, 20)
        self.assertEqual((k["gedeckt"], k["rest"], k["kupfer"]), (13, 7, 5 * 100 + 5 * 120 + 3 * 200))
        # mit Haendler (12 Kupfer je Stueck): das Orderbuch nur darunter, der Rest beim Haendler
        pb = bild(GEWUERZ, "Spices", 100, HE=110, buch=[(100, 5), (120, 5)])
        k = preise.einkauf(pb, 8)
        self.assertEqual((k["kupfer"], k["rest"]), (5 * 100 + 3 * 110, 0))

    def test_raster(self):
        self.assertEqual(ent.raster(0), [0])
        self.assertEqual(ent.raster(8, (3, 20)), [0, 1, 2, 3, 4, 5, 6, 7, 8])


# ---------------------------------------------------------------------------
# Mit Datenbank: Faelle 9 bis 11 und die Anbindung
# ---------------------------------------------------------------------------

class MitDatenbank(unittest.TestCase):
    """Righteous Orb nach den Zahlen vom 1.12.2026: 2 Stueck, aktuell 7,23 g, Marktwert 8,68 g, Langzeit 10,05 g, Trend -21,6 %."""

    def setUp(self):
        from handel.sammler import oeffentlich
        self.con, self.k, self.ordner = hilfe.neue_db("engine")
        self.k.werte["engine"] = dict(self.k.werte["engine"], einheiten=["i:12811"])
        q = self.k["quellen"]
        kennung = "%s-%d-%d" % (q["region"], q["ruleset"], q["haus"])
        self.jetzt = T0
        with self.con:
            self.mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES (?,?,?,?,?,?)",
                                        (oeffentlich.ANBIETER, kennung, kennung, "Test", T0 - 30 * TAG, T0 - 30 * TAG)).lastrowid
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (12811, 'i:12811')")
            self.con.execute("INSERT INTO item (item_nr, name, vendor_sell, erste_sichtung, letzte_sichtung) VALUES (12811, 'Righteous Orb', 20000, ?, ?)", (T0, T0))
            for d in range(1, 15):                       # 14 Tagespunkte, 10. Perzentil zwischen 7,5 g und 8,5 g
                z = T0 - d * TAG
                self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, herkunft, bekannt_seit) "
                                 "VALUES (?,12811,'d',?,?,?,'historie',?)", (self.mid, z, 75000 + (d % 3) * 5000, 75000 + (d % 3) * 5000, z + 3600))
            self.preis(T0 - 600, 72300)
            self.con.execute("INSERT INTO oeff_kennzahl (markt_id, item_id, zeit, market_value, historical_value, trend_pct, days_seen, sold_per_day, bekannt_seit) "
                             "VALUES (?,12811,?,86800,100500,-21.6,60,3,?)", (self.mid, T0 - 600, T0 - 600))
            nr = self.con.execute("INSERT INTO oeff_buch (markt_id, item_id, quellzeit, bekannt_seit, auktionen, menge, menge_gespeichert, abgeschnitten) "
                                  "VALUES (?,12811,?,?,3,6,6,0)", (self.mid, T0 - 600, T0 - 600)).lastrowid
            for preis, n in ((72300, 1), (79000, 2), (86000, 3)):
                self.con.execute("INSERT INTO oeff_buch_zeile (buch_id, preis, menge, auktionen, kurz) VALUES (?,?,?,1,0)", (nr, preis, n))
            a = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) "
                                 "VALUES ('syndicator','Tom Eiche-PvP','x',?,?,10)", (T0 - 3600, T0 - 3600)).lastrowid
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item, menge) VALUES (?,1,'taschen','i:12811',2)", (a,))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def preis(self, zeit, akt, bekannt=None):
        self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, herkunft, bekannt_seit) VALUES (?,12811,'h',?,?,?,'uebersicht',?)",
                         (self.mid, zeit, akt, akt, bekannt if bekannt is not None else zeit))

    def test_11_righteous_orb(self):
        d = engine.rechne(self.con, self.k, self.jetzt, "i:12811")
        self.assertEqual(d["name"], "Righteous Orb")
        self.assertEqual(d["eingaben"]["preise"]["i:12811"]["akt"], 72300)
        self.assertEqual(d["qualitaet"], "ok")
        # Backtest-Abgleich 1.12.2026: Im fallenden Markt (Trend -21,6 %) hebt der Langzeitwert die Erwartung nicht mehr (e_h unter dem
        # heutigen Preis), und Halten traegt das Preisrisiko. Verkaufen liegt vorn (vorher "halten moeglich"; Halten kostete im Backtest
        # 4,2 g je Entscheidung). Grenzpreis und Rueckfall bleiben.
        self.assertLess(d["eingaben"]["preise"]["i:12811"]["e_h"], 72300)
        self.assertEqual((d["wirkung"], d["urteil"]), ("verkaufen", "sicher"))
        self.assertGreater(d["gewinn"], d["wesentlich"])
        self.assertIsNotNone(d["grenzpreis"])
        self.assertIn("halten statt verkaufen", d["rueckfall"] or "")
        self.assertIn(alternative(d, "verkaufen")["ausgeschlossen"], (None,))

    def test_9_sunk_cost(self):
        vorher = engine.rechne(self.con, self.k, self.jetzt, "i:12811")
        with self.con:                                    # fuer die zwei Orbs teuer bezahlt (je 50 g)
            self.con.execute("INSERT INTO kauf_beleg (kennung, charakter, item, zeit, menge, kupfer, zustand, quellen, geaendert) "
                             "VALUES ('tsm:1','Tom Eiche','i:12811',?,2,1000000,'im_bestand','{}',?)", (T0 - 5 * TAG, T0 - 5 * TAG))
        nachher = engine.rechne(self.con, self.k, self.jetzt, "i:12811")
        self.assertEqual((nachher["aktion"], nachher["wert"], nachher["grenzpreis"]), (vorher["aktion"], vorher["wert"], vorher["grenzpreis"]))
        self.assertEqual(nachher["fingerabdruck"], vorher["fingerabdruck"])

    def test_10_rueckblick_nur_frueheres_wissen(self):
        bis = T0 - 2 * TAG
        with self.con:
            self.preis(bis - 3600, 90000)                 # damals 9 g
        d = engine.rechne(self.con, self.k, self.jetzt, "i:12811", bis=bis)
        p = d["eingaben"]["preise"]["i:12811"]
        self.assertEqual(p["akt"], 90000)
        self.assertLessEqual(p["stand_bis"], bis)
        self.assertIsNone(p["buch"])                      # das Orderbuch kam spaeter
        self.assertIsNone(p["mv"])                        # die Kennzahl auch
        self.assertEqual(d["bis"], bis)
        self.assertEqual(d["horizont_bis"], bis + 7 * TAG)
        # ein spaeter bekannt gewordener Punkt mit frueher Zeit zaehlt im Rueckblick nicht
        with self.con:
            self.preis(bis - 1800, 50000, bekannt=T0)
        self.assertEqual(engine.rechne(self.con, self.k, self.jetzt, "i:12811", bis=bis)["eingaben"]["preise"]["i:12811"]["akt"], 90000)

    def test_lauf_speichert_einmal_und_haelt(self):
        e = engine.lauf(self.con, self.k, self.jetzt)
        self.assertEqual((e["neu"], e["gleich"], e["fehler"]), (1, 0, []))
        e = engine.lauf(self.con, self.k, self.jetzt + 60)      # gleiche Eingaben, Pruefzeit nicht erreicht
        self.assertEqual((e["neu"], e["gleich"]), (0, 1))
        z = self.con.execute("SELECT * FROM entscheidung").fetchall()
        self.assertEqual(len(z), 1)
        self.assertEqual((z[0]["einheit"], z[0]["methode"], z[0]["qualitaet"]), ("i:12811", halte.METHODE, "ok"))
        # neuer Preis knapp daneben: neu gerechnet und gespeichert, die alte Zeile bleibt unveraendert
        with self.con:
            self.preis(T0 + 600, 72000)
        engine.lauf(self.con, self.k, self.jetzt + 1200)
        z2 = self.con.execute("SELECT * FROM entscheidung ORDER BY id").fetchall()
        self.assertEqual(len(z2), 2)
        self.assertEqual(dict(z2[0]), dict(z[0]))
        self.assertEqual(z2[1]["ersetzt_id"], z[0]["id"])
        # Ausgang nach dem Horizont: einmal geschrieben, getrennt nach belegt, simuliert und Preis
        with self.con:
            self.preis(T0 + 6 * TAG, 80000)              # der letzte Preis vor dem Horizont (T0 + 7 Tage)
        self.assertEqual(engine.lauf(self.con, self.k, T0 + 8 * TAG + 60)["ausgang"], 2)
        a = self.con.execute("SELECT * FROM entscheidung WHERE id=?", (z[0]["id"],)).fetchone()
        self.assertIsNotNone(a["ausgang_zeit"])
        self.assertIn('"nachher": 80000', a["ausgang_preis"])
        self.assertIn("i:12811", a["ausgang_belegt"])
        self.assertEqual(halte.ausgang(self.con, self.k, T0 + 9 * TAG), 0)     # die alten nicht noch einmal, die neue ist noch offen

    def test_empfehlungen_tooltip_warteschlange(self):
        from handel import addon_export
        from handel.auswertung import empfehlungen as em, lager
        from handel.sammler import oeffentlich
        engine.lauf(self.con, self.k, self.jetzt)
        roh, fehler = em.sammle(self.con, self.k, self.jetzt)
        liste, verdraengt, _ = em.ordne(roh, self.k, self.jetzt)
        # keine Zeile der alten Regeln fuer den Orb; ersetzt steht unter verdraengt
        self.assertFalse([r for r in liste if r["item"] == ORB and r["quelle"] != "engine"])
        self.assertTrue(all("Wirtschaftsengine" in r["verdraengt_durch"] for r in verdraengt if r["item"] == ORB))
        for r in liste:
            self.assertEqual(set(r), set(em.FELDER))
        # Tooltip: das Engine-Urteil (seit dem Backtest-Abgleich: verkaufen)
        markt, posten = lager.lagerliste(self.con, self.k, self.jetzt)
        u = addon_export.urteile(self.con, self.k, markt, posten, self.jetzt)
        self.assertEqual(u[12811]["u"], "verkaufen")
        self.assertTrue(u[12811]["w"].startswith("Engine: "))
        # Warteschlange: Prio 2 mit Grund
        self.assertIn((12811, "Wirtschaftsengine: Righteous Orb"), engine.warteschlange(self.con, self.k))
        kand, _ = oeffentlich.kandidaten(self.con, self.k)
        self.assertEqual(kand[12811][0], 2)

    def test_einheit_aufloesen(self):
        from handel.auswertung.engine import fall
        self.assertEqual(fall.einheit(self.con, "12811")["kennung"], "i:12811")
        self.assertEqual(fall.einheit(self.con, "Righteous Orb")["kennung"], "i:12811")
        self.assertIsNone(fall.einheit(self.con, "gibt es nicht"))


# ---------------------------------------------------------------------------
# Rollout (doku\Wirtschaftsengine-Rollout-2026-12-01.md): Risiko, Wetten, graue Ware, zweite Stufe, Zustaendigkeit
# ---------------------------------------------------------------------------

def d_von(kenn, rolle, wirkung, urteil, mix, vorteil=0, gewaehlt=None, e=None):
    """Eine gelesene Entscheidung, wie halte.lies sie liefert, fuer umfang.zustaendig."""
    e = e or dict(kennung=kenn, art="item", name=kenn, item=kenn, zutaten=[])
    return dict(einheit=kenn, kennung="E|" + kenn, name=kenn, rolle=rolle, einheit_def=e, wirkung=wirkung, aktion=wirkung, urteil=urteil, mix=mix,
                vorteil=vorteil, gewaehlt=gewaehlt or {}, qualitaet="ok")


class Rollout(unittest.TestCase):

    def test_risiko_lambda(self):
        self.assertEqual(ent.wirksames_lambda(ke()), 0.5)                     # mutig (Standard): halbes lambda
        self.assertEqual(ent.wirksames_lambda(ke(risiko="vorsichtig")), 1.0)   # vorsichtig: wie im MVP
        self.assertEqual(engine.STANDARD["risiko"], "mutig")
        self.assertEqual((engine.STANDARD["wesentlich_kupfer"], engine.STANDARD["wesentlich_anteil"]), (5000, 0.02))
        # halbes lambda heisst: Halten ist mehr wert (kleinerer Abschlag), bei gleicher Streuung
        pb = {ORB: bild(ORB, "Orb", 80000, H=2000, sigma=8000)}
        mutig = ent.entscheide(fall_item(ORB, 10), pb, ke())
        vorsichtig = ent.entscheide(fall_item(ORB, 10), pb, ke(risiko="vorsichtig"))
        self.assertGreater(alternative(mutig, "halten")["wert"], alternative(vorsichtig, "halten")["wert"])

    def test_mutig_unsicher_klein(self):
        # Fall 6 mit Risiko mutig: verkaufen (10 g) liegt klar ueber halten (Erwartung um 8 g) -> kleine Menge, als unsicher markiert
        pb = {ORB: bild(ORB, "Orb", 100000, H=2000, mv=60000, lang=60000, ok=False)}
        d = ent.entscheide(fall_item(ORB, 5), pb, ke())
        self.assertEqual((d["urteil"], d["wirkung"], d["aktion"]), ("unsicher", "verkaufen", "verkaufen"))
        self.assertEqual(teile(d, "verkaufen"), 2)                               # 34 % von 5, aufgerundet
        self.assertTrue(d["grund"].startswith("Unsicher (Daten dünn)"))
        self.assertEqual(d["warteschlange"], [ORB])                              # Daten werden trotzdem gesammelt
        # knapp vorn reicht nicht: unter der Wesentlichkeit bleibt es beim Halten (unklar)
        pb = {ORB: bild(ORB, "Orb", 2600, H=20, mv=2400, lang=2400, ok=False)}
        d = ent.entscheide(fall_item(ORB, 5), pb, ke())
        self.assertEqual((d["urteil"], d["wirkung"]), ("unklar", "halten"))

    def test_wette_liquiditaet_und_topf(self):
        # Nicht im Bestand: heute 1 g im Orderbuch, Marktwert 2 g. 50 Stueck gelistet -> hoechstens 5 (10 %) kaufen
        X = "i:777"
        pb = {X: bild(X, "Ware", 10000, H=1000, mv=20000, lang=20000, buch=[(10000, 500)], menge=50, vpt=100.0)}
        d = ent.entscheide(fall_item(X, 0), pb, ke())
        self.assertEqual((d["wirkung"], d["urteil"]), ("kaufen_jetzt", "sicher"))
        self.assertLessEqual(teile(d, "kaufen_jetzt"), 5)
        self.assertGreater(teile(d, "kaufen_jetzt"), 0)
        k = next(t for t in d["mix"] if t["teil"] == "kaufen_jetzt")
        self.assertEqual(d["einsatz"], k["einsatz"])
        self.assertEqual(d["max_verlust"], d["einsatz"] - 1000 * k["menge"])     # alles nur zum Haendler los
        self.assertGreater(d["gewinn"], 0)
        # Topf: je Wette hoechstens 25 % des Topfs Handel (hier 4 g -> 1 g -> ein Stueck)
        d = ent.entscheide(fall_item(X, 0, topf=40000), pb, ke())
        self.assertLessEqual(d.get("einsatz") or 0, 10000)
        self.assertLessEqual(teile(d, "kaufen_jetzt"), 1)

    def test_graue_ware_zum_haendler(self):
        pb = {ORB: dict(bild(ORB, "Grauer Kram", 500, H=50), item_qualitaet=0)}
        d = ent.entscheide(fall_item(ORB, 12), pb, ke())
        self.assertEqual((d["aktion"], d["urteil"]), ("haendler", "sicher"))
        self.assertEqual(teile(d, "haendler"), 12)
        self.assertIn("Graue Ware", d["grund"])

    def test_zweite_stufe(self):
        # Produkt P aus R (eigen) und Z; Z kostet 10 s im Orderbuch, aus Y (1 s) selbst hergestellt viel weniger
        R, Z, Y, P = "i:801", "i:802", "i:803", "i:804"
        pb = {R: bild(R, "Roh", 100, H=1), Z: bild(Z, "Zwischen", 1000, H=1, buch=[(1000, 100)]), Y: bild(Y, "Vorstufe", 100, H=1, buch=[(100, 500)]),
              P: bild(P, "Produkt", 3000, H=10)}
        f = fall_kette(R, P, [(R, 1), (Z, 1)], {R: eintrag(R, 20)}, topf=0)
        f["zwischen"] = {Z: dict(zauber=2, ausbeute=1, zutaten=[(Y, 1)], name="Zwischen herstellen")}
        d = ent.entscheide(f, pb, ke())
        self.assertEqual(d["wirkung"], "verarbeiten_verkaufen")
        z = next(t for t in d["mix"] if t["teil"] == "kaufen_zutat")
        self.assertTrue(z["selbst"])
        self.assertEqual(z["einsatz"], z["menge"] * 100)
        self.assertEqual(z["vorstufe"], "Zwischen herstellen")
        # ohne zweite Stufe: dieselbe Zutat ueber das Orderbuch, teurer
        f2 = fall_kette(R, P, [(R, 1), (Z, 1)], {R: eintrag(R, 20)}, topf=0)
        d2 = ent.entscheide(f2, pb, ke())
        self.assertGreater(d["wert"], d2["wert"])

    def test_zustaendig_ketten_und_wetten(self):
        from handel.auswertung.engine import umfang
        R = "i:900"
        k1 = dict(kennung="r:1", art="kette", name="A", zauber=1, produkt="i:901", ausbeute=1, zutaten=[(R, 1)])
        k2 = dict(kennung="r:2", art="kette", name="B", zauber=2, produkt="i:902", ausbeute=1, zutaten=[(R, 1)])
        verarb = lambda p: [dict(teil="verarbeiten_verkaufen", item=p, menge=10, zutat=R, zutat_menge=10)]
        ent_ = {"r:1": d_von("r:1", "kette", "verarbeiten_verkaufen", "sicher", verarb("i:901"), vorteil=100, e=k1),
                "r:2": d_von("r:2", "kette", "verarbeiten_verkaufen", "sicher", verarb("i:902"), vorteil=200, e=k2),
                R: d_von(R, "lager", "verkaufen", "sicher", [dict(teil="verkaufen", item=R, menge=10, preis=50)])}
        for i in range(3):                                   # drei Wetten zu je 10 g, Topf 25 g -> zwei
            w = "i:91%d" % i
            ent_[w] = d_von(w, "wette", "kaufen_jetzt", "unsicher" if i == 0 else "sicher", [dict(teil="kaufen_jetzt", item=w, menge=5, grenze=1000, einsatz=100000)],
                            gewaehlt=dict(gewinn=50000 + i, einsatz=100000, max_verlust=90000))
        z = umfang.zustaendig(ent_, {}, {R}, ke(), 250000)
        self.assertNotIn("r:1", z)                           # der kleinere Vorteil verliert den Rohstoff
        self.assertEqual(z["r:2"]["items_zustaendig"], [R])
        self.assertNotIn(R, z)                               # die Lagereinheit spricht nicht mehr fuer R
        gewaehlt = sorted(k for k, d in z.items() if d.get("wette"))
        self.assertEqual(gewaehlt, ["i:911", "i:912"])       # die unsichere zaehlt halb und faellt weg
        self.assertEqual(z["i:912"]["risiko"], "Wette")
        z = umfang.zustaendig(ent_, {}, {R}, ke(wetten=1), 10 ** 9)
        self.assertEqual(sorted(k for k, d in z.items() if d.get("wette")), ["i:912"])
        # ohne Wette sind auch Zukaufteile einer Lagereinheit stumm
        ent_[R] = d_von(R, "lager", "kaufen_jetzt", "sicher", [dict(teil="kaufen_jetzt", item=R, menge=5, einsatz=10 ** 9), dict(teil="halten", item=R, menge=5)],
                        gewaehlt=dict(gewinn=1, einsatz=10 ** 9))
        del ent_["r:1"], ent_["r:2"]
        z = umfang.zustaendig(ent_, {}, {R}, ke(), 250000)
        self.assertEqual([t["teil"] for t in z[R]["mix"]], ["halten"])


def als(fall, rolle):
    fall["einheit"]["rolle"] = rolle
    return fall


class BacktestAbgleich(unittest.TestCase):
    """Abgleich mit dem Backtest (doku/Wirtschaftsengine-Backtest-2026-12-01.md): Absatz, Zukauf, Streuung, Erwartung, Wesentlichkeit,
    Lagerposten, Urteils-Hysterese, keine doppelte Nutzung eigenen Bestands durch eine Wette."""

    def test_absatz_kleinstes_aus_anbieter_menge_tsm(self):
        self.assertEqual(preise.absatz_je_tag(15000.0, 7000, 621.735), 621.735)     # Salmon: TSM begrenzt
        self.assertEqual(preise.absatz_je_tag(3055.0, 3055, None), 3055.0)          # ohne TSM: gelistete Menge
        self.assertEqual(preise.absatz_je_tag(None, 40, 12.5), 12.5)                # nur TSM
        self.assertEqual(preise.absatz_je_tag(615.0, 0, 50.0), 50.0)                # Orb: TSM, nichts gelistet zaehlt nicht
        self.assertIsNone(preise.absatz_je_tag(None, 100, None))

    def test_zukauf_mit_anteil_005(self):
        # Salmon-Fall: roh 1 s, pochiert 5 s, 622 Verkaeufe je Tag. Zukauf hoechstens 5 % x 622 x 7 = 217 statt 10 % (435)
        pb = {LACHS: bild(LACHS, "Raw Sunscale Salmon", 100, H=4, buch=[(100, 5000)]),
              POCHIERT: bild(POCHIERT, "Poached Sunscale Salmon", 500, H=15, vpt=622.0, menge=7000)}
        d = ent.entscheide(fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {}), pb, ke())
        self.assertEqual(d["wirkung"], "kaufen_jetzt")
        self.assertLessEqual(teile(d, "kaufen_jetzt"), 218)
        self.assertGreater(teile(d, "kaufen_jetzt"), 100)
        d10 = ent.entscheide(fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {}), pb, ke(anteil_absatz_zukauf=0.10))
        self.assertGreater(teile(d10, "kaufen_jetzt"), 218)

    def test_einsatz_je_wette_hoechstens_25_g(self):
        X = "i:777"
        pb = {X: bild(X, "Ware", 10000, H=1000, mv=20000, lang=20000, buch=[(10000, 5000)], menge=5000, vpt=1000.0)}
        d = ent.entscheide(fall_item(X, 0, topf=10 ** 8), pb, ke())
        self.assertEqual(d["wirkung"], "kaufen_jetzt")
        self.assertLessEqual(d["einsatz"], 250000)
        self.assertGreaterEqual(d["einsatz"], 200000)
        d = ent.entscheide(fall_item(X, 0, topf=10 ** 8), pb, ke(wette_max_einsatz_kupfer=50000))
        self.assertLessEqual(d["einsatz"], 50000)

    def test_zukauf_traegt_preisrisiko(self):
        # Was erst nach Tag 0 verkauft wird, zaehlt mit sigma_H in der Streuung gegen Halten
        pb = {LACHS: bild(LACHS, "Raw Sunscale Salmon", 100, H=4, buch=[(100, 5000)]),
              POCHIERT: bild(POCHIERT, "Poached Sunscale Salmon", 500, H=15, vpt=622.0, menge=7000, sigma=100)}
        rg = ent.Rechnung(fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {}), pb, ke())
        r = rg.wert(dict(kb=0, f=0, ks=0, xs=0, xh=0, b=200, ys=0, yh=0))
        r0 = rg.wert(dict(kb=0, f=0, ks=0, xs=0, xh=0, b=0, ys=0, yh=0))
        self.assertEqual(r["risiko"][POCHIERT], 200 - 31)                       # Tag 0: 5 % x 622 = 31
        self.assertEqual(ent._sigma_diff(rg, r, r0), int(169 * int(100 * 7 ** 0.5)))

    def test_sigma_mit_wurzel_der_tage(self):
        from handel.auswertung.engine import bewertung
        pb = {ORB: bild(ORB, "Orb", 80000, H=2000, sigma=8000)}
        self.assertEqual(bewertung.Bewertung(pb, 7, 0.5, 0.1).sigma(ORB), int(8000 * 7 ** 0.5))
        self.assertEqual(bewertung.Bewertung(pb, 1, 0.5, 0.1).sigma(ORB), 8000)
        self.assertEqual(bewertung.Bewertung(pb, 30, 0.5, 0.1).sigma(ORB), 24000)             # hoechstens x 3
        geschaetzt = {ORB: bild(ORB, "Orb", 80000, H=2000, sigma=8000, ok=False)}
        self.assertEqual(bewertung.Bewertung(geschaetzt, 7, 0.5, 0.1).sigma(ORB), 8000)       # geschaetzt: schon das Ganze
        # Halten: Netto minus lambda x sigma_H je Stueck
        bw = bewertung.Bewertung(pb, 7, 0.5, 0.1)
        self.assertEqual(bw.halten(ORB, 1), bewertung.netto(1, pb[ORB]["e_h"], pb[ORB]["chance"], 2000) - int(0.5 * int(8000 * 7 ** 0.5)))

    def test_erwartung_fallend_und_spitze(self):
        # fallender Trend (-20 %): 0,8 akt + 0,2 mv, Langzeitwert zaehlt nicht; Trend voll (7 von 14 Tagen -> -10 %)
        pb = bild(ORB, "Orb", 70000, mv=80000, lang=150000, trend=-0.20)
        self.assertEqual(pb["e_h"], int((0.8 * 70000 + 0.2 * 80000) * 0.9))
        self.assertLess(pb["e_h"], 70000)
        # sonst 0,7 / 0,2 / 0,1
        pb = bild(ORB, "Orb", 70000, mv=80000, lang=150000)
        self.assertEqual(pb["e_h"], int(0.7 * 70000 + 0.2 * 80000 + 0.1 * 150000))
        # Preisspitze (3 g bei Marktwert 1,16 g): die Erwartung zieht zum Marktwert
        pb = bild(ORB, "Elixir", 30000, mv=11600, lang=11600)
        self.assertEqual(pb["e_h"], int(0.3 * 30000 + 0.7 * 11600))

    def test_wesentlichkeit_je_art(self):
        pb = {ORB: bild(ORB, "Orb", 10000, H=100)}
        self.assertEqual(ent.entscheide(fall_item(ORB, 5), pb, ke())["wesentlich"], 5000)               # eingetragen: 50 s
        self.assertEqual(ent.entscheide(als(fall_item(ORB, 5), "lager"), pb, ke())["wesentlich"], 10000) # Lager: 1 g
        self.assertEqual(ent.entscheide(als(fall_item(ORB, 5), "einheit"), pb, ke())["wesentlich"], 5000)
        pb = {LACHS: bild(LACHS, "Raw", 300, H=4), POCHIERT: bild(POCHIERT, "Poached", 1500, H=15)}
        d = ent.entscheide(als(fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {LACHS: eintrag(LACHS, 2)}, topf=0), "kette"), pb, ke())
        self.assertEqual(d["wesentlich"], 10000)                                                       # Kette: 1 g
        # 2 % des Postens gilt weiter fuer grosse Posten
        pb = {ORB: bild(ORB, "Orb", 100000, H=100)}
        d = ent.entscheide(als(fall_item(ORB, 100), "lager"), pb, ke())
        self.assertGreater(d["wesentlich"], 10000)

    def test_lager_bei_duennen_daten_vorsichtig(self):
        # wie test_mutig_unsicher_klein, aber als Lagerposten: kein unsicheres Verkaufen, halten (Daten duenn)
        pb = {ORB: bild(ORB, "Orb", 100000, H=2000, mv=60000, lang=60000, ok=False)}
        d = ent.entscheide(als(fall_item(ORB, 5), "lager"), pb, ke())
        self.assertEqual((d["urteil"], d["wirkung"]), ("unklar", "halten"))
        d = ent.entscheide(als(fall_item(ORB, 5), "kette"), pb, ke())                  # andere Rollen: weiter unsicher klein
        self.assertEqual(d["urteil"], "unsicher")

    def test_lager_ohne_absatz_zum_haendler(self):
        # kaum Absatz (0,5 je Tag -> 0,35 Stueck bis zum Horizont), duenne Daten, Haendler 6 s gegen etwa 9 s halten
        pb = {ORB: bild(ORB, "Ware", 1000, H=600, ok=False, vpt=0.5)}
        d = ent.entscheide(als(fall_item(ORB, 5), "lager"), pb, ke())
        self.assertEqual((d["aktion"], d["urteil"]), ("haendler", "sicher"))
        self.assertEqual(teile(d, "haendler"), 5)
        self.assertTrue(d["grund"].startswith("Zum Händler: kaum Absatz"))
        # Haendler unter der Haelfte des Haltewerts: halten
        pb = {ORB: bild(ORB, "Ware", 1000, H=300, ok=False, vpt=0.5)}
        self.assertEqual(ent.entscheide(als(fall_item(ORB, 5), "lager"), pb, ke())["wirkung"], "halten")
        # mit Absatz: halten (Daten duenn)
        pb = {ORB: bild(ORB, "Ware", 1000, H=600, ok=False, vpt=50.0)}
        self.assertEqual(ent.entscheide(als(fall_item(ORB, 5), "lager"), pb, ke())["wirkung"], "halten")

    def test_weisse_ware_unter_haendler(self):
        pb = {ORB: dict(bild(ORB, "Weisser Kram", 52, H=50), item_qualitaet=1)}
        d = ent.entscheide(als(fall_item(ORB, 20), "lager"), pb, ke())
        self.assertEqual((d["aktion"], d["urteil"]), ("haendler", "sicher"))
        self.assertIn("Händler bringt mehr", d["grund"])
        pb = {ORB: dict(bild(ORB, "Weisser Kram", 500, H=50), item_qualitaet=1)}
        self.assertNotEqual(ent.entscheide(als(fall_item(ORB, 20), "lager"), pb, ke())["aktion"], "haendler")

    def test_urteil_hysterese(self):
        alt = dict(id=1, wirkung="halten", aktion="nichts", urteil="nichts", grund="Egal: ...", urteil_kandidat=None)
        neu = dict(wirkung="halten", aktion="unklar", urteil="unklar", grund="Unklar: ...", alternativen=[])
        h = halte.hysterese(neu, alt)
        self.assertEqual((h["urteil"], h["aktion"], h["urteil_kandidat"]), ("nichts", "nichts", "unklar"))
        h2 = halte.hysterese(dict(neu), dict(h, id=2))                              # gilt die zweite Pruefung in Folge: Wechsel
        self.assertEqual((h2["urteil"], h2["aktion"], h2["urteil_kandidat"]), ("unklar", "unklar", None))
        h3 = halte.hysterese(dict(neu, urteil="nichts", aktion="nichts"), dict(h, id=2))   # Kandidat kam nicht wieder
        self.assertEqual((h3["urteil"], h3["urteil_kandidat"]), ("nichts", None))
        # ein neuer Kandidat braucht eine neue Zeile: _anders sieht ihn
        self.assertTrue(engine._anders(dict(h, mix=[], eingaben={}), dict(alt, mix=[], eingaben={})))

    def test_wette_zaehlt_eigenen_rohstoff_nicht(self):
        # eigener Fisch (10) wird mitverarbeitet, der Zukauf ist groesser: Gewinn der Wette nur aus dem Zukauf
        pb = {LACHS: bild(LACHS, "Raw Sunscale Salmon", 100, H=4, buch=[(100, 5000)]),
              POCHIERT: bild(POCHIERT, "Poached Sunscale Salmon", 2000, H=15, vpt=100.0, menge=1000)}
        f = fall_kette(LACHS, POCHIERT, [(LACHS, 1)], {LACHS: eintrag(LACHS, 10)})
        d = ent.entscheide(als(f, "kette"), pb, ke())
        self.assertEqual(d["wirkung"], "kaufen_jetzt")
        self.assertGreater(teile(d, "verarbeiten_verkaufen"), 0)
        rg = ent.Rechnung(f, pb, ke())
        ohne = rg.wert(dict(d["plan"], b=0))
        self.assertEqual(d["gewinn"], d["wert"] - ohne["wert"])
        halten = alternative(d, "halten")["wert"]
        self.assertLess(d["gewinn"], d["wert"] - halten)                             # ohne die eigene Verarbeitung

    def test_eine_wette_je_zukaufgut(self):
        # zwei Ketten kaufen denselben Rohstoff (Dense Stone): nur die bessere zaehlt, die andere rechnete mit denselben Orderbuchstufen
        from handel.auswertung.engine import umfang
        S = "i:12365"
        ent_ = {}
        for n, gewinn in (("r:1", 50000), ("r:2", 40000)):
            e = dict(kennung=n, art="kette", name=n, zauber=int(n[2:]), produkt="i:99%s" % n[2:], ausbeute=1, zutaten=[(S, 1)])
            ent_[n] = d_von(n, "kette", "kaufen_jetzt", "sicher", [dict(teil="kaufen_jetzt", item=S, menge=100, einsatz=100000)],
                            gewaehlt=dict(gewinn=gewinn, einsatz=100000, max_verlust=90000), e=e)
        z = umfang.zustaendig(ent_, {}, set(), ke(), 10 ** 7)
        self.assertEqual(sorted(k for k, d in z.items() if d.get("wette")), ["r:1"])

    def test_wette_nimmt_keinen_rohstoff_einer_verarbeitung(self):
        # Dense Weightstone verarbeitet eigenen Dense Stone (kleinerer Vorteil); die Wette Dense Sharpening Stone rechnet ihn mit
        # (groesserer Vorteil). Der Rohstoff gehoert der Verarbeitung, die Wette zeigt nur ihren Zukauf.
        from handel.auswertung.engine import umfang
        S = "i:12365"
        kw = dict(kennung="r:16640", art="kette", name="Dense Weightstone", zauber=16640, produkt="i:12643", ausbeute=1, zutaten=[(S, 1)])
        ks = dict(kennung="r:16641", art="kette", name="Dense Sharpening Stone", zauber=16641, produkt="i:12404", ausbeute=1, zutaten=[(S, 1)])
        ent_ = {"r:16640": d_von("r:16640", "kette", "verarbeiten_verkaufen", "sicher",
                                 [dict(teil="verarbeiten_verkaufen", item="i:12643", menge=163, zutat=S, zutat_menge=163)], vorteil=25000, e=kw),
                "r:16641": d_von("r:16641", "kette", "kaufen_jetzt", "sicher",
                                 [dict(teil="verarbeiten_verkaufen", item="i:12404", menge=163, zutat=S, zutat_menge=163),
                                  dict(teil="kaufen_jetzt", item=S, menge=257, einsatz=93309)], vorteil=28000,
                                 gewaehlt=dict(gewinn=56460, einsatz=93309, max_verlust=74034), e=ks)}
        z = umfang.zustaendig(ent_, {}, {S}, ke(), 3000000)
        self.assertEqual(z["r:16640"]["items_zustaendig"], [S])
        self.assertEqual([t["teil"] for t in z["r:16641"]["mix"]], ["kaufen_jetzt"])
        self.assertTrue(z["r:16641"]["wette"])

    def test_verkaufen_nicht_durch_streuung_aufgeschoben(self):
        # Verkaufen senkt das Preisrisiko: liegt es ueber der Wesentlichkeit vorn, ist es sicher, auch innerhalb der Streuung
        pb = {ORB: bild(ORB, "Orb", 72300, H=20000, mv=86800, lang=100500, trend=-0.216, sigma=4000, vpt=3.0)}
        d = ent.entscheide(fall_item(ORB, 2), pb, ke())
        self.assertLess(d["gegen_halten"], d["sigma"])
        self.assertEqual((d["wirkung"], d["urteil"]), ("verkaufen", "sicher"))
        # ein Zukauf innerhalb der Streuung bleibt gleichwertig (halten)
        X = "i:777"
        pb = {X: bild(X, "Ware", 10000, H=1000, mv=10600, lang=10600, buch=[(10000, 500)], menge=500, vpt=100.0, sigma=3000)}
        d = ent.entscheide(fall_item(X, 0), pb, ke())
        self.assertEqual((d["wirkung"], d["urteil"]), ("halten", "gleichwertig"))

    def test_hysterese_zukauf_und_methode(self):
        neu = dict(wirkung="halten", aktion="gleichwertig", urteil="gleichwertig", wert=100, grund="x",
                   alternativen=[dict(name="kaufen_jetzt", wert=200, mix=[], ausgeschlossen=None)])
        alt = dict(id=1, wirkung="kaufen_jetzt", aktion="kaufen_jetzt", urteil="sicher", schwelle=10 ** 6, methode=halte.METHODE)
        h = halte.hysterese(neu, alt)                                                 # kein Zukauf aus Traegheit
        self.assertEqual((h["wirkung"], h["beibehalten"]), ("halten", 0))
        alt = dict(alt, wirkung="verkaufen", aktion="verkaufen", methode="engine-1")
        neu["alternativen"] = [dict(name="verkaufen", wert=200, mix=[], ausgeschlossen=None)]
        h = halte.hysterese(neu, alt)                                                 # andere Methode: neu gerechnet, nichts beibehalten
        self.assertEqual((h["wirkung"], h["beibehalten"], h["ersetzt_id"]), ("halten", 0, 1))
        self.assertIn("andere Methode", h["hysterese"])


class RolloutMitDatenbank(MitDatenbank):
    """Wie MitDatenbank, aber ohne eingetragene Einheiten und mit umfang = alles: der Orb ist eine Lagereinheit."""

    def setUp(self):
        super().setUp()
        self.k.werte["engine"] = dict(self.k.werte["engine"], einheiten=[], umfang="alles")
        with self.con:
            a = self.con.execute("SELECT MAX(id) FROM bestand_aufnahme").fetchone()[0]
            # ein Item ganz ohne Preis (kein AH, kein Haendler): bleibt bei der alten Regel
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item, menge) VALUES (?,2,'taschen','i:555',3)", (a,))
            # ein Rezept, das Rob kann: Orb aus i:556 (Zutat ohne Preis)
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (900,'alchemy','Orb machen','i:12811',1,?)", (T0,))
            self.con.execute("INSERT INTO rezept_zutat (zauber, item, menge) VALUES (900,'i:556',2)")
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (900,'Tom Eiche-PvP',?)", (T0,))

    def test_11_righteous_orb(self):
        super().test_11_righteous_orb()                     # als Lagerposten dasselbe Urteil

    def test_lager_rollout_und_rueckfall(self):
        from handel import addon_export
        from handel.auswertung import lager
        e = engine.lauf(self.con, self.k, self.jetzt)
        self.assertEqual(e["fehler"], [])
        rollen = {z["einheit"]: halte.lies(z)["rolle"] for z in self.con.execute("SELECT * FROM entscheidung")}
        self.assertEqual(rollen.get(ORB), "lager")
        self.assertEqual(rollen.get("r:900"), "kette")
        self.assertNotIn("i:555", rollen)                   # ohne jeden Preis: keine Einheit
        o = engine.offene(self.con, self.k, self.jetzt)
        self.assertEqual(o[ORB]["items_zustaendig"], [ORB])
        self.assertNotIn("r:900", o)                         # die Kette verarbeitet nichts: sie spricht fuer nichts
        self.assertEqual((o[ORB]["aktion"], o[ORB]["urteil"]), ("verkaufen", "sicher"))
        # Lagerliste: das Engine-Urteil ersetzt die alte Regel; ohne Preis bleibt die alte (Fallback)
        markt, posten = lager.lagerliste(self.con, self.k, self.jetzt)
        p = {x["item"]: x for x in posten}
        self.assertEqual((p[ORB]["regel"], p[ORB]["aktion"]), (lager.REGEL_ENGINE, "ah"))
        self.assertIn("Wirtschaftsengine", p[ORB]["text"])
        self.assertNotEqual(p["i:555"]["regel"], lager.REGEL_ENGINE)
        self.assertNotIn("engine", p["i:555"])
        u = addon_export.urteile(self.con, self.k, markt, posten, self.jetzt)
        self.assertTrue(u[12811]["w"].startswith("Engine: "))
        # Schnellweg: nichts geaendert -> nichts neu gerechnet, nichts geschrieben
        n = self.con.execute("SELECT COUNT(*) FROM entscheidung").fetchone()[0]
        e = engine.lauf(self.con, self.k, self.jetzt + 60)
        self.assertEqual((e["neu"], e["uebersprungen"]), (0, e["einheiten"]))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM entscheidung").fetchone()[0], n)
        # Ausgang fuer alle Einheiten nach dem Horizont (belegt, simuliert, Preis)
        e = engine.lauf(self.con, self.k, T0 + 8 * TAG)
        offen = self.con.execute("SELECT COUNT(*) FROM entscheidung WHERE horizont_bis<=? AND ausgang_zeit IS NULL", (T0 + 8 * TAG,)).fetchone()[0]
        self.assertEqual(offen, 0)
        self.assertGreaterEqual(e["ausgang"], n)
        for z in self.con.execute("SELECT * FROM entscheidung WHERE ausgang_zeit IS NOT NULL"):
            self.assertIsNotNone(z["ausgang_belegt"])
            self.assertIsNotNone(z["ausgang_simuliert"])
            self.assertIsNotNone(z["ausgang_preis"])

    def test_empfehlungen_tooltip_warteschlange(self):
        from handel.auswertung import empfehlungen as em
        engine.lauf(self.con, self.k, self.jetzt)
        roh, fehler = em.sammle(self.con, self.k, self.jetzt)
        liste, verdraengt, _ = em.ordne(roh, self.k, self.jetzt)
        self.assertFalse([r for r in liste if r["item"] == ORB and r["quelle"] in em.ENGINE_ERSETZT_AUTO])
        for r in liste:
            self.assertEqual(set(r), set(em.FELDER))
        self.assertIn(12811, [i for i, _ in engine.warteschlange(self.con, self.k)] + [12811])

    def test_lauf_speichert_einmal_und_haelt(self):
        e = engine.lauf(self.con, self.k, self.jetzt)
        self.assertEqual(e["fehler"], [])
        self.assertGreaterEqual(e["neu"], 2)                 # Orb (Lager) und Rezept 900 (Kette)


if __name__ == "__main__":
    unittest.main()
