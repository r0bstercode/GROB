"""Die letzten Aenderungen in einfacher Sprache (S6): gepflegt von Hand, nicht aus git log. Die Uebersicht zeigt sie beim Klick auf
die Version (Seite /aenderungen).

Je Eintrag: (Fassung des Addons, Datum, [Saetze]). Der neueste Eintrag steht oben. Fassung None heisst: gebaut, aber noch ohne
eigene Nummer (die vergibt erst das Hochzaehlen der Addon-Version). Gepflegt werden die letzten HOECHSTENS Fassungen; aeltere
fallen unten weg.
"""

HOECHSTENS = 8

AENDERUNGEN = (
    ("0.38.0", "04.12.2026", (
        "Im Spiel neu: Analysen › Erfolgsquote, mit denselben Zahlen wie auf der Seite.",
        "Wer in der Einrichtung „Ordnung“ wählt, sieht auf der Seite den Handelsteil nicht mehr (Kaufen, Herstellen, Chancen, Markt-Radar, Erfolgsquote). Abgeschaltet ist nichts; die Wahl lässt sich jederzeit ändern.",
        "„Einrichtung“ steht jetzt im Menü unter System.",
        "Spezialisierungen (Schmiedekunst, Lederverarbeitung, Ingenieurskunst): Welche Rezepte eine verlangen, kommt jetzt aus den Spieldaten; das Addon merkt sich, welche Spezialisierung jeder Charakter hat.",
    )),
    ("0.37.0", "04.12.2026", (
        "Seite Einrichtung: Knopf „Addon installieren / aktualisieren“ (zeigt vorher, was kopiert würde) und „Jetzt nach neuer Fassung suchen“. Beides auch ohne Konsole; das Symbol im Infobereich hat die Punkte ebenfalls.",
        "Neu: Analysen › Erfolgsquote. Je Art von Empfehlung steht dort, wie oft sie sich als richtig erwiesen hat; unter fünf abgeschlossenen Fällen „zu wenig Fälle“. Nur Anzeige, die Empfehlungen ändern sich dadurch nicht.",
        "Für Beruf leveln einkaufen: Rezepte einer Spezialisierung nur mit der Spezialisierung; Rezepte aus dem AH immer mit Hinweis und Preis; im Spiel ist der Hinweis auf die Rangkosten immer zu sehen.",
        "Hinweise im installierten Programm nennen Startmenü, Setup und die Seite Einrichtung statt Befehlen für Entwickler.",
        "Einrichtung zeigt deine Wahl aus der Begrüßung („Ordnung“ oder „Ordnung und Handels-Empfehlungen“); sie hat noch keine Wirkung.",
    )),
    ("0.36.0", "04.12.2026", (
        "Für Beruf leveln einkaufen: Der Rückverkauf war viel zu hoch gerechnet. Rezepte mit Abklingzeit (Mooncloth, Transmutationen) zählen nicht mehr für den Weg, und am AH zählt nur ein Viertel dessen, was der Markt in einer Woche aufnimmt; der Rest zum Händlerpreis.",
        "Für Beruf leveln einkaufen: Ränge mit nötigem Skill und Level (vermutet nach den Classic-Regeln) und eine Warnung, wenn das Level des Charakters nicht reicht. Rangkosten beim Lehrer sind nicht eingerechnet.",
        "Zeitstrahl im Spiel: Zeitraum 7, 30 oder 90 Tage, Auswahl der Ereignisarten, Linie „Vermögen“ und feine senkrechte Linien unter den Marken. Die Titel sind im englischen Client englisch.",
        "Programm und Addon zeigen jetzt dieselbe Fassung. Kennt das Programm eine neuere Fassung, steht der Hinweis auch im Spiel oben in der Statuszeile; ein Klick zeigt die Adresse zum Kopieren.",
        "Setup: Beim Aktualisieren steht „Aktualisieren von … auf …“, und das Addon im Spiel wird gleich mit erneuert, wenn es schon installiert war.",
        "Weitere Texte sagen „Programm“ statt „Tool“. Neue Bedienungsanleitung (doku/Bedienung.md).",
    )),
    ("0.35.0", "04.12.2026", (
        "Neue Fassungen: Das Programm sieht einmal am Tag bei GitHub nach, ob es eine neuere Fassung gibt, und zeigt dann oben auf der Übersicht „Neue Fassung ist da – Herunterladen“. Es lädt und installiert nichts von selbst. Abschalten: [schalter] update_pruefung = false.",
        "Begrüßung im Spiel: Die letzte Seite zeigt jetzt die Adresse zum Herunterladen des Programms zum Kopieren.",
        "Profile im Spiel: Charakter, Klasse, Rolle, Vorlage, Tätigkeit und Dauer wählst du aus einer Aufklappliste statt durchzuschalten.",
        "Listen im Spiel: „+ Neue Liste“ und „Für einen Beruf einkaufen“ sind deutliche Knöpfe; alle Paare aus Charakter und Beruf stehen nebeneinander zur Wahl.",
    )),
    ("0.34.0", "04.12.2026", (
        "Neu im Spiel: Zeitstrahl unter Analysen mit Gold je Charakter, Lagerwert und Marken für Sammeltage, Dungeons, Drops, Käufe und Verkäufe.",
        "Listen im Spiel: „Für Beruf leveln einkaufen“ mit Vorschau von Kosten, Rückverkauf und Schritten. Das Programm legt die Liste an; Lehrerkosten sind nicht enthalten.",
        "Begrüßung für neue Spieler beim ersten Öffnen (vier kurze Seiten, jede überspringbar). Noch einmal ansehen mit /grob hallo.",
        "Markt: Knopf „Wowhead“ am Item zeigt die Adresse zum Kopieren; auf der Seite öffnet der Link den Browser.",
        "Seite: dieselben Symbole wie im Spiel, im Menü, an Münzen, Tätigkeiten, Aktionen und Zuständen.",
        "Installer GROB-Setup.exe: ein Doppelklick, ohne Administratorrechte, mit Startmenü-Eintrag und Deinstallation.",
        "Vom Programm erzeugte Notizen in Listen erscheinen im englischen Client englisch. „Programm“ statt „Tool“ in weiteren Texten.",
    )),
    ("0.33.0", "03.12.2026", (
        "Eiserne Reserve: Kein festes Handelsbudget mehr. Verfügbar ist alles Gold außer der Reserve; sie gilt auch für den Raidvorrat. Zeilen darüber sagen „Kauf würde eiserne Reserve anbrechen“.",
        "Handeln: Raid-Verbrauchsgüter heißen vor einem Raidtermin „Halten bis Raidstart“; ab dem Vorabend wieder „einstellen“. Mit „trotzdem jetzt einstellen“ je Item.",
        "Aktivitäten: Ein Erzvorkommen zerlegt keine Angelrunde mehr. Kurzrunden unter einer Minute sind ausgeblendet, außer mit wertvoller Beute; „alle anzeigen“ holt sie zurück.",
        "Übersicht: „Handelsgold frei“ ist weg. Radar-Einträge lassen sich ausblenden (im Spiel per Rechtsklick) und zurückholen; das Radar zeigt nur noch Handelsware.",
        "Listen: „Für Beruf leveln einkaufen“ mit Ziel-Skill oder Gold-Budget, Vorschau der Kosten und des Wegs.",
        "Neu: Zeitstrahl unter Analysen mit Gold je Charakter, Lagerwert und Marken für Sammeltage, Dungeons, große Drops, Käufe und Verkäufe.",
        "Erster Start: Einrichtung mit Erkennung von WoW und Addon und einem Knopf „Loslegen“. Neues, scharfes Programmsymbol.",
        "Statt „Companion“ heißt es überall „Programm“.",
    )),
    ("0.32.0", "03.12.2026", (
        "Im Spiel ist die Übersicht jetzt wie im Programm aufgebaut: sechs Kacheln, „Heute handeln“ als Tabelle, Diese Woche, Versorgung, Markt-Radar und Gold 7 Tage.",
        "Menü: jeder Bereich hat ein Symbol. Am AH zeigt das eingeklappte Menü nur zwei Symbole; ein Klick klappt es auf, nach der Auswahl klappt es wieder ein.",
        "Ein Symbolsatz für alles: Münzen, Berufe, Tätigkeiten, Instanzen, Menü, Aktionen und Zustände kommen im Programm und im Spiel aus einer Liste.",
        "Texte aus dem Programm kommen im englischen Spiel auf Englisch und überall im neuen Geldformat.",
        "Kaufliste: Was du selbst herstellen kannst, wird nur noch gekauft, wenn fertig kaufen billiger ist. Sonst stehen die fehlenden Zutaten dort und das Herstellen als Aufgabe.",
        "Runden bekommen die Zone, in der du wirklich geangelt, abgebaut oder Beute gemacht hast, nicht mehr den Startort. Auf der Seite Aktivitäten lässt sich die Zone von Hand korrigieren.",
        "Dübel-Counter im Kopf der Übersicht: ein Klick höchstens alle 7 Minuten, in der Gilde ist nur die Summe sichtbar.",
    )),
    ("0.31.0", "03.12.2026", (
        "Kleine Preisgraphen (14 Tage) an den Gegenständen, im Programm und im Spiel; auf der Itemseite ein großer Graph mit 14 oder 30 Tagen.",
        "Geld wird überall gleich geschrieben: ab 1 g ohne Kupfer, darunter genau. Preise, nach denen du am AH handelst, bleiben auf das Kupfer genau.",
        "Limit-Eingabe in Listen lehnt Mehrdeutiges ab (1.234 ohne g) und fragt nach der Einheit.",
        "Gleiche Farben im Programm und im Spiel: gedecktes Gold, Item-Qualitäten in den Farben des Spiels.",
        "Alte Seiten aus der Zeit vor dem Redesign sind entfernt; alte Adressen leiten weiter um.",
    )),
    ("0.30.0", "03.12.2026", (
        "Überall heißt es jetzt GROB, im Spiel, auf der Seite und in der Addon-Liste.",
        "GROB hat ein eigenes Programmfenster und öffnet nicht mehr im Browser. F5 lädt neu.",
        "Im Spiel hat die Übersicht denselben Kopf wie das Programm: Status, Versionen, Gold, Handelsgold, Lagerwert und den Graphen.",
        "Übersicht: oben steht in einer Zeile, ob der Sammler läuft und von wann die Preise sind.",
        "Übersicht: Programm- und Addon-Version stehen oben; ein Hinweis erscheint, wenn im Spielordner ein älteres Addon liegt.",
        "Übersicht: neue Kennzahl Lagerwert mit „davon frei“ und der Änderung seit gestern.",
        "Graph unten: Gold und Lagerwert als zwei Linien, mit Tagesstreifen, wählbar für 7, 14 oder 30 Tage.",
    )),
    ("0.29.0", "03.12.2026", (
        "Gilde im GROB-Fenster: Mit der Gilde wird nur geteilt, was du freigibst; Vorgabe ist alles aus.",
        "Teilen je Bereich: eigene Scanpreise, Rezepte, Bestand, Listen und Gold, jeweils einzeln.",
        "Runden und Rekorde der Gilde; der Beutewert kommt nur aus deinen eigenen Daten.",
    )),
    ("0.28.1", "02.12.2026", (
        "Daten fürs Spiel werden dreimal so schnell geschrieben (etwa 3,5 statt 10,5 Sekunden).",
        "Buffs werden einem Item nur noch mit Beleg zugeordnet, sonst steht dort „unklar“.",
        "Beim Essen zählen keine Benutzungen mehr, die gar nicht stattfanden.",
        "Käufe zählen nicht mehr doppelt, wenn mehrere Quellen denselben Kauf melden.",
    )),
    ("0.28.0", "02.12.2026", (
        "Das alte AH-Fenster ist weg. GROB ist jetzt das einzige Fenster.",
        "/rh öffnet GROB wie /grob; ein Klick auf das Symbol öffnet Am AH › Kaufen.",
        "/grob post schaltet, ob GROB sich am Briefkasten öffnet.",
    )),
    ("0.27.0", "02.12.2026", (
        "GROB übernimmt das Auktionshaus: Kaufen, Verkaufen und Meine Auktionen in einem Fenster.",
        "Eine Kaufliste mit Herkunft jedes Postens; Listen lassen sich im Spiel bearbeiten.",
        "Markt, Kalender und Produktion im GROB-Fenster.",
    )),
    ("0.26.4", "02.12.2026", (
        "Neue Bereiche im GROB-Fenster: Handeln, Listen und Analysen.",
        "Lager zeigt „Liegt lange“ und „Gebundenes Kapital“, Aktivitäten den Farm-Radar.",
    )),
    ("0.26.3", "02.12.2026", (
        "Lager, Versorgung und Aktivitäten im GROB-Fenster; die laufende Runde wird live gezählt.",
        "Versorgung: Beträge ab 10 Gold ohne Kupfer, besser lesbar.",
    )),
)


def letzte(n=HOECHSTENS):
    """Die neuesten n Eintraege als dicts: fassung (None = noch ohne Nummer), datum, punkte."""
    return [dict(fassung=f, datum=d, punkte=list(p)) for f, d, p in AENDERUNGEN[:n]]
