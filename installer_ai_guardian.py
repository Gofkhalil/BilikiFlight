"""Install the UI integration into the user's existing Planner.tsx, preserving TravelMap.
Run from any directory; put this script at the root of BilikiFlight.
No network, dependency installation or backend changes.
"""
from pathlib import Path
import re
import shutil

root = Path(__file__).resolve().parent
src = root / 'frontend' / 'src'
planner = src / 'Planner.tsx'
for name in ('AIGuardian.tsx', 'guardianEngine.ts', 'ai-guardian.css'):
    if not (src / name).is_file():
        raise SystemExit(f'Fichier manquant : {src / name}')
if not planner.is_file():
    raise SystemExit(f'Fichier introuvable : {planner}')
raw = planner.read_bytes()
bom = raw.startswith(b'\xef\xbb\xbf')
text = raw.decode('utf-8-sig')
newline = '\r\n' if '\r\n' in text else '\n'
text = text.replace('\r\n', '\n')
import_line = 'import { AIGuardianButton } from "./AIGuardian";'
component = '<AIGuardianButton key={"guardian-" + p.id} plan={p} />'
if import_line in text and component in text:
    print('AI Guardian est déjà installé. Aucune modification.')
    raise SystemExit(0)
if 'AIGuardianButton' in text:
    raise SystemExit('Intégration partielle détectée. Vérifiez Planner.tsx manuellement.')
# Anchor verified in public Planner.tsx; independent of TravelMap insertion.
anchor = re.compile(r'(?m)^([ \t]*)<a\s*\n\s*className="underlink"\s*\n\s*href=\{"/api/plans/"\s*\+\s*p\.id\s*\+\s*"/summary\.pdf"\}')
matches = list(anchor.finditer(text))
if len(matches) != 1:
    raise SystemExit('Ancre PDF introuvable ou ambiguë : aucun fichier modifié. Ajoutez le composant manuellement dans le bloc {p && (...)}.')
m = matches[0]
updated = text[:m.start()] + m.group(1) + component + '\n' + text[m.start():]
updated = import_line + '\n' + updated
backup = planner.with_name('Planner.tsx.before-guardian.bak')
if not backup.exists():
    shutil.copy2(planner, backup)
else:
    raise SystemExit(f'Sauvegarde déjà présente : {backup}. Déplacez-la avant une nouvelle installation.')
planner.write_bytes((b'\xef\xbb\xbf' if bom else b'') + updated.replace('\n', newline).encode('utf-8'))
print('AI Guardian installé dans Planner.tsx.')
print('Sauvegarde :', backup)
print('Test suivant : cd frontend puis npm run build')
