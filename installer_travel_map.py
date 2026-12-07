"""BilikiFlight : génère les coordonnées IATA et intègre le composant en lecture seule.
À lancer depuis la racine du dépôt. Aucun fichier backend n'est modifié.
"""
import argparse
import csv
import io
import json
import math
import re
import shutil
import urllib.request
from pathlib import Path

URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
ROOT = Path.cwd()
SRC = ROOT / "frontend" / "src"
PLANNER = SRC / "Planner.tsx"
IMPORT = 'import { TravelMapButton } from "./TravelMap";'
BUTTON = '<TravelMapButton key={p.id} plan={p} />'
ANCHOR = re.compile(r'(?m)^([ \t]*)<a\s+className="underlink"\s+href=\{"/api/plans/"\s*\+\s*p\.id\s*\+\s*"/summary\.pdf"\}')


def integrate(source):
    if IMPORT in source and BUTTON in source:
        return source
    if IMPORT in source or BUTTON in source:
        raise SystemExit("Intégration partielle détectée : vérifier Planner.tsx avant de continuer.")
    matches = list(ANCHOR.finditer(source))
    if len(matches) != 1:
        raise SystemExit("Ancre Dossier PDF introuvable ou ambiguë : Planner.tsx est conservé sans modification.")
    match = matches[0]
    source = source[:match.start()] + match.group(1) + BUTTON + "\n" + source[match.start():]
    return IMPORT + "\n" + source


def airport_data(text):
    found = {}
    for row in csv.DictReader(io.StringIO(text)):
        code = (row.get("iata_code") or "").strip().upper()
        kind = row.get("type", "")
        if not re.fullmatch(r"[A-Z]{3}", code) or kind == "closed":
            continue
        try:
            lat, lon = float(row["latitude_deg"]), float(row["longitude_deg"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180):
            continue
        rank = (row.get("scheduled_service") == "yes", {"large_airport": 3, "medium_airport": 2, "small_airport": 1}.get(kind, 0))
        if code not in found or rank > found[code][0]:
            found[code] = (rank, [round(lat, 6), round(lon, 6)])
    return {k: found[k][1] for k in sorted(found)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--airports-csv", type=Path, help="CSV OurAirports déjà téléchargé, facultatif")
    args = parser.parse_args()
    if not PLANNER.is_file():
        raise SystemExit("Lancer ce script depuis la racine du dépôt BilikiFlight.")
    for name in ("TravelMap.tsx", "travel-map.css"):
        if not (SRC / name).is_file():
            raise SystemExit(f"Copier d'abord {name} dans {SRC}.")
    old = PLANNER.read_text(encoding="utf-8-sig")
    new = integrate(old)
    if args.airports_csv:
        text = args.airports_csv.read_text(encoding="utf-8-sig")
    else:
        request = urllib.request.Request(URL, headers={"User-Agent": "BilikiFlight-airport-data/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8-sig")
    data = airport_data(text)
    if len(data) < 1000 or not all(code in data for code in ("CMN", "CDG", "ORY")):
        raise SystemExit("CSV inattendu ou incomplet : aucun fichier existant n'a été modifié.")
    output = SRC / "airportCoordinates.ts"
    content = "// Source : OurAirports, données publiques. Généré par installer_travel_map.py.\n"
    content += "export const AIRPORTS: Record<string, [number, number]> = "
    content += json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
    output.write_text(content, encoding="utf-8")
    if old != new:
        backup = PLANNER.with_suffix(".tsx.bak")
        if not backup.exists():
            shutil.copy2(PLANNER, backup)
        PLANNER.write_text(new, encoding="utf-8")
        print(f"Sauvegarde : {backup}")
    print(f"OK : {len(data)} aéroports dans {output.name}")
    print("OK : Planner.tsx complet, intégré sans remplacer vos autres modifications.")
    print("Étape suivante : cd frontend ; npm run build")


if __name__ == "__main__":
    main()
