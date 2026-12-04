"""Addon RobsHandel 0.23.0 (Plan P4/P5): Reiter, Listen, Eingabefeld, Kaufbeleg. Ohne Lua-Interpreter: ein kleiner Lua-5.1-Parser
prueft die Syntax aller Dateien und findet lokale Namen, die vor ihrer Deklaration benutzt werden (dann waeren sie global und nil).
Dazu: Link-Einfuegen nur per hooksecurefunc, keine ueberschriebenen globalen Funktionen, keine neuen Aufrufe ans Auktionshaus,
Felder der Listenaenderungen wie in doku\\Austauschformat-Listen.md, Versionen, TOC, Export der Listen hin und zurueck."""

import re
import unittest
from pathlib import Path

from handel import addon_export, addon_installation
from handel.auswertung import kaufbelege, listen
from handel.sammler import addon, lua_tabelle
from tests import hilfe
from tests.test_listen import ELIXIR, ERZ, T, TESTTRANK, Grundlage

PROJEKT = Path(__file__).resolve().parent.parent
QUELLE = PROJEKT / "addon" / "RobsHandel"
DOKU = PROJEKT / "doku" / "Austauschformat-Listen.md"


# ---------------------------------------------------------------------------------------------------------------------
# Ein kleiner Lua-5.1-Parser: Syntax und Gueltigkeitsbereiche, kein Ausfuehren
# ---------------------------------------------------------------------------------------------------------------------

SCHLUESSELWOERTER = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local", "nil", "not", "or",
                     "repeat", "return", "then", "true", "until", "while"}
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ZAHL = re.compile(r"0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?")
_LANG = re.compile(r"\[(=*)\[")
_KOMMENTAR_LANG = re.compile(r"--\[(=*)\[")
_ZEICHEN3 = ("...",)
_ZEICHEN2 = ("..", "==", "~=", "<=", ">=")
_ZEICHEN1 = set("+-*/%^#<>=(){}[];:,.")


class LuaFehler(Exception):
    pass


def zerlege(text):
    """Tokens als (art, wert, zeile); art: name, kw, op, string, number, eof."""
    aus, i, n, zeile = [], 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            zeile += 1
            i += 1
        elif c in " \t\r":
            i += 1
        elif text.startswith("--", i):
            m = _KOMMENTAR_LANG.match(text, i)
            if m:
                ende = text.find("]" + m.group(1) + "]", m.end())
                if ende < 0:
                    raise LuaFehler("Zeile %d: Kommentar ohne Ende" % zeile)
                zeile += text.count("\n", i, ende)
                i = ende + len(m.group(1)) + 2
            else:
                j = text.find("\n", i)
                i = n if j < 0 else j
        elif _LANG.match(text, i):
            m = _LANG.match(text, i)
            ende = text.find("]" + m.group(1) + "]", m.end())
            if ende < 0:
                raise LuaFehler("Zeile %d: lange Zeichenkette ohne Ende" % zeile)
            aus.append(("string", text[m.end():ende], zeile))
            zeile += text.count("\n", i, ende)
            i = ende + len(m.group(1)) + 2
        elif c in "\"'":
            j = i + 1
            while True:
                if j >= n or text[j] == "\n":
                    raise LuaFehler("Zeile %d: Zeichenkette ohne Ende" % zeile)
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == c:
                    break
                j += 1
            aus.append(("string", text[i + 1:j], zeile))
            i = j + 1
        elif c.isdigit() or (c == "." and i + 1 < n and text[i + 1].isdigit()):
            m = _ZAHL.match(text, i)
            aus.append(("number", m.group(0), zeile))
            i = m.end()
        elif c.isalpha() or c == "_":
            m = _NAME.match(text, i)
            w = m.group(0)
            aus.append(("kw" if w in SCHLUESSELWOERTER else "name", w, zeile))
            i = m.end()
        else:
            for z in _ZEICHEN3 + _ZEICHEN2:
                if text.startswith(z, i):
                    aus.append(("op", z, zeile))
                    i += len(z)
                    break
            else:
                if c not in _ZEICHEN1:
                    raise LuaFehler("Zeile %d: unbekanntes Zeichen %r" % (zeile, c))
                aus.append(("op", c, zeile))
                i += 1
    aus.append(("eof", None, zeile))
    return aus


BINAER = {"+": (6, 6), "-": (6, 6), "*": (7, 7), "/": (7, 7), "%": (7, 7), "^": (10, 9), "..": (5, 4), "==": (3, 3), "~=": (3, 3), "<": (3, 3),
          "<=": (3, 3), ">": (3, 3), ">=": (3, 3), "and": (2, 2), "or": (1, 1)}
UNAER = 8


