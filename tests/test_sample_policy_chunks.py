import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from app.seed import sample_body_hashes


def test_previous_sample_chunks_are_recognized_in_either_order():
    policies = json.loads((Path(__file__).resolve().parents[1] / 'data/policies.json').read_text(encoding='utf-8'))
    policy = next(p for p in policies if p['source_id'] == 'policy-returns')
    text = policy['text']
    chunks = [SimpleNamespace(body=text[:1000]), SimpleNamespace(body=text[850:])]
    expected = hashlib.sha256(text.encode()).hexdigest()
    assert expected in sample_body_hashes(chunks)
    assert expected in sample_body_hashes(chunks[::-1])
    assert not sample_body_hashes([chunks[0], SimpleNamespace(body='different')])
