"""S4 im Spiel: "Für Beruf leveln einkaufen" im Bereich Listen (doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md, Abschnitt 6
mit Robs Klarstellung zu S20/S21; O4, O5, O11).

Programm: der Auftrag "berufsliste" aus dem Spiel legt genau eine Liste an (auswertung\\berufsauftrag.py), auch wenn der Eintrag
zweimal gelesen, doppelt geklickt oder ein Lauf mitten im Anlegen unterbrochen wird; Fehler kommen als Code zurueck. Export
(grobexport\\berufsvorlage.py): Vorlagen je Charakter und Beruf, Schritte als kurzer Text mit Deckel, Antworten, Weg der offenen
Berufslisten, Paritaet und schlimmster Fall unter dem Budget.
Lua (mit lua5.1, sonst uebersprungen): Knopf im Kopf von "Alle Listen", Vorschau je Vorlage (Kosten, Rueckverkauf, Schritte als
Tabelle), Gold-Budget aus der Kostenkurve, "Liste anlegen" schreibt den Eintrag (ohne Einheit erst bestaetigen, derselbe nicht
zweimal), Stand des Auftrags, Weg im Listenkopf; alles in der Flaeche, kein neuer Rahmen, Kampfregel.
"""

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from handel import addon_export as ae
from handel.auswertung import berufleveln as bl, berufsauftrag as ba, listen
from handel.daten import db as dbm
from handel.grobexport import berufsvorlage as bv
from tests.geld_lua import GELD_LUA, buchstaben
from tests.test_berufleveln import Basis
from tests.test_grob_fenster import QUELLE
from tests.test_grob_listen_s2d import HARNESS, LUA, ohne_farbe
from tests.test_versorgung import T

LAGE = "handel.auswertung.reserve.lage"


def lage(verfuegbar):
    return mock.patch(LAGE, create=True, return_value=dict(gold=verfuegbar, reserve=0, verfuegbar=verfuegbar))