class Parser:
    """Recursive descent nach lparser.c (Lua 5.1). Merkt sich globale Lese- und Schreibzugriffe und Zuweisungen an Felder globaler Tabellen."""

    def __init__(self, text):
        self.t = zerlege(text)
        self.i = 0
        self.bereiche = [set()]
        self.global_gelesen = {}        # Name -> erste Zeile
        self.global_geschrieben = {}
        self.feld_geschrieben = {}      # globale Tabelle -> {Feld}
        self.lokal_irgendwo = set()

    # -- Tokens
    def sieh(self, k=0):
        return self.t[self.i + k]

    def ist(self, wert, art=None):
        a, w, _ = self.sieh()
        return w == wert and (art is None or a == art) and a in ("op", "kw")

    def nimm(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def erwarte(self, wert):
        a, w, z = self.nimm()
        if w != wert or a not in ("op", "kw"):
            raise LuaFehler("Zeile %d: %r erwartet, %r gefunden" % (z, wert, w))

    def name(self):
        a, w, z = self.nimm()
        if a != "name":
            raise LuaFehler("Zeile %d: Name erwartet, %r gefunden" % (z, w))
        return w

    # -- Gueltigkeitsbereiche
    def lokal(self, name):
        self.bereiche[-1].add(name)
        self.lokal_irgendwo.add(name)

    def bekannt(self, name):
        return any(name in b for b in self.bereiche)

    def lies(self, name, zeile):
        if not self.bekannt(name):
            self.global_gelesen.setdefault(name, zeile)

    # -- Bloecke
    def chunk(self):
        self.block()
        if self.sieh()[0] != "eof":
            raise LuaFehler("Zeile %d: unerwartet %r" % (self.sieh()[2], self.sieh()[1]))

    def blockende(self):
        a, w, _ = self.sieh()
        return a == "eof" or (a == "kw" and w in ("end", "else", "elseif", "until"))

    def block(self, neu=True):
        if neu:
            self.bereiche.append(set())
        while not self.blockende():
            if self.ist("return", "kw"):
                self.nimm()
                if not self.blockende() and not self.ist(";"):
                    self.ausdrucksliste()
                if self.ist(";"):
                    self.nimm()
                if not self.blockende():
                    raise LuaFehler("Zeile %d: nach return muss der Block enden" % self.sieh()[2])
                break
            if self.ist("break", "kw"):
                self.nimm()
                if self.ist(";"):
                    self.nimm()
                if not self.blockende():
                    raise LuaFehler("Zeile %d: nach break muss der Block enden" % self.sieh()[2])
                break
            self.anweisung()
            if self.ist(";"):
                self.nimm()
        if neu:
            self.bereiche.pop()

    def anweisung(self):
        a, w, z = self.sieh()
        if a == "kw" and w == "if":
            self.nimm()
            self.ausdruck()
            self.erwarte("then")
            self.block()
            while self.ist("elseif", "kw"):
                self.nimm()
                self.ausdruck()
                self.erwarte("then")
                self.block()
            if self.ist("else", "kw"):
                self.nimm()
                self.block()
            self.erwarte("end")
        elif a == "kw" and w == "while":
            self.nimm()
            self.ausdruck()
            self.erwarte("do")
            self.block()
            self.erwarte("end")
        elif a == "kw" and w == "do":
            self.nimm()
            self.block()
            self.erwarte("end")
        elif a == "kw" and w == "for":
            self.nimm()
            erster = self.name()
            if self.ist("="):
                self.nimm()
                self.ausdruck()
                self.erwarte(",")
                self.ausdruck()
                if self.ist(","):
                    self.nimm()
                    self.ausdruck()
                namen = [erster]
            else:
                namen = [erster]
                while self.ist(","):
                    self.nimm()
                    namen.append(self.name())
                self.erwarte("in")
                self.ausdrucksliste()
            self.erwarte("do")
            self.bereiche.append(set())
            for n in namen:
                self.lokal(n)
            self.block(neu=False)
            self.bereiche.pop()
            self.erwarte("end")
        elif a == "kw" and w == "repeat":
            self.nimm()
            self.bereiche.append(set())
            self.block(neu=False)
            self.erwarte("until")
            self.ausdruck()
            self.bereiche.pop()
        elif a == "kw" and w == "function":
            self.nimm()
            zeile = self.sieh()[2]
            erster = self.name()
            methode, mit_feld = False, False
            if self.ist(".") or self.ist(":"):
                self.lies(erster, zeile)
            while self.ist("."):
                self.nimm()
                feld = self.name()
                if not mit_feld and not self.bekannt(erster):
                    self.feld_geschrieben.setdefault(erster, set()).add(feld)
                mit_feld = True
            if self.ist(":"):
                self.nimm()
                self.name()
                methode = True
            if not mit_feld and not methode:
                if not self.bekannt(erster):
                    self.global_geschrieben.setdefault(erster, zeile)
            self.funktionsrumpf(methode)
        elif a == "kw" and w == "local":
            self.nimm()
            if self.ist("function", "kw"):
                self.nimm()
                self.lokal(self.name())
                self.funktionsrumpf(False)
            else:
                namen = [self.name()]
                while self.ist(","):
                    self.nimm()
                    namen.append(self.name())
                if self.ist("="):
                    self.nimm()
                    self.ausdrucksliste()
                for n in namen:
                    self.lokal(n)
        else:
            ziele = [self.suffix_ausdruck()]
            if self.ist("=") or self.ist(","):
                while self.ist(","):
                    self.nimm()
                    ziele.append(self.suffix_ausdruck())
                self.erwarte("=")
                for art, wert in ziele:
                    if art == "aufruf":
                        raise LuaFehler("Zeile %d: Zuweisung an einen Aufruf" % z)
                    if art == "name" and not self.bekannt(wert):
                        self.global_geschrieben.setdefault(wert, z)
                        if self.global_gelesen.get(wert) == z:
                            del self.global_gelesen[wert]
                    if art == "feld" and wert:
                        self.feld_geschrieben.setdefault(wert[0], set()).add(wert[1])
                self.ausdrucksliste()
            elif ziele[0][0] != "aufruf":
                raise LuaFehler("Zeile %d: Anweisung erwartet" % z)

    def funktionsrumpf(self, methode):
        self.erwarte("(")
        self.bereiche.append(set())
        if methode:
            self.lokal("self")
        if not self.ist(")"):
            while True:
                if self.ist("..."):
                    self.nimm()
                    break
                self.lokal(self.name())
                if not self.ist(","):
                    break
                self.nimm()
        self.erwarte(")")
        self.block(neu=False)
        self.bereiche.pop()
        self.erwarte("end")

    # -- Ausdruecke
    def ausdrucksliste(self):
        self.ausdruck()
        while self.ist(","):
            self.nimm()
            self.ausdruck()

    def ausdruck(self, grenze=0):
        a, w, _ = self.sieh()
        if (a == "kw" and w == "not") or (a == "op" and w in ("-", "#")):
            self.nimm()
            self.ausdruck(UNAER)
        else:
            self.einfach()
        while True:
            a, w, _ = self.sieh()
            if a not in ("op", "kw") or w not in BINAER or BINAER[w][0] <= grenze:
                break
            self.nimm()
            self.ausdruck(BINAER[w][1])

    def einfach(self):
        a, w, z = self.sieh()
        if a in ("number", "string") or (a == "kw" and w in ("nil", "true", "false")) or (a == "op" and w == "..."):
            self.nimm()
        elif a == "op" and w == "{":
            self.tabelle()
        elif a == "kw" and w == "function":
            self.nimm()
            self.funktionsrumpf(False)
        else:
            self.suffix_ausdruck()

    def tabelle(self):
        self.erwarte("{")
        while not self.ist("}"):
            if self.ist("["):
                self.nimm()
                self.ausdruck()
                self.erwarte("]")
                self.erwarte("=")
                self.ausdruck()
            elif self.sieh()[0] == "name" and self.sieh(1)[1] == "=" and self.sieh(1)[0] == "op":
                self.nimm()
                self.nimm()
                self.ausdruck()
            else:
                self.ausdruck()
            if self.ist(",") or self.ist(";"):
                self.nimm()
            elif not self.ist("}"):
                raise LuaFehler("Zeile %d: , oder } erwartet" % self.sieh()[2])
        self.erwarte("}")

    def suffix_ausdruck(self):
        """Gibt (art, wert) zurueck: ("name", Name), ("feld", (globale Tabelle oder None, Feld)), ("aufruf", None), ("klammer", None)."""
        a, w, z = self.sieh()
        if a == "name":
            self.nimm()
            self.lies(w, z)
            art, wert = "name", w
            basis = None if self.bekannt(w) else w
        elif a == "op" and w == "(":
            self.nimm()
            self.ausdruck()
            self.erwarte(")")
            art, wert, basis = "klammer", None, None
        else:
            raise LuaFehler("Zeile %d: Ausdruck erwartet, %r gefunden" % (z, w))
        erste = True
        while True:
            a, w, z = self.sieh()
            if a == "op" and w == ".":
                self.nimm()
                feld = self.name()
                art, wert = "feld", ((basis, feld) if erste and basis else None)
            elif a == "op" and w == "[":
                self.nimm()
                self.ausdruck()
                self.erwarte("]")
                art, wert = "feld", ((basis, "[]") if erste and basis else None)
            elif a == "op" and w == ":":
                self.nimm()
                self.name()
                self.argumente()
                art, wert = "aufruf", None
            elif (a == "op" and w in ("(", "{")) or a == "string":
                self.argumente()
                art, wert = "aufruf", None
            else:
                return art, wert
            erste = False

    def argumente(self):
        a, w, z = self.sieh()
        if a == "string":
            self.nimm()
        elif a == "op" and w == "{":
            self.tabelle()
        elif a == "op" and w == "(":
            self.nimm()
            if not self.ist(")"):
                self.ausdrucksliste()
            self.erwarte(")")
        else:
            raise LuaFehler("Zeile %d: Argumente erwartet" % z)


def pruefe(text):
    p = Parser(text)
    p.chunk()
    return p


def dateien():
    return {n: (QUELLE / n).read_text(encoding="utf8") for n in addon_installation.toc_dateien() if n.endswith(".lua")}


def funktion(text, kopf):
    """Der Quelltext ab kopf bis zum naechsten Kopf auf Spalte 0 (local function / function / RH.Bei)."""
    start = text.index(kopf)
    m = re.compile(r"(?m)^(local function |function |RH\.Bei\()").search(text, start + len(kopf))
    return text[start:m.start() if m else len(text)]


# ---------------------------------------------------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------------------------------------------------

class ParserSelbsttest(unittest.TestCase):
    def test_erkennt_fehler(self):
        pruefe("local a = { 1, 2; x = 3, [4] = 5 } local function f(...) return a end f() a.b, c = 1, 2")
        for kaputt in ("if x then", "local x = = 1", "f(", "x = 1 +", "a.b.c", "return 1 x = 2", "local t = { a = }", "x = 1 // 2",
                       "goto ende", "x += 1", "while true do end end", "for i = 1 do end", "s = \"offen\nx\""):
            with self.assertRaises(LuaFehler, msg=kaputt):
                pruefe(kaputt)

    def test_findet_benutzung_vor_deklaration(self):
        p = pruefe("local function a() return B() end local function B() return 1 end")
        self.assertIn("B", p.global_gelesen)
        self.assertIn("B", p.lokal_irgendwo)
        p = pruefe("local x = 1 function y() return x end Foo = 2 Bar.baz = 3 local t = {} t.q = 1")
        self.assertEqual(set(p.global_gelesen), {"Bar"})
        self.assertEqual(set(p.global_geschrieben), {"y", "Foo"})
        self.assertEqual(p.feld_geschrieben, {"Bar": {"baz"}})


class LuaDateien(unittest.TestCase):
    def test_syntax_aller_dateien(self):
        for name, text in dateien().items():
            with self.subTest(name):
                pruefe(text)

    def test_kein_lokaler_name_vor_seiner_deklaration(self):
        """Ein Name, der in der Datei irgendwo lokal ist, darf nirgends global gelesen werden: sonst stuende ein Aufruf vor der
        Deklaration (in Lua dann nil). Ausnahme: Namen, die auch als Spielfunktion gemeint sind, gibt es hier keine."""
        for name, text in dateien().items():
            p = pruefe(text)
            with self.subTest(name):
                self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})

    def test_keine_globalen_ueberschreibungen(self):
        """Das Addon legt nur eigene Globale an und aendert keine Spielfunktion (kein ChatEdit_InsertLink = ..., kein
        HandleModifiedItemClick = ...). Felder schreibt es nur in eigene Tabellen und in SlashCmdList."""
        erlaubt = {"RobsHandelDB", "SLASH_ROBSHANDEL1", "SLASH_ROBSHANDEL2", "SLASH_ROBSHANDELGROB1"}
        for name, text in dateien().items():
            if name in ("Daten.lua", "Testfaelle.lua"):
                continue
            p = pruefe(text)
            with self.subTest(name):
                self.assertLessEqual(set(p.global_geschrieben), erlaubt)
                self.assertLessEqual(set(p.feld_geschrieben), {"RobsHandelDB", "SlashCmdList", "_G"})
                self.assertLessEqual(p.feld_geschrieben.get("_G", set()), {"RobsHandel"})
                self.assertLessEqual(p.feld_geschrieben.get("SlashCmdList", set()), {"[]"})

    def test_link_nur_mit_hooksecurefunc(self):
        # Fenster.lua entfiel mit Paket 5: die Shift-Klick-Haken stehen nur noch in ListenEdit.lua (RH.Liste).
        alles = "\n".join(dateien().values())
        edit = dateien()["ListenEdit.lua"]
        self.assertNotRegex(alles, r"(ChatEdit_InsertLink|HandleModifiedItemClick|ChatFrameUtil\s*\.\s*InsertLink|SetItemRef)\s*=[^=]")
        self.assertNotRegex(alles, r"_G\s*\[")
        self.assertEqual(sorted(n for n, t in dateien().items() if re.search(r'hooksecurefunc\((ChatFrameUtil, "InsertLink"|"ChatEdit_InsertLink")', t)),
                         ["ListenEdit.lua"])
        self.assertIn('hooksecurefunc(ChatFrameUtil, "InsertLink", function(...)', edit)
        self.assertIn('hooksecurefunc("ChatEdit_InsertLink", function(...)', edit)
        haken = funktion(edit, "local function HakeLinks()")
        self.assertIn('type(ChatFrameUtil) == "table" and type(ChatFrameUtil.InsertLink) == "function"', haken)
        self.assertIn('type(ChatEdit_InsertLink) == "function"', haken)
        # Der Haken tut nur etwas, solange ein angemeldetes GROB-Feld den Fokus hat.
        nimm = funktion(edit, "function Liste.NimmLink(...)")
        self.assertLess(nimm.index("Liste.FeldMitFokus()"), nimm.index("x.rueckruf(id, link)"))
        self.assertIn("f:HasFocus()", funktion(edit, "function Liste.FeldMitFokus()"))
        # Ziehen: Cursor lesen, danach freigeben; nichts wird bewegt.
        ziehen = funktion(edit, "function Liste.ItemVomCursor()")
        self.assertLess(ziehen.index("GetCursorInfo()"), ziehen.index("ClearCursor()"))
        self.assertNotRegex(alles, r"\b(PickupContainerItem|PickupItem|EquipCursorItem|DeleteCursorItem|AutoEquipCursorItem)\s*\(")
        # Eingehakt wird erst nach dem Laden aller Addons.
        self.assertRegex(edit, r'RH\.Bei\("PLAYER_LOGIN", function\(\)\n\s*RH\.Sicher\("GROB Link-Haken", HakeLinks\)')

    def test_keine_neuen_aufrufe_ans_auktionshaus(self):
        """Kaufen, Bieten, Einstellen, Abbrechen: unveraendert genau die alten Stellen (Einstellen und Abbrechen hinter den zwei Klicks)."""
        aufruf = re.compile(r"C_AuctionHouse\s*\.\s*(\w+)\s*\(")
        gefunden = {}
        for name, text in dateien().items():
            for m in aufruf.finditer("\n".join(z.split("--")[0] for z in text.splitlines())):
                gefunden.setdefault(m.group(1), []).append(name)
        for verboten in ("PlaceBid", "StartCommoditiesPurchase", "ConfirmCommoditiesPurchase", "ReplicateItems", "SendBrowseQuery"):
            self.assertNotIn(verboten, gefunden)
        # Genau eine Stelle je Aufruf, nur in AHAktion.lua (RH.AH). Fenster.lua (frueher die zweite Stelle) entfiel mit Paket 5.
        for name in ("PostItem", "PostCommodity", "CancelAuction"):
            self.assertEqual(gefunden[name], ["AHAktion.lua"], name)
        self.assertNotIn("Fenster.lua", dateien())
        # Die Listen-Bausteine (ListenEdit, GrobListen, KaufLage) sprechen nicht mit dem AH.
        for name in ("ListenEdit.lua", "GrobListen.lua", "KaufLage.lua"):
            self.assertNotRegex("\n".join(z.split("--")[0] for z in dateien()[name].splitlines()), r"C_AuctionHouse", name)
        kern = dateien()["Kern.lua"]
        modell = kern[kern.index("-- Listen (doku"):kern.index("-- /rh raid")]
        self.assertNotRegex(modell, r"C_AuctionHouse|StarteScan|SetScript|CreateFrame")

    def test_kein_dauertakt_kein_inventar_abfragen(self):
        texte = dateien()
        self.assertEqual(sorted(n for n, t in texte.items() for _ in re.finditer(r'SetScript\(\s*"OnUpdate"', t)), ["Kern.lua"])   # Fenster.lua (5-s-Takt) entfiel mit Paket 5
        messung = texte["Messung.lua"]
        beleg = messung[messung.index("-- Kaufbeleg (Austauschformat"):]
        self.assertNotRegex(beleg, r"GetItemCount|GetContainerItemInfo|BAG_UPDATE|PlatzInfo")             # Kauf nie aus dem Bestand

    def test_kaufbeleg_nur_nach_bestaetigung(self):
        texte = dateien()
        alles = "\n".join(texte.values())
        self.assertEqual(len(re.findall(r'RH\.Eintrag\("kauf_ok"', alles)), 1)
        messung = texte["Messung.lua"]
        belege = funktion(messung, "local function Belege(quelle, item, menge, kupfer)")
        self.assertIn('RH.Eintrag("kauf_ok", { item = item, menge = menge, kupfer = math.max(0, math.floor(tonumber(kupfer) or 0)) })', belege)
        # Belege wird nur aus den Ereignissen eines gelungenen Kaufs gerufen.
        erlaubt = {"COMMODITY_PURCHASE_SUCCEEDED", "AUCTION_HOUSE_SHOW_COMMODITY_WON_NOTIFICATION", "CHAT_MSG_SYSTEM"}
        for m in re.finditer(r"Belege\(\"", messung):
            davor = messung[:m.start()]
            ereignis = re.findall(r'RH\.Bei\("(\w+)"|^local function (\w+)', davor, re.M)[-1]
            self.assertIn(ereignis[0] or ereignis[1], erlaubt | {"StueckGewonnen"})
        stueck = funktion(messung, "local function StueckGewonnen(art, auktion)")
        self.assertIn("Enum.AuctionHouseNotification.AuctionWon", stueck)
        self.assertIn("if gewonnen == nil or art ~= gewonnen then", stueck)
        self.assertEqual(set(re.findall(r'StueckGewonnen\(art', messung)) and len(re.findall(r'RH\.Bei\("AUCTION_HOUSE_SHOW_(?:FORMATTED_)?NOTIFICATION"', messung)), 2)
        # Konstanten des Clients nur geprueft: Muster() nimmt nil hin.
        self.assertIn('if type(vorlage) ~= "string" or vorlage == "" then', funktion(messung, "local function Muster(vorlage)"))
        self.assertIn("Muster(_G.ERR_AUCTION_WON_S)", messung)
        self.assertIn("Muster(_G.ERR_AUCTION_COMMODITY_WON_S)", messung)
        # Ereignisse meldet RH.Bei hinter pcall an: ein unbekanntes Ereignis stoert nicht.
        self.assertIn("pcall(rahmen.RegisterEvent, rahmen, ereignis)", texte["Kern.lua"])
        # Die Kaufzeilen erledigt nur der Beleg (Fenster.lua entfiel mit Paket 5; die eine Kaufliste steht in KaufLage.lua):
        # offenJetzt rechnet nur mit K.Gekauft (kauf_ok), nie mit dem Bestand. RH.ListenLage (Vorrat, am Dateiende) darf Bestand lesen.
        lage = texte["KaufLage.lua"]
        liste = lage[:lage.index("-- Kurzlage fuer Leisten-Tooltip")]
        self.assertNotRegex(liste, r"Bestand\(|EigeneZahl|GetItemCount|listenBestand")
        self.assertIn("local gekauft, zuletzt = K.Gekauft(item)", funktion(lage, "local function Zeile(roh, filter, wartet)"))
        self.assertIn("r.offenJetzt = math.max(0, bedarf - gekauft)", lage)

    def test_aenderungen_wie_im_austauschformat(self):
        hilfe.braucht(DOKU)
        doku = DOKU.read_text(encoding="utf8")
        felder_doku = {}
        for op, felder in re.findall(r"^\| `(\w+)` \| ([^|]+) \|", doku, re.M):
            felder_doku[op] = set(re.findall(r"`(\w+)`", felder))
        self.assertEqual(set(felder_doku), {"neue_liste", "neu", "setze", "loesche", "erledigt", "loesche_liste", "neues_profil", "profil_setze"})
        alles = "\n".join(dateien().values())
        benutzt = {}
        # Seit Paket 5 (Fenster.lua entfiel) schreibt nur RH.Liste (ListenEdit.lua) ueber Schreibe -> RH.ListenAenderung.
        edit = dateien()["ListenEdit.lua"]
        aufrufer = sorted(n for n, t in dateien().items() for _ in re.finditer(r"RH\.ListenAenderung\(", "\n".join(z.split("--")[0] for z in t.splitlines())))
        self.assertEqual(aufrufer, ["Kern.lua", "ListenEdit.lua"])                          # Definition in Kern.lua + Schreibe
        self.assertIn("return RH.ListenAenderung(op, t)", funktion(edit, "local function Schreibe(op, t)"))
        for op, inhalt in re.findall(r'(?:RH\.ListenAenderung|\bSchreibe)\("(\w+)", \{([^}]*)', alles):
            benutzt.setdefault(op, set()).update(re.findall(r"(\w+) =", inhalt.split("{")[0]))   # verschachteltes felder = { ... } nicht
        self.assertEqual(benutzt["erledigt"], {"liste"})
        self.assertEqual(benutzt["loesche_liste"], {"liste"})
        self.assertEqual(set(benutzt), set(felder_doku))                                    # alle acht Aenderungen gibt es im Spiel
        for op, felder in benutzt.items():
            erlaubt = felder_doku[op] | ({"tid"} if op in ("neu", "neue_liste", "neues_profil") else set())
            self.assertLessEqual(felder, erlaubt, op)
        # tid bekommt jeder neu/neue_liste-Eintrag mit seiner eigenen nr, im Format A|<char>-<realm>|<nr>
        kern = dateien()["Kern.lua"]
        self.assertIn('return "A|" .. tostring(RH.Name()) .. "-" .. RH.Realm() .. "|" .. tostring(nr)', kern)
        aenderung = funktion(kern, "function RH.ListenAenderung(op, t)")
        self.assertIn('local e = RH.Eintrag("liste", t)', aenderung)
        self.assertIn("e.tid = RH.TempId(e.nr)", aenderung)
        # Die Felder einer Zeile sind die des Programms (sammler/addon.py ADDON_FELDER), auch die, die das Fenster setzt.
        felder = re.search(r"local LISTEN_FELDER = \{([^}]*)\}", kern).group(1)
        self.assertEqual(set(re.findall(r'"(\w+)"', felder)), set(addon.ADDON_FELDER))
        preis = funktion(edit, "function Liste.PreisFeld(art)")
        self.assertIn('return "zielpreis"', preis)
        self.assertIn('return "kauflimit"', preis)
        self.assertIn("local GELD_FELDER = { kauflimit = true, zielpreis = true }", edit)
        # basis ist immer der zuletzt geladene rev der Zeile
        self.assertIn('Schreibe("setze", { zeile = z.id, basis = z.basisRev or 0, felder = geaendert })', edit)
        self.assertIn('Schreibe("loesche", { zeile = z.id, basis = z.basisRev or 0 })', edit)
        self.assertIn("kopie.basisRev = kopie.rev", kern)
        self.assertIn("rev = 0, basisRev = 1, neu = true", kern)                         # im Spiel neu: das Programm beginnt mit rev 1
        # Listenaenderungen und Kaufbelege fallen nicht der Obergrenze von 3000 Eintraegen zum Opfer.
        self.assertIn('alt.art == "liste" or alt.art == "kauf_ok"', funktion(kern, "function RH.Eintrag(art, t)"))

    def test_sicht_entfernt_grabsteine_und_belebt_nichts(self):
        kern = dateien()["Kern.lua"]
        sicht = funktion(kern, "local function BaueSicht()")
        for teil in ("not Weg(l.id)", "not Weg(z.id)", "Weg(id) or Weg(tid)", "lokal[id] or ids[id] or id", 'e.art == "liste"',
                     'a.ergebnis == "konflikt" or a.ergebnis == "abgelehnt"', "z.wartet = true", "l.wartet = true"):
            self.assertIn(teil, sicht, teil)
        self.assertIn("if quittung > 0 and quittung <= db.nr then", kern)                  # quittiert = aus den Eintraegen

    def test_fenster_einstellungen_und_reiter(self):
        # Fenster.lua entfiel mit Paket 5: seine Reiter, Texte, Dialoge und Ablage (RobsHandelDB.fenster) sind weg. GROB-Gegenstuecke:
        # Escape (Grob.lua UISpecialFrames), Profilassistent (GrobProfile.lua/ListenEdit.lua, tests\test_listen_edit.py),
        # Kaufliste (KaufLage.lua, tests\test_kauflage.py). Hier bleiben Einstellungen, Briefkasten und Profil-Journal.
        texte = dateien()
        kern, grob, messung, edit = texte["Kern.lua"], texte["Grob.lua"], texte["Messung.lua"], texte["ListenEdit.lua"]
        self.assertIn("ahOeffnen = true,", kern)
        self.assertIn("postOeffnen = false,", kern)                                         # Briefkasten ab Werk aus (Review 1.12.)
        self.assertIn('RH.Einstellung("postOeffnen")', funktion(grob, 'RH.Bei("MAIL_SHOW"'))  # GROB oeffnet am Briefkasten nur damit
        self.assertNotIn("ZeigeFenster", messung)                                           # Messung oeffnet nichts mehr
        self.assertNotIn("RH.fenster", messung)
        self.assertIn('table.insert(UISpecialFrames, "RobsHandelGrob")', grob)
        self.assertNotRegex("\n".join(texte.values()), r'"RobsHandel(Fenster|Dialog|Versorgung)"')   # alte Rahmen gibt es nicht mehr
        # Profilassistent (0.24.0, B7): neues_profil / profil_setze, Auffuell-Wagen mit fuer.
        self.assertIn('Schreibe("neues_profil", {', edit)
        self.assertIn('Schreibe("profil_setze", {', edit)
        self.assertIn('zweck = "versorgung", fuer = vorratId })', edit)
        self.assertIn("neues_profil = true, profil_setze = true", kern)
        self.assertIn("local function WendePosten(l, e)", funktion(kern, "local function BaueSicht()"))
        self.assertIn('text == "status"', kern)
        self.assertIn('return RH.Geld(kupfer, "genau", false)', kern)                      # eine Geldregel (D-G3), genau ohne Runden

    def test_version_und_toc(self):
        kern = dateien()["Kern.lua"]
        toc = (QUELLE / "RobsHandel.toc").read_text(encoding="utf8")
        version = re.search(r'RH\.version = "([\d.]+)"', kern).group(1)
        self.assertEqual(version, "0.38.0")
        self.assertIn("## Version: %s\n" % version, toc)
        namen = addon_installation.toc_dateien()
        self.assertEqual(sorted(namen), sorted(p.name for p in QUELLE.glob("*.lua")))
        self.assertEqual(namen[0], "Kern.lua")                     # VT1: Daten.lua kommt aus dem Datenordner RobsHandelDaten
        self.assertLess(namen.index("Kern.lua"), namen.index("Messung.lua"))
        # Paket 5 (Ein Fenster): Fenster.lua ist weg; RH.Zeichne steht in Kern.lua, RH.ListenLage in KaufLage.lua.
        self.assertNotIn("Fenster.lua", namen)
        self.assertNotIn("Fenster.lua", toc)
        self.assertFalse((QUELLE / "Fenster.lua").exists())
        self.assertRegex(kern, r"(?m)^function RH\.Zeichne\(\)")
        self.assertRegex(dateien()["KaufLage.lua"], r"(?m)^function RH\.ListenLage\(\)")
        for name, t in dateien().items():
            with self.subTest(name):
                if name != "Kern.lua":
                    self.assertNotRegex(t, r"(?m)^\s*function RH\.(Zeichne|Abgleichen|ZeigeFenster)\(")
                if name != "KaufLage.lua":
                    self.assertNotRegex(t, r"(?m)^\s*function RH\.ListenLage\(")


