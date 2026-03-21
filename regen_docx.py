"""Újragenerálja a DOCX sablonfájlokat a módosított _create_docx_template() alapján.
Az adatbázist NEM érinti.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.seeds.template_seeder import TEMPLATES_DATA, _create_docx_template

for tpl in TEMPLATES_DATA:
    path = _create_docx_template(tpl["template_type"], tpl["display_name"])
    print(f"OK: {path}")
