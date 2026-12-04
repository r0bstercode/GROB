# GROB

GROB ist ein Helfer für **World of Warcraft Forever**. Er besteht aus zwei Teilen:

- einem **Addon** im Spiel (Fenster mit `/grob`): Übersicht, Lager, Listen zum Einkaufen, Vorrat für Raids, Aktivitäten,
- einem **Programm für Windows**, das im Hintergrund läuft, rechnet und dem Addon die Daten liefert.

Das Setup installiert beides.

## Herunterladen

**[GROB-Setup.exe herunterladen](https://github.com/r0bstercode/GROB/releases/latest/download/GROB-Setup.exe)**

1. Datei herunterladen und doppelt anklicken. Administratorrechte braucht es nicht.
2. Windows zeigt bei einer neuen, nicht signierten Datei oft „Der Computer wurde durch Windows geschützt“.
   Dann auf **Weitere Informationen** und **Trotzdem ausführen** klicken.
3. Den Fragen folgen. Das Setup findet den Spielordner und kopiert das Addon hinein.
4. WoW starten. Lief WoW schon, einmal ganz schließen und neu starten.

Entfernen geht über „Apps“ in den Windows-Einstellungen. Dabei kannst du wählen, ob deine Daten bleiben.

## Neue Fassungen

Das Programm sieht einmal am Tag hier nach, ob es eine neuere Fassung gibt, und zeigt dann einen Hinweis mit dem Link.
Es lädt und installiert nichts von selbst. Wer das nicht will, schaltet es in den Einstellungen ab
(`[schalter] update_pruefung = false`).

## Stand

GROB ist eine frühe Testfassung für eine kleine Runde. Fehler sind zu erwarten.

## Quelltext

Der Quelltext liegt in diesem Repository:

- `handel` – das Programm für Windows (Python),
- `addon` – das Addon für das Spiel (Lua),
- `tests` – die Tests,
- `bau` – alles, um das Setup zu bauen.

Der Quelltext steht unter der MIT-Lizenz (siehe `LICENSE`).

Einige Tests werden übersprungen. Sie brauchen Testdaten aus dem Spiel und von fremden Diensten, und die sind hier nicht dabei.
Kommentare verweisen manchmal auf interne Pläne. Diese Pläne sind nicht veröffentlicht.

Die Tests startest du im Hauptordner mit:

```
python tests\schnell.py --alle
```

---

**English:** GROB is a helper for World of Warcraft Forever: an in-game addon (`/grob`) plus a small Windows program that
runs in the background and feeds the addon with data. Download the installer with the link above. Early test version.

World of Warcraft ist eine Marke von Blizzard Entertainment. GROB ist ein privates Projekt und steht in keiner Verbindung zu Blizzard.