class ExportDerListen(Grundlage):
    def test_hin_und_zurueck(self):
        w = self.wagen(name="MC")
        z_erz = listen.setze_zeile(self.con, w, ERZ, T + 10, menge=10, kauflimit=900)
        v = listen.lege_liste_an(self.con, "vorrat", "Tränke", T)
        listen.setze_zeile(self.con, v, ELIXIR, T + 20, min=12, ziel=24)
        # Was das Fenster schreibt: eine neue Wunschliste im Spiel, eine Zeile darin (liste = tid), Menge und Limit aendern, loeschen.
        rev = next(z["rev"] for z in addon_export.listen(self.con, self.k, T + 50)["zeilen"] if z["id"] == "Z%d" % z_erz)
        tid_liste, tid_zeile = "A|Tom Eiche-PvP|41", "A|Tom Eiche-PvP|42"
        n = addon.wende_listen_an(self.con, [
            (T + 100, 41, "Tom Eiche", dict(op="neue_liste", tid=tid_liste, typ="wunsch", name="Beobachten (im Spiel)")),
            (T + 101, 42, "Tom Eiche", dict(op="neu", tid=tid_zeile, liste=tid_liste, item=TESTTRANK, felder=dict(menge=2, zielpreis=250))),
            (T + 102, 43, "Tom Eiche", dict(op="setze", zeile="Z%d" % z_erz, basis=rev, felder=dict(menge=14, kauflimit=950))),
            (T + 103, 44, "Tom Eiche", dict(op="setze", zeile=tid_zeile, basis=1, felder=dict(zielpreis=240))),   # neue Zeile: rev 1
        ], T + 200)
        self.assertEqual(n, {"angenommen": 4})
        d = addon_export.baue(self.con, self.k, T + 300)
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
        lst = zurueck["listen"]
        self.assertEqual(lst["schema"], 1)
        listen_lua = list(lst["listen"].values())
        self.assertEqual({l["art"] for l in listen_lua}, {"wagen", "vorrat", "wunsch"})
        zeilen = {z["id"]: z for z in lst["zeilen"].values()}
        erz = zeilen["Z%d" % z_erz]
        self.assertEqual((erz["menge"], erz["kauflimit"], erz["gekauft"], erz["zustand"], erz["rev"]), (14, 950, 0, "offen", rev + 1))
        neu_id = lst["ids"][tid_zeile]
        self.assertEqual((zeilen[neu_id]["item"], zeilen[neu_id]["zielpreis"], zeilen[neu_id]["menge"]), (TESTTRANK, 240, 2))
        self.assertEqual(lst["ids"][tid_liste], zeilen[neu_id]["liste"])
        self.assertEqual({a["ergebnis"] for a in lst["antworten"].values()}, {"angenommen"})
        # Bestand fuer Vorrat und Beobachten (nicht fuer Wagen: dort zaehlt nur der Beleg), Normalpreis der Listenitems im Tooltip.
        bestand = zurueck["listenBestand"]
        self.assertIn(int(ELIXIR.split(":")[1]), bestand)
        # Ein Wagenitem zaehlt nur ueber den Beleg; Bestand hat es nur, wenn es in einer Vorlage steht (Profilassistent, 0.24.0).
        if int(ERZ.split(":")[1]) not in (zurueck.get("vorlagePreise") or {}):
            self.assertNotIn(int(ERZ.split(":")[1]), bestand)
        b = bestand[int(ELIXIR.split(":")[1])]
        self.assertEqual(b["g"], d["listenBestand"][int(ELIXIR.split(":")[1])]["g"])
        self.assertGreater(b["g"], 0)
        self.assertIn(int(ERZ.split(":")[1]), zurueck["tooltip"])
        # Loeschen und Abschliessen: die Ids stehen danach in weg und nicht mehr in den Zeilen.
        addon.wende_listen_an(self.con, [(T + 400, 45, "Tom Eiche", dict(op="loesche", zeile=neu_id, basis=zeilen[neu_id]["rev"])),
                                         (T + 401, 46, "Tom Eiche", dict(op="erledigt", liste="L%d" % w)),
                                         (T + 402, 47, "Tom Eiche", dict(op="loesche_liste", liste="L%d" % v))], T + 500)
        d2 = addon_export.listen(self.con, self.k, T + 600)
        self.assertIn(neu_id, d2["weg"])
        self.assertIn("L%d" % w, d2["weg"])
        self.assertIn("L%d" % v, d2["weg"])
        self.assertNotIn(neu_id, [z["id"] for z in d2["zeilen"]])
        self.assertEqual(addon_export.listen_bestand(self.con, dict(listen=[], zeilen=[])), {})
        self.assertEqual(addon_export.listen_bestand(None, d2), {})                      # Fehler: leer, nie ein Abbruch des Exports

    def test_kaufbeleg_des_addons_kommt_an(self):
        w = self.wagen(name="MC")
        z = listen.setze_zeile(self.con, w, ERZ, T + 10, menge=10)
        self.addon_eintrag(50, "kauf_ok", T + 100, dict(item=int(ERZ.split(":")[1]), menge=4, kupfer=3600))
        kaufbelege.abgleichen(self.con, self.k, T + 150)
        d =addon_export.listen(self.con, self.k, T + 200)
        zeile = next(x for x in d["zeilen"] if x["id"] == "Z%d" % z)
        self.assertEqual(zeile["gekauft"], 4)


if __name__ == "__main__":
    unittest.main()