class Auftrag(Basis):
    def eintrag(self, nr, inhalt, zeit=T, char="Tom Eiche", gen="g1"):
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit, generation) VALUES (?,?,?,?,?,?,?)",
                             (nr, ba.ART, zeit, char, json.dumps(inhalt), zeit, gen))

    def listen_zahl(self):
        return self.con.execute("SELECT COUNT(*) FROM liste").fetchone()[0]

    def verarbeite(self, jetzt=T + 5):
        with lage(10 ** 9):
            return ba.verarbeite_offene(self.con, self.k, jetzt, self.markt)

    def test_anlegen_wie_die_seite(self):
        self.eintrag(1, dict(c=self.c, b="Alchemy", z="rang"))
        with lage(10 ** 9):
            s = bl.vorschau(self.con, self.k, self.markt, self.c, "alchemy", T + 5, "rang")["gewaehlt"]
        n0 = self.listen_zahl()
        self.assertEqual(self.verarbeite(), dict(neu=1, doppelt=0, fehler=0))
        self.assertEqual(self.listen_zahl(), n0 + 1)
        a = ba.antworten(self.con, T + 5)
        self.assertEqual(len(a), 1)
        self.assertEqual((a[0]["nr"], a[0]["t"], a[0]["bis"]), (1, T, 75))
        lid = int(a[0]["l"][1:])
        v = listen.vorhaben(self.con, lid)
        self.assertEqual((v["art"], v["beruf"], v["bis"], v["ziel"]), ("beruf", "alchemy", 75, "rang"))
        self.assertEqual(v["auftrag"], ba.kennung("g1", "Tom Eiche", 1, T))
        l = self.con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone()
        self.assertEqual((l["zweck"], l["art"]), ("beruf", "wagen"))
        # dieselben Zahlen wie die Vorschau der Seite vor dem Anlegen
        self.assertEqual(a[0]["k"], s["kosten"]["erwartet"])

    def test_zweimal_gelesen_eine_liste(self):
        self.eintrag(1, dict(c=self.c, b="alchemy", z="300"))
        self.verarbeite()
        n = self.listen_zahl()
        self.assertEqual(self.verarbeite(T + 60), dict(neu=0, doppelt=0, fehler=0))
        self.assertEqual(self.listen_zahl(), n)
        # derselbe Eintrag noch einmal eingelesen (INSERT OR IGNORE): keine zweite Zeile, keine zweite Liste
        with self.con:
            c = self.con.execute("INSERT OR IGNORE INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit, generation) VALUES (?,?,?,?,?,?,?)",
                                 (1, ba.ART, T, "Tom Eiche", "{}", T, "g1"))
        self.assertEqual(c.rowcount, 0)

    def test_doppelklick_bekommt_dieselbe_liste(self):
        inhalt = dict(c=self.c, b="alchemy", z="plus100")
        self.eintrag(1, inhalt)
        self.eintrag(2, inhalt, zeit=T + 3)
        self.assertEqual(self.verarbeite(), dict(neu=1, doppelt=1, fehler=0))
        a = {x["nr"]: x for x in ba.antworten(self.con, T + 5)}
        self.assertEqual(a[1]["l"], a[2]["l"])
        self.assertEqual(a[2].get("d"), 1)
        # spaeter (ueber DOPPELT_SEKUNDEN) ist es ein neuer Auftrag
        self.eintrag(3, inhalt, zeit=T + ba.DOPPELT_SEKUNDEN + 10)
        self.assertEqual(self.verarbeite(T + ba.DOPPELT_SEKUNDEN + 20)["neu"], 1)

    def test_fehlercodes(self):
        self.eintrag(1, dict(c=self.c, b="mining", z="300"))                     # Beruf nicht gelernt
        self.eintrag(2, dict(c="Fremd-PvP", b="alchemy", z="300"))               # Charakter unbekannt
        self.eintrag(3, dict(c=self.c, b="alchemy", z="gold"))                   # Budget fehlt
        self.eintrag(4, dict(c=self.c, b="alchemy", z="quer"))                   # Ziel unbekannt
        self.eintrag(5, ["kaputt"])
        n0 = self.listen_zahl()
        self.assertEqual(self.verarbeite(), dict(neu=0, doppelt=0, fehler=5))
        self.assertEqual(self.listen_zahl(), n0)
        f = {x["nr"]: x["f"] for x in ba.antworten(self.con, T + 5)}
        self.assertEqual(f, {1: "unbekannt", 2: "unbekannt", 3: "budget", 4: "unbekannt", 5: "unbekannt"})
        for code in f.values():
            self.assertIn(code, ba.FEHLER)

    def test_gold_ohne_verfuegbares_gold(self):
        self.eintrag(1, dict(c=self.c, b="alchemy", z="gold", g=50000))
        with lage(0):
            ba.verarbeite_offene(self.con, self.k, T + 5, self.markt)
        self.assertEqual(ba.antworten(self.con, T + 5)[0]["f"], "budget")

    def test_gold_budget(self):
        self.eintrag(1, dict(c=self.c, b="alchemy", z="gold", g=50000))
        self.verarbeite()
        a = ba.antworten(self.con, T + 5)[0]
        v = listen.vorhaben(self.con, int(a["l"][1:]))
        self.assertEqual((v["ziel"], v["budget"]), ("gold", 50000))
        self.assertLessEqual(a["k"], 50000)

    def test_unterbrochener_lauf(self):
        # Zustand "laeuft" ohne Liste: "unterbrochen" (lieber neu klicken als zwei Listen)
        self.eintrag(1, dict(c=self.c, b="alchemy", z="300"))
        k1 = ba.kennung("g1", "Tom Eiche", 1, T)
        ba._merke(self.con, k1, dict(nr=1, t=T, zustand="laeuft", zeit=T))
        self.assertEqual(ba.antworten(self.con, T + 5), [])                      # laufende fehlen in den Antworten
        n0 = self.listen_zahl()
        self.assertEqual(self.verarbeite()["fehler"], 1)
        self.assertEqual(self.listen_zahl(), n0)
        self.assertEqual(ba.antworten(self.con, T + 5)[0]["f"], "unterbrochen")
        # Zustand "laeuft", die Liste ist aber schon da: sie wird die Antwort
        self.eintrag(2, dict(c=self.c, b="alchemy", z="rang"), zeit=T + 1000)
        k2 = ba.kennung("g1", "Tom Eiche", 2, T + 1000)
        with lage(10 ** 9):
            r = ba.lege_an(self.con, self.k, self.markt, dict(c=self.c, b="alchemy", z="rang"), T + 1000, auftrag=k2)
        ba._merke(self.con, k2, dict(nr=2, t=T + 1000, zustand="laeuft", zeit=T + 1000))
        n1 = self.listen_zahl()
        self.verarbeite(T + 1005)
        self.assertEqual(self.listen_zahl(), n1)
        a = {x["nr"]: x for x in ba.antworten(self.con, T + 1005)}
        self.assertEqual(a[2]["l"], "L%d" % r["l"])

    def test_antworten_alt_und_hoechstens(self):
        for i in range(ba.MAX_ANTWORTEN + 3):
            ba._merke(self.con, "x%d" % i, dict(nr=i + 1, t=T + i, f="kein_weg", zeit=T))
        ba._merke(self.con, "alt", dict(nr=99, t=T - 30 * 86400, f="kein_weg", zeit=T - 30 * 86400))
        a = ba.antworten(self.con, T + 60)
        self.assertEqual(len(a), ba.MAX_ANTWORTEN)
        self.assertEqual(a[0]["nr"], ba.MAX_ANTWORTEN + 3)                          # juengste zuerst
        self.assertNotIn(99, [x["nr"] for x in a])

    def test_nach_einlesen_wirft_nie(self):
        self.eintrag(1, dict(c=self.c, b="alchemy", z="rang"))
        with lage(10 ** 9):
            t = ba.nach_einlesen(self.con, self.k, T + 5)
        self.assertIn("1 angelegt", t)
        with lage(10 ** 9):
            self.assertEqual(ba.nach_einlesen(self.con, self.k, T + 6), "")
        with mock.patch.object(ba, "verarbeite_offene", side_effect=RuntimeError("kaputt")):
            self.assertIn("nicht verarbeitet", ba.nach_einlesen(self.con, self.k, T + 7))


SCHRITT = re.compile(r"^(\d+|z\d+|r):\d+:\d+:\d+(:[12])?$")


def schritte(n):
    ss = []
    for i in range(n):
        ss.append(dict(von=1 + i * 10, bis=11 + i * 10, rezept=dict(zauber=9999990 + i, produkt="i:%d" % (199990 + i), weg="ah" if i % 2 else "lehrer"),
                       herstellungen=dict(erwartet=999)))
    return dict(schritte=ss)


def schlimmster_fall():
    """Groesster Abschnitt, den die Deckel zulassen: MAX_PAARE Paare mit drei vollen Vorlagen und Hoechstwerten, MAX_LISTEN Wege,
    MAX_ANTWORTEN Antworten."""
    def vor(z, grenze):
        s, n = bv.schritte_text(schritte(30), grenze)
        return dict(z=z, b=300, k=99999999999, kg=99999999999, ks=99999999999, r=99999999999, ru=99, n=n, h=99999, re=99, rk=9999999999, lu=299, oa=99, s=s)
    p = [dict(c="Charaktername%02d-Realmname Lang" % i, b="leatherworking", r=1, m=300, cl=60,
              ku=" ".join("%d:%d" % (s, 99999999999) for s in list(range(25, 300, bv.KURVE_SCHRITT)) + [300]),
              w=[vor("300", bv.MAX_SCHRITTE), vor("plus100", bv.MAX_SCHRITTE_KURZ), vor("rang", bv.MAX_SCHRITTE_KURZ)]) for i in range(bv.MAX_PAARE)]
    a = [dict(nr=999999, t=1999999999, l="L99999", bis=300, k=99999999999, d=1) for _ in range(ba.MAX_ANTWORTEN)]
    lw = {"L%d" % (99990 + i): dict(v=1, b=300, n=30, s=bv.schritte_text(schritte(30), bv.MAX_SCHRITTE_KURZ)[0]) for i in range(bv.MAX_LISTEN)}
    return dict(st=1999999999, gv=99999999999, p=p, pn=99, a=a, ag=1999999999, lw=lw)


