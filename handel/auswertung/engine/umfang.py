"""Umfang der Wirtschaftsengine im Rollout (doku\\Wirtschaftsengine-Rollout-2026-12-01.md): welche Einheiten ein Lauf rechnet und
welche geltenden Entscheidungen fuer welche Items zustaendig sind. Nur lesen und rechnen.

Einheiten eines Laufs (Rolle in Klammern):
  einheit  die eingetragenen aus [engine] einheiten (wie im MVP; sie entscheiden ueber alle ihre Items)
  lager    jedes Item im Bestand aller Charaktere (Taschen, Bank, Post, auch Twinks; ohne laufende Auktionen), ohne Gebundenes
           (bestand.gebunden, item.is_bop) und Questgegenstaende. Ohne jeden Preis (kein AH-Preis, kein Haendlerpreis) faellt es
           weg: Dort bleibt die alte Lagerregel (Fallback).
  kette    jedes Rezept, das ein eigener Charakter kann (rezept_kann + Bruecke), mit Preis fuer das Produkt: Zutaten nehmen
           (eigene) oder ueber das Orderbuch kaufen, herstellen, verkaufen; Absatz begrenzt die Menge.
  wette    Marktchancen ausserhalb des Bestands: Items mit Orderbuch, genug Absatz und Abstand zwischen heutigem Preis und
           Marktwert (Vorauswahl hoechstens [engine] wette_kandidaten); die Engine rechnet Kauf, Halten und Absatz bis zum Horizont.

Zustaendigkeit (zustaendig): Ein Item hat hoechstens eine Entscheidung, die fuer es spricht.
  1. eingetragene Einheiten zuerst; 2. eine Kette, die eigenen Rohstoff verarbeiten und verkaufen will (sicher oder unsicher;
  bei mehreren die mit dem groessten Vorteil); 3. die Einheit des Items selbst. Ketten, die nicht verarbeiten oder zukaufen,
  sprechen fuer nichts. Wetten (Wirkung kaufen_jetzt) zaehlen nur, wenn sie zu den besten [engine] wetten nach erwartetem
  Gewinn je Gold gehoeren und zusammen in den Topf Handel passen (seit S20/S21: das Verfuegbare, Gold aller Charaktere minus
  eiserne Reserve); unsichere zaehlen dabei halb.
"""

import hashlib
import json

from .. import bestandswahl

ROLLEN = ("einheit", "kette", "lager", "wette")
QUEST_KLASSE = 12


