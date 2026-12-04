-- Erzeugt aus handel\addon_export.py (entpacken_testfaelle). Nicht von Hand aendern.
-- Gemeinsame Faelle des Entpackers (Format RH1) fuer Python und Lua: tests\daten\pruefe_entpacken.lua
ENTPACKEN_FAELLE = {
  {
    name = "Tooltip mit Zahlschluesseln",
    text = "RH1,m=z,n=z,ab=z,u=s,z=z,w=s,zeit=[von=z:pz=z]|2589,1200,900,verkaufen,1150,je Stück%2C 20 einstellen für 24 Std.|2592,3400,,,,,16:12;20:-8|14047,,,lagern,,~",
    soll = {
      [2589] = { n = 1200, ab = 900, u = "verkaufen", z = 1150, w = "je Stück, 20 einstellen für 24 Std." },
      [2592] = {
        n = 3400,
        zeit = {
          { von = 16, pz = 12 },
          { von = 20, pz = -8 },
        },
      },
      [14047] = { u = "lagern", w = "" },
    },
  },
  {
    name = "Sonderzeichen im Text",
    text = "RH1,m=z,w=s,x=z|7,a%7Cb%2Cc%3Bd%3Ae%7Ef%25g,1",
    soll = {
      [7] = { w = "a|b,c;d:e~f%g", x = 1 },
    },
  },
  {
    name = "Liste mit Unterliste und Luecken",
    text = "RH1,l,id=s,a=s,item=z,orte=[n=s:t=z:b=z],fg=z,bezahlbar=b|A%7C1,kaufen,12,Rob:3:0;Liefer:0:5|A%7C2,einstellen,,~|,,5,,0.25,1",
    soll = {
      {
        id = "A|1",
        a = "kaufen",
        item = 12,
        orte = {
          { n = "Rob", t = 3, b = 0 },
          { n = "Liefer", t = 0, b = 5 },
        },
      },
      {
        id = "A|2",
        a = "einstellen",
        orte = {
        },
      },
      { item = 5, fg = 0.25, bezahlbar = true },
    },
  },
  {
    name = "Textschluessel",
    text = "RH1,m=s,jeStunde=z,runden=z|farmen,12345,3|mining,-4,1",
    soll = {
      farmen = { jeStunde = 12345, runden = 3 },
      mining = { jeStunde = -4, runden = 1 },
    },
  },
  {
    name = "Kommazahlen und negativ",
    text = "RH1,m=z,a=z,b=z,c=z,d=z|1,0.5,-12,1e-05,2.0",
    soll = {
      [1] = { a = 0.5, b = -12, c = 1e-05, d = 2.0 },
    },
  },
  {
    name = "leerer Satz in der Liste",
    text = "RH1,l,a=z||1",
    soll = {
      {  },
      { a = 1 },
    },
  },
  {
    name = "Umlaute bleiben roh",
    text = "RH1,m=z,w=s|9,Grüner Stahl – fünf",
    soll = {
      [9] = { w = "Grüner Stahl – fünf" },
    },
  },
}