class Export(Basis):
    def abschnitt(self, jetzt=T + 5):
        with lage(10 ** 9):
            return bv.abschnitte(self.con, self.k, jetzt, {"markt": self.markt}).get("berufVorlage")

    def test_vorlagen_je_paar(self):
        d = self.abschnitt()
        self.assertEqual(d["st"], T + 5)
        self.assertEqual(d["pn"], 1)
        self.assertEqual(len(d["p"]), 1)
        x = d["p"][0]
        self.assertEqual((x["c"], x["b"], x["r"], x["m"]), (self.c, "alchemy", 1, 75))
        w = {v["z"]: v for v in x["w"]}
        self.assertEqual([v["z"] for v in x["w"]], ["300", "plus100", "rang"])
        self.assertEqual((w["300"]["b"], w["plus100"]["b"], w["rang"]["b"]), (300, 101, 75))
        with lage(10 ** 9):
            s = bl.vorschau(self.con, self.k, self.markt, self.c, "alchemy", T + 5, "rang")["gewaehlt"]
        self.assertEqual((w["rang"]["k"], w["rang"]["kg"], w["rang"]["ks"]), (s["kosten"]["erwartet"], s["kosten"]["gut"], s["kosten"]["schlecht"]))
        self.assertEqual(w["rang"]["r"], s["rueckverkauf"])                     # O5: eigene Zahl, nicht abgezogen
        for v in x["w"]:
            for t in v["s"].split():
                self.assertRegex(t, SCHRITT)
            self.assertLessEqual(len(v["s"].split()), bv.MAX_SCHRITTE)
        # Namen stehen nicht im Export
        self.assertNotIn("Billig", json.dumps(d))

    def test_gleiche_ziele_nur_einmal(self):
        from handel.sammler import charaktere
        with self.con:
            charaktere.merke_beruf(self.con, self.c, "Alchemy", 250, 300, "test", T)
        d = self.abschnitt()
        w = d["p"][0]["w"] if d and d["p"] else []
        gl = [v for v in w if "gl" in v]
        for v in gl:
            self.assertNotIn("s", v)
            self.assertIn(v["gl"], [u["z"] for u in w if "gl" not in u])

    def test_schritte_deckel_und_rest(self):
        s, n = bv.schritte_text(schritte(30), 12)
        teile = s.split()
        self.assertEqual((n, len(teile)), (30, 12))
        self.assertEqual(teile[0], "199990:1:11:999:1")
        self.assertEqual(teile[1], "199991:11:21:999:2")
        self.assertEqual(teile[-1], "r:111:301:%d" % (19 * 999))
        s, n = bv.schritte_text(schritte(3), 12)
        self.assertEqual(len(s.split()), 3)
        ohne = dict(schritte=[dict(von=5, bis=9, rezept=dict(zauber=7836, produkt=None, weg="bekannt"), herstellungen=dict(erwartet=4))])
        self.assertEqual(bv.schritte_text(ohne), ("z7836:5:9:4", 1))

    def test_antworten_und_weg_der_liste(self):
        a = Auftrag.eintrag
        a(self, 1, dict(c=self.c, b="alchemy", z="300"))
        with lage(10 ** 9):
            ba.verarbeite_offene(self.con, self.k, T + 5, self.markt)
        d = self.abschnitt(T + 10)
        self.assertEqual(len(d["a"]), 1)
        l = d["a"][0]["l"]
        self.assertIn(l, d["lw"])
        weg = d["lw"][l]
        self.assertEqual((weg["v"], weg["b"]), (1, 300))
        for t in weg["s"].split():
            self.assertRegex(t, SCHRITT)
        self.assertLessEqual(len(weg["s"].split()), bv.MAX_SCHRITTE_KURZ)

    def test_antworten_gekuerzt_mit_grenze(self):
        # mehr Antworten als MAX_ANTWORTEN: die juengsten (gleich alte wie die letzte kommen mit) und ag = Zeit der aeltesten gelieferten
        for i in range(ba.MAX_ANTWORTEN + 4):
            ba._merke(self.con, "x%d" % i, dict(nr=i + 1, t=T + min(i, ba.MAX_ANTWORTEN + 1), f="kein_weg", zeit=T))
        d = self.abschnitt(T + 60)
        ts = [x["t"] for x in d["a"]]
        self.assertEqual(d["ag"], min(ts))
        self.assertLessEqual(len(ts), ba.MAX_ANTWORTEN)
        weg = [x for x in ba.antworten(self.con, T + 60, anzahl=None) if x["t"] < d["ag"]]
        self.assertTrue(weg)                                                     # die fehlenden sind alle aelter als ag
        # sehr viele gleich alte: ohne sie, die Grenze eine Sekunde spaeter (aeltere Auftraege gelten im Spiel als "nicht mehr im Export")
        for i in range(20):
            ba._merke(self.con, "g%d" % i, dict(nr=100 + i, t=T + 30, f="kein_weg", zeit=T))
        d = self.abschnitt(T + 60)
        self.assertEqual((d.get("a", []), d["ag"]), ([], T + 31))
        with self.con:
            self.con.execute("DELETE FROM meta WHERE schluessel LIKE 'berufsauftrag:g%'")
        # nicht gekuerzt: kein ag
        with self.con:
            self.con.execute("DELETE FROM meta WHERE schluessel LIKE 'berufsauftrag:x1%'")
        d = self.abschnitt(T + 60)
        if len(d.get("a", [])) <= ba.MAX_ANTWORTEN:
            self.assertNotIn("ag", d)

    def test_paritaet(self):
        self.assertEqual(ae._lua(self.abschnitt()), ae._lua(self.abschnitt()))

    def test_fehler_ergibt_keinen_abschnitt(self):
        with mock.patch.object(bv, "berufvorlage", side_effect=RuntimeError("kaputt")):
            self.assertEqual(bv.abschnitte(self.con, self.k, T, {}), {})

    def test_ohne_paare(self):
        with self.con:
            self.con.execute("DELETE FROM charakter_beruf")
        with lage(10 ** 9):
            self.assertEqual(bv.abschnitte(self.con, self.k, T, {"markt": self.markt}), {})

    def test_schlimmster_fall_unter_dem_budget(self):
        n = len(ae._lua(schlimmster_fall()).encode("utf8"))
        self.assertLessEqual(n, bv.BUDGET["berufVorlage"])
        self.assertGreater(n, bv.BUDGET["berufVorlage"] * 0.8)                   # das Budget ist nicht viel zu gross