class Kontext:
    """Was alle Einheiten eines Laufs teilen: Preisdatei (lager.Markt), oeffentlicher Markt, Bestand, Listen, Festlegungen, Gold,
    Preisbilder je Item. Ein Kontext gilt fuer einen Zeitpunkt (jetzt, bis)."""

    def __init__(self, con, konfig, jetzt, bis=None, ke=None):
        from . import einstellungen
        self.con, self.konfig, self.jetzt, self.bis = con, konfig, jetzt, bis
        self.ke = ke or einstellungen(konfig)
        self._c = {}
        self.pb = {}
        self._werte = {}

    def vorladen(self, items):
        """Marktwerte vieler Items in einer Massenabfrage (lager.Markt.viele) statt je Item; ohne TSM laedt die Marktquelle sonst je
        Item Verlauf und Scans nach."""
        neu = [i for i in dict.fromkeys(items) if i not in self._werte]
        if neu and hasattr(self.tsm, "viele"):
            self._werte.update(self.tsm.viele(neu))

    def werte(self, item):
        """{groesse: marktquelle.Wert} eines Items (aus vorladen oder einzeln)."""
        if item not in self._werte:
            from . import preise
            self._werte[item] = preise._werte(self.tsm, item)
        return self._werte[item]

    def _einmal(self, name, f):
        if name not in self._c:
            self._c[name] = f()
        return self._c[name]

    @property
    def tsm(self):
        from .. import lager
        return self._einmal("tsm", lambda: lager.Markt(self.con, self.konfig, bis=self.bis))

    @property
    def m(self):
        from .. import marktdaten
        return self._einmal("m", lambda: marktdaten.markt(self.con, self.konfig))

    def uebersicht(self):
        """marktdaten.uebersicht zum juengsten Stand (nur live; im Rueckblick leer)."""
        from .. import marktdaten

        def f():
            if self.bis is not None or self.m is None:
                return {}
            try:
                return marktdaten.uebersicht(self.con, self.m)
            except Exception:
                return {}
        return self._einmal("uebersicht", f)

    def bestand_alle(self):
        """{item: dict(menge, orte, aufnahmen)} aller Charaktere zum Wissensstand (wie fall.bestand, fuer alle Items)."""
        def f():
            grenze = self.bis if self.bis is not None else 1 << 62
            aus = {}
            for z in self.con.execute("SELECT b.item, b.menge, b.ort, a.charakter, a.id FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
                                      "WHERE a.id IN " + bestandswahl.id_liste(self.con, grenze) + " "
                                      "AND COALESCE(b.gebunden,0)=0 AND b.ort<>'auktion'"):
                d = aus.setdefault(z["item"], dict(menge=0, orte={}, aufnahmen=[]))
                d["menge"] += z["menge"]
                k = (z["charakter"], z["ort"])
                d["orte"][k] = d["orte"].get(k, 0) + z["menge"]
                if z["id"] not in d["aufnahmen"]:
                    d["aufnahmen"].append(z["id"])
            return aus
        return self._einmal("bestand", f)

    def bestand(self, items):
        alle = self.bestand_alle()
        return {i: alle.get(i) or dict(menge=0, orte={}, aufnahmen=[]) for i in items}

    def mindest(self):
        from .. import listen

        def f():
            try:
                return listen.mindestmengen(self.con, self.konfig, self.jetzt), None
            except Exception:
                return {}, "Listen nicht lesbar: kein Bedarf angenommen"
        return self._einmal("mindest", f)

    def fest(self):
        from .. import lager
        return self._einmal("fest", lambda: lager.festlegungen(self.con) if self.bis is None else {})

    def unterwegs(self):
        from .. import kaufbelege

        def f():
            if self.bis is not None:
                return {}
            try:
                return kaufbelege.unterwegs(self.con, self.jetzt)
            except Exception:
                return {}
        return self._einmal("unterwegs", f)

    def gold(self):
        from . import fall
        return self._einmal("gold", lambda: fall.gold(self.con, self.bis))

    def eigene_rezepte(self):
        """{produkt: dict(zauber, ausbeute, zutaten[(item, menge)], name)}: Rezepte, die ein eigener Charakter kann (eine Stufe tiefer, ziele.TIEFE)."""
        def f():
            aus = {}
            try:
                for r in self.con.execute("SELECT r.zauber, r.produkt, r.ausbeute, r.name FROM rezept r WHERE r.zauber IN (SELECT zauber FROM rezept_kann) "
                                          "AND r.produkt IS NOT NULL ORDER BY r.zauber"):
                    if r["produkt"] in aus:
                        continue
                    z = [(x["item"], x["menge"]) for x in self.con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (r["zauber"],))]
                    if z:
                        aus[r["produkt"]] = dict(zauber=r["zauber"], ausbeute=r["ausbeute"] or 1, zutaten=z, name=r["name"])
            except Exception:
                return {}
            return aus
        return self._einmal("eigene_rezepte", f)

    def preisbild(self, item, tage):
        from . import preise
        k = (item, round(tage * 24))
        if k not in self.pb:
            self.pb[k] = preise.preisbild(self.con, self.konfig, item, self.jetzt, self.bis, self.tsm, self.m, horizont_tage=tage, werte=self.werte(item))
        return self.pb[k]

    def hat_preis(self, item):
        """Gibt es irgendeinen Preis (AH oder Haendler)? Ohne bleibt die alte Lagerregel."""
        t = self.tsm.zeile(item)
        if t["H"] or t.get("min") or t.get("N"):
            return True
        n = _id(item)
        u = self.uebersicht().get(n) if n else None
        if u and (u.get("min") or u.get("mv")):
            return True
        if n is None or self.m is None:
            return False
        z = self.con.execute("SELECT 1 FROM oeff_kennzahl WHERE markt_id=? AND item_id=? LIMIT 1", (self.m["id"], n)).fetchone()
        return z is not None

    def marker(self):
        """Was sich aendern muss, damit ein Lauf ueberhaupt etwas Neues sehen kann (fuer den Schnellweg in lauf)."""
        def f():
            teile = []
            for sql in ("SELECT COALESCE(MAX(quellzeit),0) FROM oeff_stand", "SELECT COALESCE(MAX(id),0) FROM oeff_buch",
                        "SELECT COUNT(*), MAX(zeit) FROM oeff_preis", "SELECT COUNT(*), MAX(zeit) FROM oeff_kennzahl",
                        "SELECT COALESCE(MAX(id),0) FROM bestand_aufnahme", "SELECT COALESCE(MAX(id),0) FROM stand",
                        "SELECT COALESCE(MAX(id),0) FROM kauf_beleg", "SELECT COUNT(*) FROM rezept_kann"):
                try:
                    teile.append(tuple(self.con.execute(sql).fetchone()))
                except Exception:
                    teile.append(None)
            g, _ = self.gold()
            teile.append((g or 0) // 10000)
            teile.append(sorted((k, str(v)) for k, v in self.fest().items()))
            teile.append(sorted((k, str(v)) for k, v in self.mindest()[0].items()))
            teile.append({k: self.ke[k] for k in sorted(self.ke) if k != "einheiten"})
            return hashlib.sha256(json.dumps(teile, sort_keys=True, default=str).encode("utf8")).hexdigest()
        return self._einmal("marker", f)


def _id(schluessel):
    try:
        return int(schluessel[2:].split("::")[0])
    except (TypeError, ValueError):
        return None


def item_einheit(k, item, rolle):
    from . import fall
    return dict(kennung=item, art="item", name=fall._name(k.con, item), item=item, zutaten=[], rolle=rolle)


def lager_einheiten(k):
    """Je Item im Bestand eine Einheit (Rolle lager), ohne Gebundenes, Questgegenstaende und Items ohne jeden Preis."""
    aus = []
    k.vorladen([i for i in sorted(k.bestand_alle()) if i.startswith("i:")])
    for item in sorted(k.bestand_alle()):
        if not item.startswith("i:"):
            continue
        t = k.tsm.zeile(item)
        if t.get("bop") or t.get("klasse") == QUEST_KLASSE or not k.hat_preis(item):
            continue
        aus.append(dict(kennung=item, art="item", name=t["name"] if t["name"] != item else item_einheit(k, item, "lager")["name"], item=item, zutaten=[],
                        rolle="lager"))
    return aus


def ketten_einheiten(k):
    """Je Rezept, das ein eigener Charakter kann, eine Kette (Rolle kette), wenn das Produkt einen Preis hat."""
    from . import fall
    aus = []
    try:
        zauber = [z[0] for z in k.con.execute("SELECT DISTINCT zauber FROM rezept_kann ORDER BY zauber")]
    except Exception:
        return []
    einheiten = [fall.einheit(k.con, "r:%d" % n) for n in zauber]
    k.vorladen([i for e in einheiten if e is not None and e["art"] == "kette" for i in items_der(e)])
    for e in einheiten:
        if e is None or e["art"] != "kette" or not k.hat_preis(e["produkt"]):
            continue
        t = k.tsm.zeile(e["produkt"])
        if t.get("bop"):
            continue                                  # das Produkt ist gebunden: nichts zu verkaufen
        e["rolle"] = "kette"
        aus.append(e)
    return aus


def wette_kandidaten(k, ausser=()):
    """Vorauswahl fuer Wetten (Rolle wette) aus dem juengsten Marktstand: Orderbuch vorhanden (Daten ok moeglich), Absatz mindestens
    [engine] wette_min_absatz je Tag, mindestens 5 Auktionen und 7 Tage Kennzahlen, keine Waffe/Ruestung mit Varianten, Markt nicht
    im Fall; erwarteter Abstand (Verkaufsziel nach Provision minus Kaufpreis) positiv. Sortiert nach Abstand x Absatz bis zum
    Horizont, hoechstens [engine] wette_kandidaten. Gibt [item] zurueck."""
    from .. import marktdaten
    u = k.uebersicht()
    if not u or k.m is None:
        return []
    try:
        mit_buch = {z[0] for z in k.con.execute("SELECT DISTINCT item_id FROM oeff_buch WHERE markt_id=?", (k.m["id"],))}
    except Exception:
        mit_buch = set()
    ke = k.ke
    tage = float(ke["horizont_tage"])
    min_absatz = float(ke.get("wette_min_absatz", 3.0))
    liste = []
    for d in u.values():
        item = "i:%d" % d["item_id"]
        if item in ausser or d["item_id"] not in mit_buch or not d["min"] or not d["menge"]:
            continue
        if (d["vpt"] or 0) < min_absatz or (d["auktionen"] or 0) < marktdaten.MIN_AUKTIONEN or (d["tage"] or 0) < 7:
            continue
        if marktdaten._varianten(d) or (d["trend"] or 0) <= marktdaten.FAELLT or (d["qualitaet"] == 0):
            continue
        ziel = min(x for x in (d["mv"], d["hv"], d["median"]) if x) if any((d["mv"], d["hv"], d["median"])) else None
        kauf = d["p10"] or d["min"]
        if ziel is None or not kauf:
            continue
        stueck = int(ziel * 0.95) - kauf
        if d["H"] and d["H"] > kauf:
            stueck = max(stueck, d["H"] - kauf)
        if stueck <= 0 or stueck < kauf * 0.05:
            continue
        absatz = min(d["vpt"] * float(ke["anteil_absatz"]) * tage, (d["menge"] or 0) * 0.5)
        liste.append((stueck * max(1.0, absatz), item))
    liste.sort(reverse=True)
    return [i for _, i in liste[:int(ke.get("wette_kandidaten", 40))]]


def offene_wetten(con):
    """Einheiten, deren juengste Live-Entscheidung eine Wette ist (Rolle wette): Sie werden im naechsten Lauf neu gerechnet, auch
    wenn sie nicht mehr in der Vorauswahl stehen (dann faellt die Wette mit einer neuen Entscheidung weg)."""
    try:
        return [z[0] for z in con.execute("SELECT e.einheit FROM entscheidung e JOIN (SELECT einheit, MAX(id) id FROM entscheidung WHERE bis IS NULL "
                                          "GROUP BY einheit) l ON l.id=e.id WHERE e.gewaehlt LIKE '%\"rolle\": \"wette\"%'")]
    except Exception:
        return []


def universum(k, eingetragen):
    """Alle Einheiten eines Laufs (Modulkopf), eingetragene zuerst. Jede Einheit traegt rolle. Doppelte Kennungen fallen weg."""
    aus, schon = [], set()

    def nimm(e):
        if e and e["kennung"] not in schon:
            schon.add(e["kennung"])
            aus.append(e)
    for e in eingetragen:
        e = dict(e)
        e.setdefault("rolle", "einheit")
        nimm(e)
    if k.ke.get("umfang", "alles") != "alles":
        return aus
    for e in ketten_einheiten(k):
        nimm(e)
    for e in lager_einheiten(k):
        nimm(e)
    if k.bis is None:
        bestand = set(k.bestand_alle())
        for item in wette_kandidaten(k, ausser=bestand | schon):
            nimm(item_einheit(k, item, "wette"))
        for item in offene_wetten(k.con):
            if item.startswith("i:") and item not in bestand:
                nimm(item_einheit(k, item, "wette"))
    k.vorladen([i for e in aus for i in items_der(e)])          # Marktwerte aller Items des Laufs in einer Massenabfrage
    return aus


# ---------------------------------------------------------------------------
# Zustaendigkeit der geltenden Entscheidungen
# ---------------------------------------------------------------------------

AKTIV = ("sicher", "unsicher")
NUR_EINGETRAGEN = ("behalten", "kaufen_fertig")          # Bedarf decken: bei Auto-Einheiten bleibt das bei Versorgung und Listen


def items_der(e):
    if e.get("art") == "kette":
        return [e["produkt"]] + [z for z, _ in e["zutaten"]]
    return [e["item"]]


def wette_zahlen(d):
    """Erwarteter Gewinn, Einsatz und hoechster Verlust einer Entscheidung mit Wirkung kaufen_jetzt (aus gewaehlt bzw. dem Mix)."""
    g = d.get("gewaehlt") or {}
    return dict(gewinn=int(g.get("gewinn") or d.get("gegen_halten") or 0), einsatz=int(g.get("einsatz") or 0), max_verlust=int(g.get("max_verlust") or 0))


def zustaendig(entscheidungen, eingetragen, bestand, ke, topf, nach_datenstand=False):
    """Waehlt aus den geltenden Entscheidungen ({einheit: d}, d mit einheit_def und rolle) die zustaendigen (Modulkopf).
    Setzt je d: items_zustaendig, mix (gefiltert; der volle Mix bleibt in mix_voll), wette (dict oder None), risiko (Wort).
    Gibt {einheit: d} nur mit Entscheidungen zurueck, die fuer etwas sprechen.
    nach_datenstand (nur ohne TSM oder mit [markt] ergaenzen): Die Wetten werden mit datenstand.sortiere gereiht; eine Wette mit
    eingeschraenkten Daten rueckt nicht ueber eine gleichwertige (hoechstens 10 % weniger Gewinn je Gold) mit vollen Daten.
    topf: was die Wetten zusammen einsetzen duerfen, in Kupfer. Seit S20/S21 ist das das Verfuegbare (reserve.verfuegbar_kupfer:
    Gold aller Charaktere minus eiserne Reserve), kein festes Handelsbudget mehr; None = ohne Deckel."""
    besitz = {}
    for kenn, d in entscheidungen.items():
        if d["rolle"] == "einheit":
            for i in items_der(d["einheit_def"]):
                besitz.setdefault(i, kenn)
    # Wetten: die besten nach Gewinn je Gold (unsicher halb), zusammen hoechstens der Topf Handel
    wetten = []
    for kenn, d in entscheidungen.items():
        if d.get("wirkung") == "kaufen_jetzt" and d.get("urteil") in AKTIV and d["rolle"] != "einheit":
            w = wette_zahlen(d)
            if w["einsatz"] <= 0 or w["gewinn"] <= 0:
                continue
            wetten.append(((w["gewinn"] / w["einsatz"]) * (0.5 if d["urteil"] == "unsicher" else 1.0), kenn, w))
    wetten.sort(key=lambda x: (-x[0], x[1]))
    if nach_datenstand:
        from .. import datenstand
        wetten = datenstand.sortiere(wetten, lambda x: x[0], lambda x: entscheidungen[x[1]].get("datenstand") or datenstand.EINGESCHRAENKT)
    gewaehlte, summe, gekauft = {}, 0, set()
    for score, kenn, w in wetten:
        if len(gewaehlte) >= int(ke.get("wetten", 10)) or (topf is not None and summe + w["einsatz"] > topf):
            continue
        # Je Zukaufgut nur eine Wette: zwei Wetten auf dasselbe Orderbuch rechneten beide mit den billigsten Stufen
        kauf = {t["item"] for t in entscheidungen[kenn].get("mix") or [] if t["teil"] == "kaufen_jetzt"}
        if kauf & gekauft:
            continue
        gekauft |= kauf
        gewaehlte[kenn] = w
        summe += w["einsatz"]
    # Ketten, die eigenen Rohstoff verarbeiten: der groesste Vorteil gewinnt den Rohstoff
    # Zuerst die Ketten, die eigenen Rohstoff verarbeiten wollen; eine Wette bekommt eigenen Rohstoff nur, wenn ihn keine von ihnen
    # will (Rollout 1.12.2026: die Wette Dense Sharpening Stone rechnete die Dense Stone mit, die Dense Weightstone braucht).
    anspruch = {}
    for runde in ("verarbeiten", "wette"):
        neu = {}
        for kenn, d in entscheidungen.items():
            if d["rolle"] != "kette" or d.get("urteil") not in AKTIV:
                continue
            if (d.get("wirkung") == "verarbeiten_verkaufen") if runde == "verarbeiten" else (kenn in gewaehlte and d.get("wirkung") != "verarbeiten_verkaufen"):
                for t in d.get("mix") or []:
                    if t["teil"].startswith("verarbeiten") and t.get("zutat") and t["zutat"] not in anspruch:
                        alt = neu.get(t["zutat"])
                        if alt is None or (d.get("vorteil") or 0) > alt[0]:
                            neu[t["zutat"]] = ((d.get("vorteil") or 0), kenn)
        anspruch.update(neu)
    for i, (_, kenn) in anspruch.items():
        besitz.setdefault(i, kenn)
    for kenn, d in entscheidungen.items():
        if d["rolle"] in ("lager", "wette"):
            i = d["einheit_def"]["item"]
            if d["rolle"] == "lager" and i not in bestand:
                continue
            if d["rolle"] == "wette" and kenn not in gewaehlte:
                continue
            besitz.setdefault(i, kenn)
    aus = {}
    for kenn, d in entscheidungen.items():
        eigen = sorted(i for i, k in besitz.items() if k == kenn)
        wette = gewaehlte.get(kenn)
        if d["rolle"] == "kette":
            aktiv = wette is not None or (d.get("wirkung") == "verarbeiten_verkaufen" and d.get("urteil") in AKTIV and
                                          any(k == kenn for i, k in besitz.items()))
            if not aktiv:
                continue
        elif not eigen and not wette:
            continue
        mix = []
        for t in d.get("mix") or []:
            teil = t["teil"]
            if d["rolle"] != "einheit" and teil in NUR_EINGETRAGEN:
                continue
            if teil in ("kaufen_jetzt",) and wette is None and d["rolle"] != "einheit":
                continue
            if teil == "kaufen_zutat" and t.get("fuer_zukauf") and wette is None and d["rolle"] != "einheit":
                continue
            if d["rolle"] != "einheit" and t.get("zutat") and teil.startswith("verarbeiten") and besitz.get(t["zutat"]) != kenn:
                continue                                  # der eigene Rohstoff gehoert einer anderen Entscheidung
            if teil == "kaufen_zutat" and not t.get("fuer_zukauf") and d["rolle"] != "einheit" and \
                    not any(x["teil"].startswith("verarbeiten") and besitz.get(x.get("zutat")) == kenn for x in d.get("mix") or []):
                continue                                  # Zutat fuer eine Verarbeitung, die hier nicht gilt
            if teil in ("verarbeiten_verkaufen", "verarbeiten_behalten", "kaufen_jetzt", "kaufen_zutat") or t["item"] in eigen or d["rolle"] == "einheit":
                mix.append(t)
        d = dict(d)
        d["mix_voll"], d["mix"] = d.get("mix"), mix
        d["items_zustaendig"] = eigen if d["rolle"] != "einheit" else items_der(d["einheit_def"])
        d["wette"] = wette
        d["risiko"] = risiko_wort(d)
        aus[kenn] = d
    return aus


def risiko_wort(d):
    """Kurzes Wort fuer die Anzeige: sicher, unsicher, Wette, Wette (unsicher), egal, gleichwertig, Daten dünn."""
    u = d.get("urteil")
    if d.get("wette"):
        return "Wette (unsicher)" if u == "unsicher" else "Wette"
    return {"sicher": "sicher", "unsicher": "unsicher", "nichts": "egal", "gleichwertig": "gleichwertig", "unklar": "Daten dünn"}.get(u, u or "")
