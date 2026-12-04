-- Prueft addon\RobsHandel\Entpacken.lua gegen die gemeinsamen Faelle (tests\daten\entpacken_faelle.lua, aus Python erzeugt).
-- Aufruf (Lua 5.1): lua pruefe_entpacken.lua <Pfad zu Entpacken.lua> <Pfad zu entpacken_faelle.lua>
-- Ausgabe: je Fall "ok" oder "FEHLER", am Ende "gut N von M"; Rueckgabe 1, wenn ein Fall nicht stimmt.

local RH = {}
local chunk = assert(loadfile(arg[1]))
chunk("RobsHandel", RH)
dofile(arg[2])

local function Gleich(a, b)
  if type(a) ~= type(b) then
    return false
  end
  if type(a) ~= "table" then
    return a == b
  end
  for k, v in pairs(a) do
    if not Gleich(v, b[k]) then
      return false
    end
  end
  for k in pairs(b) do
    if a[k] == nil then
      return false
    end
  end
  return true
end

local gut = 0
for i, f in ipairs(ENTPACKEN_FAELLE) do
  local t, grund = RH.Entpacke(f.text)
  if t and Gleich(t, f.soll) then
    gut = gut + 1
    print("ok      " .. f.name)
  else
    print("FEHLER  " .. f.name .. " " .. tostring(grund))
  end
end
-- Schutz: Unsinn gibt nil und einen Grund, keinen Lua-Fehler.
local unsinn = { 5, "", "RH2,l", "RH1,x", "RH1,l,a=q" }
for _, u in ipairs(unsinn) do
  local t = RH.Entpacke(u)
  if t == nil then
    gut = gut + 1
  else
    print("FEHLER  Unsinn angenommen: " .. tostring(u))
  end
end
local alle = #ENTPACKEN_FAELLE + #unsinn
print("gut " .. gut .. " von " .. alle)
if gut ~= alle then
  os.exit(1)
end
