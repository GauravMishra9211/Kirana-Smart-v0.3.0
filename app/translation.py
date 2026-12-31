"""UI translations load once at startup. Product names remain user-authored."""
import json
from app.config import ROOT

translations = {
    lang: json.loads((ROOT / 'app' / 'locales' / f'{lang}.json').read_text(encoding='utf-8'))
    for lang in ('en', 'hi')
}