SPIEL = r"""
RH.Eintrag = function(art, t)
  local db = RobsHandelDB
  db.nr = (db.nr or 0) + 1
  t.nr, t.art, t.zeit, t.char = db.nr, art, time(), RH.Name()
  table.insert(db.eintraege, t)
  return t
end
local function BV()
  return { st = JETZT - 300, gv = 50000000, pn = 4,
    p = {
      { c = "Tom Eiche-Forever", b = "alchemy", r = 200, m = 225, ku = "225:1000000 250:3000000 275:6000000 300:9000000",
        w = { { z = "300", b = 300, k = 9000000, kg = 8000000, ks = 11000000, r = 3000000, ru = 2, n = 14, h = 260, re = 3, rk = 120000, oa = 1,
                s = "13446:200:210:25:1 z7836:210:215:16:2 3001:215:220:20 3002:220:230:22 13510:230:240:40:1 13467:240:250:30 8846:250:260:12 r:260:300:90" },
              { z = "plus100", gl = "300" },
              { z = "rang", b = 225, k = 1000000, kg = 900000, ks = 1200000, r = 0, n = 3, h = 60, lu = 5, s = "13446:200:210:25:1 z7836:210:215:16:2 3001:215:225:20" } } },
      { c = "Lager Dienst mit sehr langem Namen-Forever", b = "first-aid", r = 38, m = 75, cl = 23,
        w = { { z = "300", b = 300, k = 400000, kg = 300000, ks = 500000, r = 100000, n = 4, h = 300, s = "1251:38:50:12:1 2581:50:80:30:1 3530:80:115:35:1 r:115:300:220" },
              { z = "plus100", b = 138, k = 100000, kg = 90000, ks = 110000, r = 50000, n = 3, h = 100, s = "1251:38:50:12:1 2581:50:80:30:1 3530:80:138:58:1" },
              { z = "rang", b = 75, k = 50000, kg = 40000, ks = 60000, r = 20000, n = 2, h = 37, s = "1251:38:50:12:1 2581:50:75:25:1" } } } },
    lw = { L7 = { v = 200, b = 300, n = 14, s = "13446:200:210:25:1 z7836:210:215:16:2 r:215:300:150" }, L3 = { v = 300, b = 300, f = 1 } } }
end
local function NeuesPaket(b) RH.daten = Paket(); RH.daten.berufVorlage = b end
local function Zeilen(t)
  local l = {}
  for _, z in ipairs(t.zeilen) do
    if z._shown and z.daten then
      local c = {}
      for i = 1, #t.spalten do local v = z.daten.zellen[i]; if type(v) == "table" then v = v.text or v.kupfer or v.item or v.wort end; c[i] = tostring(v) end
      table.insert(l, table.concat(c, ";"))
    end
  end
  return table.concat(l, " # ")
end
NeuesPaket(BV())
RH.GrobZeige()
local p = Zeige("", "listen_uebersicht")
local e = p.editor
Aus("knopf", e.berufKnopf.text._text)
local function Breit(t, w) return Laenge(t) * 6.5 > (w or 0) + 0.5 end
local function BvAus(v)
  Zeige(v, "listen_uebersicht")
  local n = e.bv
  Aus(v .. "titel", e.karte.titel._text)
  local paare, gew = {}, {}
  for _, k in ipairs(n.paare) do
    if k._shown then
      table.insert(paare, tostring(k.text._text))
      if k.wahl._shown then table.insert(gew, tostring(k.text._text)) end
    end
  end
  Aus(v .. "paare", table.concat(paare, " | "))
  Aus(v .. "wahl", table.concat(gew, " | "))
  for i = 1, 3 do Aus(v .. "zeile" .. i, n.zeilen[i]._text or "") end
  Aus(v .. "stand", n.stand._text or "")
  Aus(v .. "tabelle", Zeilen(n.tabelle))
  Aus(v .. "fuss", tostring(n.tabelle.fussInhalt))
  Aus(v .. "sichtbar", tostring(n._shown) .. ":" .. tostring(e.rechts._shown) .. ":" .. tostring(e.neu._shown) .. ":" .. tostring(n.budget._shown))
  local zu = {}
  for i = 1, 3 do if Breit(n.zeilen[i]._text, n.zeilen[i]._w) then table.insert(zu, "zeile" .. i) end end
  if Breit(n.stand._text, n.stand._w) then table.insert(zu, "stand") end
  for i, k in ipairs(n.paare) do if k._shown and Breit(k.text._text, k._w - 12) then table.insert(zu, "paar" .. i) end end
  for i, k in ipairs(n.ziele) do if Breit(k.text._text, k._w - 12) then table.insert(zu, "ziel" .. i) end end
  if Breit(e.berufKnopf.text._text, e.berufKnopf._w - 12) then table.insert(zu, "knopf") end
  if Breit(n.tabelle.fussInhalt, n.tabelle.breite - 70) then table.insert(zu, "fuss") end
  -- Paare: in der Breite, keins ueber einem anderen; darunter in einer Reihe Vorlagen, Budget, Einheit; dann die drei Zeilen, die
  -- Tabelle (mit Fuss) und unten "Liste anlegen" - nichts ueberlappt
  local function R(f, h) return { f._punkt[4] or 0, -(f._punkt[5] or 0), f._w or 0, h or f._h or 0 } end
  local function Ueber(a, b) return a[1] < b[1] + b[3] - 0.5 and b[1] < a[1] + a[3] - 0.5 and a[2] < b[2] + b[4] - 0.5 and b[2] < a[2] + a[4] - 0.5 end
  local teile = {}
  for i, k in ipairs(n.paare) do
    if k._shown then
      local r = R(k)
      if r[1] < 0 or r[1] + r[3] > n._w + 0.5 then table.insert(zu, "paar_raus" .. i) end
      table.insert(teile, { "paar" .. i, r })
    end
  end
  local rechts, reiheY = 0, nil
  for i, f in ipairs({ n.ziele[1], n.ziele[2], n.ziele[3], n.ziele[4], n.budget, n.budgetEinheit }) do
    if f._punkt[4] < rechts then table.insert(zu, "reihe") end
    rechts = f._punkt[4] + (f._w or 0)
    if i <= 4 then
      reiheY = reiheY or f._punkt[5]
      if f._punkt[5] ~= reiheY then table.insert(zu, "reihe_y") end
      table.insert(teile, { "ziel" .. i, R(f) })
    end
  end
  if n.budget._shown then table.insert(teile, { "budget", R(n.budget) }) end
  if rechts > n._w then table.insert(zu, "reihe_rechts") end
  for i, t in ipairs(n.zeilen) do table.insert(teile, { "zeile" .. i, R(t, 14) }) end
  table.insert(teile, { "tabelle", R(n.tabelle) })                         -- _h mit Fuss (fussUnten)
  table.insert(teile, { "anlegen", R(n.anlegen) })
  for i = 1, #teile do
    for j = i + 1, #teile do
      if Ueber(teile[i][2], teile[j][2]) then table.insert(zu, "ueber:" .. teile[i][1] .. "/" .. teile[j][1]) end
    end
  end
  if -n.tabelle._punkt[5] + n.tabelle._h > -n.anlegen._punkt[5] then table.insert(zu, "tabelle_unten") end
  Aus(v .. "zubreit", table.concat(zu, ","))
end
local function Klick(k) k._scripts.OnClick(k, "LeftButton") end
Klick(e.berufKnopf)
BvAus("bv.")
Klick(e.bv.ziele[2]); BvAus("bvplus.")
Klick(e.bv.ziele[3]); BvAus("bvrang.")
Klick(e.bv.paare[2]); BvAus("bvwahl.")
Klick(e.bv.ziele[1]); BvAus("bvwahl300."); Klick(e.bv.ziele[3])
Klick(e.bv.paare[1]); BvAus("bvwahl2.")
Klick(e.bv.ziele[4]); BvAus("bvgold0.")
local function Budget(text) e.bv.budget._text = text; e.bv.budget._scripts.OnTextChanged(e.bv.budget, true) end
Budget("30g"); BvAus("bvgold30.")
Budget("500g"); BvAus("bvgold500.")
Budget("1000g"); BvAus("bvgoldganz.")
Budget("6000g"); BvAus("bvgoldmehr.")
-- Liste anlegen: ohne Einheit erst bestaetigen, dann ein Eintrag, derselbe nicht zweimal
local ein = RobsHandelDB.eintraege
local n0 = #ein
Budget("123")
Klick(e.bv.anlegen)
Aus("anlegen.ohne", (#ein - n0) .. ":" .. tostring(e.bv.budget._text))
BvAus("bvohne.")
Klick(e.bv.anlegen)
local a1 = ein[#ein]
Aus("anlegen.eintrag", (#ein - n0) .. ":" .. tostring(a1.art) .. ":" .. tostring(a1.c) .. ":" .. tostring(a1.b) .. ":" .. tostring(a1.z) .. ":" .. tostring(a1.g))
BvAus("bvwartet.")
Klick(e.bv.anlegen)
Aus("anlegen.doppelt", #ein - n0)
Klick(e.bv.ziele[1])
Klick(e.bv.anlegen)
local a2 = ein[#ein]
Aus("anlegen.zwei", (#ein - n0) .. ":" .. tostring(a2.z) .. ":" .. tostring(a2.g))
Aus("auftraege", #RobsHandelDB.grob.berufAuftraege)
Zeige("", "listen_uebersicht")
Aus("knopf.wartet", e.berufKnopf.text._text)
-- Antworten des Programms (berufVorlage.a): Fehler, angelegt (Liste in der Sicht), angelegt (noch nicht da)
local function Antwort(x) local b = BV(); b.a = { x }; NeuesPaket(b); Klick(e.bv.zurueck); Klick(e.berufKnopf) end
Antwort({ nr = a2.nr, t = a2.zeit, f = "kein_weg" }); BvAus("bvfehler.")
Antwort({ nr = a2.nr, t = a2.zeit, l = "L7", bis = 300, k = 9000000 }); BvAus("bvda.")
Antwort({ nr = a2.nr, t = a2.zeit, l = "L99", bis = 300, k = 9000000 }); BvAus("bvkommt.")
-- Antworten gekuerzt (ag): quittierte Auftraege, aelter als die aelteste gelieferte Antwort, haengen nicht als "gelesen"
do
  local b = BV(); b.a = { { nr = 999, t = a2.zeit + 5, l = "L7" } }; b.ag = a2.zeit + 5
  NeuesPaket(b); RH.daten.quittung = 99999; Klick(e.bv.zurueck); Klick(e.berufKnopf)
  BvAus("bvalt.")
  local st = {}
  for _, x in ipairs(RH.Liste.BerufsAuftraege()) do table.insert(st, x.stand .. ":" .. tostring(x.f)) end
  Aus("alt.staende", table.concat(st, ","))
  Aus("alt.knopf", e.berufKnopf.text._text)
  b = BV(); NeuesPaket(b); RH.daten.quittung = 99999
  st = {}
  for _, x in ipairs(RH.Liste.BerufsAuftraege()) do table.insert(st, x.stand) end
  Aus("ohneag.staende", table.concat(st, ","))
  NeuesPaket(BV())
end
-- kein neuer Rahmen beim Neuzeichnen, Kampfregel
local f0 = zaehler.frame
for i = 1, 4 do Klick(e.bv.ziele[i]); BvAus("rahmen.") end
Klick(e.bv.paare[2]); BvAus("rahmen.")
Klick(e.bv.paare[1]); BvAus("rahmen.")
Aus("rahmen", zaehler.frame - f0)
kampf = true
texte = {}
local ok = zeichner.listen(p, "listen_uebersicht")
Aus("kampf", #texte .. ":" .. tostring(ok))
kampf = false
-- Zurueck: die Liste wie vorher; Weg im Listenkopf
Klick(e.bv.zurueck)
Zeige("zurueck.", "listen_uebersicht")
Aus("zurueck", tostring(e.bv._shown) .. ":" .. tostring(e.rechts._shown))
local function Weg(id)
  Zeige("weg" .. id .. ".", "listen_uebersicht", { liste = id })
  tipp = {}
  if e.weg._shown then e.weg._scripts.OnEnter(e.weg) end
  local _, _, _, wx = e.weg._punkt[1], nil, nil, e.weg._punkt[4]
  local infoRechts = (e.info._punkt[4] or 0) + (e.info._w or 0)
  local wegLinks = e.rechts._w + wx - e.weg._w
  Aus("weg" .. id, tostring(e.weg._shown) .. "|" .. tostring(e.weg.text._text) .. "|" .. tostring(not e.weg._shown or infoRechts <= wegLinks + 0.5) ..
      "|" .. tostring(not e.weg._shown or not Breit(e.weg.text._text, e.weg._w - 8)))
  Aus("weg" .. id .. ".tipp", table.concat(tipp, " / "))
end
Weg("L7")
Weg("L3")
Weg("L1")
-- sechs Paare (Hoechstzahl, zwei Reihen) mit langen Namen und weiteren auf der Seite; ein Paar (eine Reihe)
do
  local b = BV()
  local namen = { "Zwoelfzeichen", "Lager Dienst mit sehr langem Namen", "Kurz", "Tom Eiche", "Hexenmeister", "Zauberkundige" }
  local berufe = { "leatherworking", "engineering", "blacksmithing", "first-aid", "enchanting", "tailoring" }
  local vorlage = b.p[2].w
  b.p = {}
  for i = 1, 6 do table.insert(b.p, { c = namen[i] .. "-Forever", b = berufe[i], r = 100 + i * 25, m = 300, w = vorlage }) end
  b.pn = 9
  NeuesPaket(b); Klick(e.bv.zurueck); Klick(e.berufKnopf)
  BvAus("bvsechs.")
  Klick(e.bv.paare[6]); BvAus("bvsechs6.")
  tipp = {}
  e.bv.paare[6]._scripts.OnEnter(e.bv.paare[6])
  Aus("bvsechs.tipp", table.concat(tipp, " / "))
  b = BV()
  b.p = { b.p[2] }
  b.pn = 1
  NeuesPaket(b); Klick(e.bv.zurueck); Klick(e.berufKnopf)
  BvAus("bveins.")
  Aus("bveins.lage", tostring(e.bv.reihen) .. ":" .. tostring(-e.bv.ziele[1]._punkt[5]) .. ":" .. tostring(-e.bv.tabelle._punkt[5]))
  NeuesPaket(BV())
end
-- ohne Vorlagen im Paket: ein ruhiger Satz, nichts anzulegen
NeuesPaket(nil)
Klick(e.berufKnopf)
BvAus("bvleer.")
local n1 = #ein
Klick(e.bv.anlegen)
Aus("leer.anlegen", #ein - n1)
"""


