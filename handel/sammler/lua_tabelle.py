"""Kleiner Leser fuer SavedVariables-Dateien: globale Zuweisungen der Form NAME = <Wert>.

Kann: Zeichenketten mit Maskierungen, Zahlen, true/false/nil, verschachtelte Tabellen,
Schluessel in eckigen Klammern, Namen als Schluessel, Kommentare. Fuehrt keinen Lua-Code aus.
Tabellen werden zu dict. Eintraege ohne Schluessel bekommen wie in Lua die Nummern 1, 2, 3 ...
"""

import re


class LuaFehler(ValueError):
    def __init__(self, text, quelle, pos):
        zeile = quelle.count("\n", 0, pos) + 1
        spalte = pos - (quelle.rfind("\n", 0, pos) + 1) + 1
        super().__init__("%s (Zeile %d, Spalte %d)" % (text, zeile, spalte))
        self.pos = pos
        self.zeile = zeile


_LEER = re.compile(r"(?:[ \t\r\n,;]+|--\[\[.*?\]\]|--[^\n]*)*", re.S)
_ZAHL = re.compile(r"-?(?:0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
_SONDER = re.compile(r"-?1\.#(?:INF|IND|QNAN|SNAN)\d*|-?inf\b|-?nan(?:\(ind\))?", re.I)
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_TEXT_ENDE = re.compile(r'["\\\n]')
_TEXT_ENDE_EINFACH = re.compile(r"['\\\n]")
_MASKE = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "\\": "\\", '"': '"', "'": "'", "\n": "\n"}
_WORT = {"true": True, "false": False, "nil": None}


class _Leser:
    def __init__(self, text):
        self.s = text
        self.pos = 0

    def fehler(self, text, pos=None):
        return LuaFehler(text, self.s, self.pos if pos is None else pos)

    def leer(self):
        self.pos = _LEER.match(self.s, self.pos).end()

    def zeichenkette(self):
        s = self.s
        anf = s[self.pos]
        ende = _TEXT_ENDE if anf == '"' else _TEXT_ENDE_EINFACH
        start = self.pos
        i = self.pos + 1
        teile = []
        while True:
            m = ende.search(s, i)
            if m is None:
                raise self.fehler("Zeichenkette ohne Ende", start)
            j = m.start()
            teile.append(s[i:j])
            c = s[j]
            if c == anf:
                self.pos = j + 1
                return "".join(teile)
            if c == "\n":
                raise self.fehler("Zeilenumbruch in einer Zeichenkette", j)
            # Maskierung
            if j + 1 >= len(s):
                raise self.fehler("Zeichenkette ohne Ende", start)
            n = s[j + 1]
            if n.isdigit():
                k = j + 1
                while k < len(s) and k < j + 4 and s[k].isdigit():
                    k += 1
                wert = int(s[j + 1:k])
                if wert > 255:
                    raise self.fehler("Maskierung ausserhalb von 0 bis 255", j)
                teile.append(chr(wert))
                i = k
            else:
                teile.append(_MASKE.get(n, n))
                i = j + 2

    def wert(self):
        self.leer()
        s = self.s
        if self.pos >= len(s):
            raise self.fehler("Wert erwartet, Datei zu Ende")
        c = s[self.pos]
        if c == "{":
            return self.tabelle()
        if c == '"' or c == "'":
            return self.zeichenkette()
        m = _SONDER.match(s, self.pos)
        if m:
            # So schreibt Windows unendliche und ungueltige Zahlen in die Datei.
            self.pos = m.end()
            t = m.group(0).lower()
            if "inf" in t:
                return float("-inf") if t.startswith("-") else float("inf")
            return float("nan")
        m = _ZAHL.match(s, self.pos)
        if m:
            self.pos = m.end()
            t = m.group(0)
            if t.lower().startswith(("0x", "-0x")):
                return int(t, 16)
            return float(t) if any(z in t for z in ".eE") else int(t)
        m = _NAME.match(s, self.pos)
        if m and m.group(0) in _WORT:
            self.pos = m.end()
            return _WORT[m.group(0)]
        raise self.fehler("unerwartetes Zeichen %r" % c)

    def tabelle(self):
        s = self.s
        start = self.pos
        self.pos += 1
        d = {}
        n = 1
        while True:
            self.leer()
            if self.pos >= len(s):
                raise self.fehler("Tabelle ohne Ende", start)
            c = s[self.pos]
            if c == "}":
                self.pos += 1
                return d
            if c == "[":
                self.pos += 1
                k = self.wert()
                self.leer()
                if s[self.pos:self.pos + 1] != "]":
                    raise self.fehler("] erwartet")
                self.pos += 1
                self.leer()
                if s[self.pos:self.pos + 1] != "=":
                    raise self.fehler("= erwartet")
                self.pos += 1
                d[k] = self.wert()
                continue
            m = _NAME.match(s, self.pos)
            if m and m.group(0) not in _WORT:
                nach = _LEER.match(s, m.end()).end()
                if s[nach:nach + 1] == "=" and s[nach:nach + 2] != "==":
                    self.pos = nach + 1
                    d[m.group(0)] = self.wert()
                    continue
            d[n] = self.wert()
            n += 1


def lies_globale(text):
    """Liest alle Zuweisungen NAME = <Wert> auf oberster Ebene. Gibt ein dict Name -> Wert zurueck."""
    leser = _Leser(text)
    aus = {}
    while True:
        leser.leer()
        if leser.pos >= len(text):
            return aus
        m = _NAME.match(text, leser.pos)
        if not m:
            raise leser.fehler("Name einer Variablen erwartet")
        leser.pos = m.end()
        leser.leer()
        if text[leser.pos:leser.pos + 1] != "=":
            raise leser.fehler("= erwartet nach %s" % m.group(0))
        leser.pos += 1
        aus[m.group(0)] = leser.wert()


def lies_datei_bytes(daten):
    """Liest die Bytes einer SavedVariables-Datei. Ungueltige Bytefolgen bleiben erhalten (surrogateescape)."""
    text = daten.decode("utf-8", errors="surrogateescape")
    if text.startswith("﻿"):
        text = text[1:]
    return lies_globale(text)


def als_bytes(text):
    """Macht aus einer gelesenen Zeichenkette wieder die Bytes der Datei."""
    return text.encode("utf-8", errors="surrogateescape")
