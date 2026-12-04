"""Eiserne Reserve (S21) und das verfuegbare Gold (S20), doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6l mit der
Klarstellung von Rob und den Entscheidungen O10, O11.

  Reserve     [budget] eiserne_reserve_kupfer: Gold aller Charaktere zusammen, unter das keine Kaufempfehlung fuehrt; 0 = keine.
              (Alter Name freie_reserve_kupfer: konfig.py traegt den Wert in beide Schluessel ein.)
  Verfuegbar  Gold aller Charaktere minus Reserve, nie unter 0. Es gibt kein allgemeines Handelsbudget mehr; das ersetzt
              [investition] budget_kupfer als Deckel. Ohne bekannten Goldstand ist nichts verfuegbar (0).
  Zuteilen    eine Rechnung ueber alle Kaeufe: listen.budget (nach Rang, jeder Topf nur, was die Toepfe davor nicht brauchen); der
              Rest bleibt sichtbar mit dem Grund "Kauf würde eiserne Reserve anbrechen" (grund). zurueck_je_item liest den Stand je
              Item daraus (Versorgung › Einkauf). Gilt auch fuer die Versorgung und den Raidvorrat (O10). Grenzen je Order und
              "keine Kaufzeile ohne Preisgrenze" bleiben, wo sie sind.

Schnittstelle fuer andere Module (Berufsvorlagen, Engine, Kaufliste): reserve_kupfer(einstellungen) -> int und
verfuegbar_kupfer(con, einstellungen) -> int. Hier wird nur gelesen und gerechnet.
"""

from .. import sprache

GRUND_DE = "Kauf würde eiserne Reserve anbrechen"
GRUND_EN = "Purchase would break into the iron reserve"


def _werte(einstellungen):
    """Die Werte einer Konfig oder ein dict wie konfig.werte."""
    return getattr(einstellungen, "werte", einstellungen) or {}


def reserve_kupfer(einstellungen):
    """Die eiserne Reserve in Kupfer (0 = keine). Liest [budget] eiserne_reserve_kupfer, sonst den alten Namen freie_reserve_kupfer."""
    b = _werte(einstellungen).get("budget") or {}
    w = b.get("eiserne_reserve_kupfer")
    if w is None:
        w = b.get("freie_reserve_kupfer")
    try:
        return max(0, int(w or 0))
    except (TypeError, ValueError):
        return 0


def gold_kupfer(con):
    """Gold aller Charaktere in Kupfer (juengster genauer Stand je Charakter, besuch.gold_je_charakter), None ohne Goldstand."""
    from . import besuch
    try:
        je = besuch.gold_je_charakter(con)
    except Exception:
        return None
    if not je:
        return None
    return int(sum(k for k, _ in je.values()))


def verfuegbar_aus(gold, reserve):
    """Gold minus Reserve, mindestens 0; ohne Gold (None) 0."""
    if gold is None:
        return 0
    return max(0, int(gold) - max(0, int(reserve or 0)))


def verfuegbar_kupfer(con, einstellungen):
    """Was fuer Kaeufe da ist: Gold aller Charaktere minus eiserne Reserve, mindestens 0 (ohne bekannten Goldstand 0)."""
    return verfuegbar_aus(gold_kupfer(con), reserve_kupfer(einstellungen))


def lage(con, einstellungen):
    """dict(gold, reserve, verfuegbar) fuer Anzeigen; gold None, wenn kein Goldstand bekannt ist."""
    g = gold_kupfer(con)
    r = reserve_kupfer(einstellungen)
    return dict(gold=g, reserve=r, verfuegbar=verfuegbar_aus(g, r))


def grund(fehlt=None, rang=None, reserve=None):
    """Der Grund einer zurueckgestellten Kaufzeile in der geltenden Sprache (handel\\sprache.py). Mit Reserve 0 heisst er ehrlich
    "Gold reicht nicht", denn dann bricht der Kauf keine Reserve an. fehlt/rang: optional in Klammern."""
    from handel import geld
    if reserve is not None and int(reserve or 0) <= 0:
        text = sprache.t("Gold reicht nicht", "Not enough gold")
    else:
        text = sprache.t(GRUND_DE, GRUND_EN)
    teile = []
    if rang is not None:
        teile.append(sprache.t("Rang %d", "rank %d") % int(rang))
    if fehlt:
        teile.append(sprache.t("fehlt %s", "%s missing") % geld.text(int(fehlt)))
    return text + (" (%s)" % ", ".join(teile) if teile else "")


def zurueck_je_item(liste):
    """Der Stand je Item aus der EINEN Rechnung ueber alle Kaeufe (empfehlungen.liste -> listen.budget): {item: dict(kennung, rang,
    fehlt, grund)} fuer die Kaufzeilen, die zurueckgestellt sind (die eiserne Reserve anbrechen wuerden). Fuer Versorgung › Einkauf
    und alles, was Posten ueber das Item zuordnet. liste: dict mit empfehlungen und budget; sonst {}."""
    if not isinstance(liste, dict):
        return {}
    b = liste.get("budget") if isinstance(liste.get("budget"), dict) else {}
    zurueck = {z.get("kennung"): z for z in b.get("zurueckgestellt") or () if isinstance(z, dict)}
    aus = {}
    for r in liste.get("empfehlungen") or ():
        if isinstance(r, dict) and r.get("kennung") in zurueck and r.get("item") and r["item"] not in aus:
            fehlt = zurueck[r["kennung"]].get("fehlt") or 0
            aus[r["item"]] = dict(kennung=r["kennung"], rang=r.get("rang"), fehlt=fehlt,
                                  grund=grund(fehlt, r.get("rang"), b.get("reserve")))
    return aus