def lauf(locale="enUS"):
    teil = HARNESS[:HARNESS.index('RH.GrobZeige()\nAlle("")')]
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "bv.lua"
        skript.write_text((teil + SPIEL).replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, ""], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


ANSICHTEN = ("bvalt.", "bv.", "bvplus.", "bvrang.", "bvwahl.", "bvwahl300.", "bvwahl2.", "bvgold0.", "bvgold30.", "bvgold500.", "bvgoldganz.", "bvgoldmehr.", "bvohne.",
             "bvwartet.", "bvfehler.", "bvda.", "bvkommt.", "bvleer.", "bvsechs.", "bvsechs6.", "bveins.")


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Spiel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = lauf()
        cls.de = lauf("deDE")

    def alle(self):
        return (("en", self.en), ("de", self.de))

    def test_in_der_flaeche_und_nichts_zu_breit(self):
        for name, a in self.alle():
            for v in ANSICHTEN:
                with self.subTest(name=name, ansicht=v):
                    self.assertEqual(a[v + "listen_uebersicht.innen"], "")
                    self.assertEqual(a[v + "zubreit"], "")
            for v in ("weg", "wegL7.", "wegL3."):
                self.assertEqual(a.get(v + "listen_uebersicht.innen", ""), "", (name, v))

    def test_kein_neuer_rahmen_und_kampf(self):
        for name, a in self.alle():
            self.assertEqual(a["rahmen"], "0", name)
            self.assertEqual(a["kampf"], "0:true", name)

    def test_knopf_und_vorschau(self):
        d = self.de
        self.assertEqual(d["knopf"], "Für Beruf leveln einkaufen")
        self.assertEqual(self.en["knopf"], "Buy to level a profession")
        self.assertEqual(d["bv.titel"], "Für Beruf leveln einkaufen")
        self.assertEqual(d["bv.sichtbar"], "true:false:false:false")
        self.assertTrue(d["bv.wahl"].startswith("Tom Eiche · "), d["bv.wahl"])          # eigener Charakter zuerst, ohne Realm
        self.assertIn("Alchemie 200", d["bv.wahl"])
        # Welle 4: alle Paare auf einmal als Wahlknoepfe (statt Durchschalten), das gewaehlte golden
        self.assertEqual(d["bv.paare"].split(" | ")[0], d["bv.wahl"])
        self.assertIn("Erste Hilfe 38", d["bv.paare"].split(" | ")[1])
        z1 = ohne_farbe(d["bv.zeile1"])
        self.assertIn("Skill 200–300: Kosten etwa 900g", z1)
        self.assertIn("14 Schritte", z1)
        self.assertIn("Rückverkauf der Produkte (vorsichtig) 300g", ohne_farbe(d["bv.zeile2"]))
        z3 = ohne_farbe(d["bv.zeile3"])
        self.assertIn("1 Zutaten ohne genug Angebot", z3)
        self.assertIn("3 Rezepte", z3)
        # Welle 5: Raenge (vermutet) im Fuss, Rangkosten in Zeile 3, wenn sie passen
        # Zeilen 2 und 3 sind hier voll: die Rangkosten stehen hinter den Raengen im Fuss
        self.assertEqual(ohne_farbe(d["bv.fuss"]), "Ränge (vermutet): Fachmann ab 225 (Level 35)  ·  Rangkosten beim Lehrer nicht eingerechnet")
        self.assertEqual(ohne_farbe(self.en["bv.fuss"]), "Ranks (assumed): Artisan at 225 (level 35)  ·  Trainer rank costs not included")
        self.assertIn("davon 2 mit dünnem oder altem Preis", ohne_farbe(d["bv.zeile2"]))
        self.assertIn("2 of them with a thin or old price", ohne_farbe(self.en["bv.zeile2"]))
        t = d["bv.tabelle"].split(" # ")
        self.assertEqual(t[0], "200–210;13446;25;Lehrer/Händler")
        self.assertEqual(t[1], "210–215;Rezept 7836;16;Rezept im AH")
        self.assertEqual(t[2], "215–220;3001;20;nil")
        self.assertEqual(len(t), 4)                                              # BV_ZEILEN je Seite, der Rest zum Blaettern
        self.assertEqual(t[-1], "220–230;3002;22;nil")

    def test_raenge_und_stufe(self):
        """Welle 5: Raenge (vermutet) aus r, m und dem Ziel; Warnung, wenn das Level (cl) fuer einen Rang nicht reicht; dieselben
        Worte wie die Seite (berufleveln.rang_zeile, stufe_warnung)."""
        self.assertEqual(ohne_farbe(self.de["bvwahl300.fuss"]), bl.stufe_warnung(bl.raenge_noetig(38, 300, 75), 23))
        self.assertEqual(ohne_farbe(self.de["bvwahl300.fuss"]), "Achtung: Level 23 reicht nicht. Rang Fachmann ab Skill 225 braucht vermutlich Level 35.")
        self.assertEqual(ohne_farbe(self.en["bvwahl300.fuss"]), "Warning: level 23 is not enough. Rank Artisan at skill 225 probably needs level 35.")
        self.assertTrue(ohne_farbe(self.de["bv.fuss"]).startswith(bl.rang_zeile(bl.raenge_noetig(200, 300, 225)) + "  ·  "))
        self.assertIn("Rangkosten beim Lehrer nicht eingerechnet", ohne_farbe(self.de["bvwahl300.zeile3"]))   # Zeile 3 hat Platz
        self.assertEqual(self.de["bvrang.fuss"], "nil")                          # bis 225 mit Rang Experte: kein Rang noetig
        self.assertEqual(self.de["bvwahl.fuss"], "nil")
        self.assertNotIn("Rangkosten", self.de["bvrang.zeile3"])

    def test_rangtabelle_wie_python(self):
        roh = (Path(QUELLE) / "GrobListen.lua").read_text(encoding="utf8")
        m = re.search(r"local BV_RAENGE = \{(.*)\}\r?\n", roh)
        lua = [tuple(int(x) for x in t) for t in re.findall(r"\{ (\d+), (\d+) \}", m.group(1))]
        self.assertEqual(lua, [(ab, stufe) for ab, _, _, stufe in bl.RAENGE])
        de = dict(re.findall(r'(?m)^  (bv_rang_\d+) = "(.*)",$', roh[:roh.index("local EN = {")]))
        en = dict(re.findall(r'(?m)^  (bv_rang_\d+) = "(.*)",$', roh[roh.index("local EN = {"):]))
        self.assertEqual(de, {"bv_rang_%d" % ab: name for ab, name, _, _ in bl.RAENGE})
        self.assertEqual(en, {"bv_rang_%d" % ab: name for ab, _, name, _ in bl.RAENGE})

    def test_gleiche_vorlage_und_rang(self):
        d = self.de
        self.assertEqual(d["bvplus.zeile1"], d["bv.zeile1"])                    # +100 gleicht bis 300 (gl)
        self.assertEqual(d["bvplus.tabelle"], d["bv.tabelle"])
        self.assertIn("Skill 200–225", ohne_farbe(d["bvrang.zeile1"]))
        self.assertIn("5 Skillpunkte ohne Rezept", ohne_farbe(d["bvrang.zeile3"]))
        self.assertEqual(d["bvrang.zeile2"], "")                                 # kein Rueckverkauf

    def test_paare_alle_auf_einmal(self):
        d = self.de
        # Klick auf das zweite Paar waehlt es (wie frueher ein Klick weiter), Klick auf das erste wieder zurueck
        self.assertIn("Erste Hilfe 38", d["bvwahl.wahl"])
        self.assertIn("…", d["bvwahl.wahl"])                                     # langer Name gekuerzt
        self.assertIn("Skill 38–75", ohne_farbe(d["bvwahl.zeile1"]))           # Vorlage "naechster Rang" bleibt gewaehlt
        self.assertIn("Alchemie 200", d["bvwahl2.wahl"])
        for name, a in self.alle():
            # sechs Paare in zwei Reihen, alle sichtbar, Text passt (Name gekuerzt), das sechste waehlbar; drei weitere im Tooltip
            self.assertEqual(len(a["bvsechs.paare"].split(" | ")), 6, name)
            self.assertEqual(a["bvsechs.wahl"], a["bvsechs.paare"].split(" | ")[3], name)   # eigener Charakter zuerst gewaehlt
            self.assertEqual(a["bvsechs6.wahl"], a["bvsechs.paare"].split(" | ")[5], name)
            self.assertIn("Zauberkundige", ohne_farbe(a["bvsechs.tipp"]), name)
            self.assertIn("3", ohne_farbe(a["bvsechs.tipp"]), name)
            # ein Paar: eine Reihe, alles darunter rueckt nach oben
            self.assertEqual(a["bveins.lage"], "1:22:98", name)
        self.assertIn("Lederverarbeitung 125", self.de["bvsechs.paare"])
        self.assertIn("Leatherworking 125", self.en["bvsechs.paare"])
        self.assertIn("3 weitere zeigt die Seite.", ohne_farbe(self.de["bvsechs.tipp"]))

    def test_gold_budget(self):
        d = self.de
        self.assertEqual(d["bvgold0.sichtbar"], "true:false:false:true")
        self.assertIn("Gold-Budget eintragen", ohne_farbe(d["bvgold0.zeile1"]))
        self.assertEqual(d["bvgold0.tabelle"], "")
        self.assertIn("reichen etwa bis Skill 207", ohne_farbe(d["bvgold30.zeile1"]))
        self.assertEqual(len(d["bvgold30.tabelle"].split(" # ")), 1)            # nur Schritte unter Skill 207
        self.assertIn("reichen etwa bis Skill 266", ohne_farbe(d["bvgold500.zeile1"]))
        self.assertIn("reichen bis 300", ohne_farbe(d["bvgoldganz.zeile1"]))
        self.assertIn("Mehr als dein verfügbares Gold (5.000g", ohne_farbe(d["bvgoldmehr.zeile2"]))

    def test_anlegen_schreibt_einen_auftrag(self):
        for name, a in self.alle():
            ohne, feld = a["anlegen.ohne"].split(":", 1)
            self.assertEqual(ohne, "0", name)                                    # ohne Einheit: erst ins Feld, nichts geschickt
            self.assertNotEqual(feld, "123", name)
            self.assertEqual(a["anlegen.eintrag"], "1:berufsliste:Tom Eiche-Forever:alchemy:gold:%s" % a["anlegen.eintrag"].split(":")[-1], name)
            self.assertGreater(int(a["anlegen.eintrag"].split(":")[-1]), 0)
            self.assertEqual(a["anlegen.doppelt"], "1", name)                    # derselbe wartende Auftrag nicht zweimal
            self.assertEqual(a["anlegen.zwei"], "2:300:nil", name)
            self.assertEqual(a["auftraege"], "2", name)
        self.assertEqual(self.de["knopf.wartet"], "Für Beruf leveln einkaufen (2)")
        self.assertIn("Wird vom Programm angelegt", ohne_farbe(self.de["bvwartet.stand"]))
        self.assertIn("Being created by the program", ohne_farbe(self.en["bvwartet.stand"]))
        self.assertIn("prüfen", ohne_farbe(self.de["bvohne.stand"]))

    def test_antworten(self):
        d = self.de
        self.assertIn("keinen Weg", ohne_farbe(d["bvfehler.stand"]))
        self.assertEqual(ohne_farbe(d["bvda.stand"]), "Liste angelegt: Verkaufen 20x Flask.")
        self.assertIn("bis Skill 300", ohne_farbe(d["bvkommt.stand"]))
        self.assertIn("no route", ohne_farbe(self.en["bvfehler.stand"]).lower())

    def test_zurueck_und_weg_im_listenkopf(self):
        for name, a in self.alle():
            self.assertEqual(a["zurueck"], "false:true", name)
            self.assertEqual(a["wegL7"].split("|")[0], "true", name)
            self.assertTrue(a["wegL7"].endswith("|true|true"), (name, a["wegL7"]))   # Kopfzeile schmaler, Knopftext passt
            self.assertEqual(a["wegL1"].split("|")[0], "false", name)
        self.assertEqual(self.de["wegL7"].split("|")[1], "Weg: 14 Schritte")
        self.assertEqual(self.de["wegL3"].split("|")[1], "Ziel erreicht")
        t = ohne_farbe(self.de["wegL7.tipp"])
        for teil in ("Weg ab Skill 200 bis 300", "Skill 200–210: 25 × Item 13446 (Lehrer/Händler)", "Skill 210–215: 16 × Rezept 7836 (Rezept im AH)",
                     "Skill 215–300: 150 × 12 weitere Schritte", "Rangkosten beim Lehrer nicht eingerechnet"):
            self.assertIn(teil, t, teil)

    def test_gekuerzte_antworten_haengen_nicht(self):
        for name, a in self.alle():
            self.assertEqual(a["alt.staende"], "fehler:alt,fehler:alt", name)
            self.assertEqual(a["ohneag.staende"], "gelesen,gelesen", name)          # ohne ag: wie bisher
        self.assertIn("nicht mehr im Export", ohne_farbe(self.de["bvalt.stand"]))
        self.assertIn("no longer in the export", ohne_farbe(self.en["bvalt.stand"]))
        self.assertEqual(self.de["alt.knopf"], "Für Beruf leveln einkaufen")       # zaehlen nicht mehr als wartend

    def test_ohne_vorlagen(self):
        for name, a in self.alle():
            self.assertEqual(a["leer.anlegen"], "0", name)
        self.assertIn("Keine Vorlage vom Programm", ohne_farbe(self.de["bvleer.zeile1"]))
        self.assertEqual(self.de["bvleer.tabelle"], "")


if __name__ == "__main__":
    unittest.main()
