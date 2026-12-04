-- Erzeugt aus handel\auswertung\pruefregel.py. Nicht von Hand aendern: python -m handel addon testfaelle
-- Gemeinsame Faelle der Pruefregel fuer Python und Lua. Im Spiel: /rh test

local _, RH = ...

RH.testfaelle = {
  { name = "ein billiges vor 99 teuren", art = "kauf", zeilen = { { p = 70000, m = 1, e = 0 }, { p = 99000, m = 99, e = 0 } }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3a",
    soll = { ok = true, menge = 1, summe = 70000 } },
  { name = "zwei Stufen bis zur Hoechstmenge", art = "kauf", zeilen = { { p = 71000, m = 40, e = 0 }, { p = 70000, m = 2, e = 0 } }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3a",
    soll = { ok = true, menge = 4, summe = 282000 } },
  { name = "eigene Auktion zaehlt nicht", art = "kauf", zeilen = { { p = 60000, m = 5, e = 1 }, { p = 99000, m = 3, e = 0 } }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3a",
    soll = { ok = false, menge = 0, summe = 0 } },
  { name = "Kasse begrenzt", art = "kauf", zeilen = { { p = 70000, m = 10, e = 0 } }, kaufBis = 73000, maxMenge = 10, kasse = 150000, normal = 100000, signal = "S3a",
    soll = { ok = true, menge = 2, summe = 140000 } },
  { name = "Kasse reicht fuer keines", art = "kauf", zeilen = { { p = 70000, m = 10, e = 0 } }, kaufBis = 73000, maxMenge = 10, kasse = 60000, normal = 100000, signal = "S3a",
    soll = { ok = false, menge = 0, summe = 0 } },
  { name = "leeres Orderbuch", art = "kauf", zeilen = {  }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3a",
    soll = { ok = false, menge = 0, summe = 0 } },
  { name = "Ausreisser, danach wieder normal", art = "kauf", zeilen = { { p = 70000, m = 1, e = 0 }, { p = 95000, m = 20, e = 0 } }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3b",
    soll = { ok = true, menge = 1, summe = 70000 } },
  { name = "Ausreisser, danach weiter billig", art = "kauf", zeilen = { { p = 70000, m = 1, e = 0 }, { p = 80000, m = 20, e = 0 } }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3b",
    soll = { ok = false, menge = 1, summe = 70000 } },
  { name = "Ausreisser, Rest derselben Stufe bleibt", art = "kauf", zeilen = { { p = 70000, m = 9, e = 0 } }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3b",
    soll = { ok = false, menge = 4, summe = 280000 } },
  { name = "genau an der Grenze", art = "kauf", zeilen = { { p = 73000, m = 3, e = 0 }, { p = 73001, m = 3, e = 0 } }, kaufBis = 73000, maxMenge = 9, kasse = 2000000, normal = 100000, signal = "S3a",
    soll = { ok = true, menge = 3, summe = 219000 } },
  { name = "unklare Zeile ist nicht kaufbar", art = "kauf", zeilen = { { p = 70000, m = 5, e = 2 }, { p = 72000, m = 2, e = 0 } }, kaufBis = 73000, maxMenge = 4, kasse = 2000000, normal = 100000, signal = "S3a",
    soll = { ok = true, menge = 2, summe = 144000 } },
  { name = "unklare Zeile ist Konkurrenz", art = "einstellen", zeilen = { { p = 98000, m = 5, e = 2 }, { p = 99000, m = 40, e = 0 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 97999 } },
  { name = "unterbieten um ein Kupfer", art = "einstellen", zeilen = { { p = 98000, m = 5, e = 0 }, { p = 99000, m = 40, e = 0 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 97999 } },
  { name = "eigene billigste zaehlt nicht", art = "einstellen", zeilen = { { p = 50000, m = 3, e = 1 }, { p = 98000, m = 5, e = 0 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 97999 } },
  { name = "Markt steht hoeher: knapp darunter", art = "einstellen", zeilen = { { p = 120000, m = 5, e = 0 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 119999 } },
  { name = "ueberteuert: gekappt", art = "einstellen", zeilen = { { p = 200000, m = 5, e = 0 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 150000 } },
  { name = "unter der Untergrenze: halten", art = "einstellen", zeilen = { { p = 70000, m = 5, e = 0 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 0 } },
  { name = "genau auf der Untergrenze", art = "einstellen", zeilen = { { p = 85001, m = 5, e = 0 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 85000 } },
  { name = "kein fremdes Angebot", art = "einstellen", zeilen = { { p = 90000, m = 2, e = 1 } }, ab = 85000, hoch = 150000, leer = 102000, soll = { preis = 102000 } },
}
