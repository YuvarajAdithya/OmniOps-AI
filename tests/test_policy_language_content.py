import json
from pathlib import Path


def test_return_policy_includes_packaging_in_each_language():
    path = Path(__file__).resolve().parents[1] / 'data' / 'policies.json'
    policies = json.loads(path.read_text(encoding='utf-8'))
    text = next(p['text'] for p in policies if p['source_id'] == 'policy-returns')
    for phrase in ('original packaging', 'அசல் பேக்கிங்கில்', 'मूल पैकिंग',
                   'అసలు ప్యాకింగ్', 'Original packaging-la', 'Original packaging lo'):
        assert phrase in text
