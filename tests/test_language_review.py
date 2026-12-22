import csv
import pytest
from scripts.language_review import export_review, summarize_review


def test_export_and_unrated_summary(tmp_path):
    path = tmp_path / 'review.csv'
    report = {'results': [{'id': 'a', 'language': 'ta', 'response': {'answer': 'வணக்கம்'}}]}
    export_review(report, [{'id': 'a', 'query': 'வணக்கம்?'}], path)
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]['answer'] == 'வணக்கம்'
    assert summarize_review(rows)['ta']['ratings']['naturalness']['mean'] is None
    with pytest.raises(FileExistsError):
        export_review(report, [{'id': 'a', 'query': '?'}], path)


def test_summary_ratings_and_invalid_values():
    row = {'case_id': 'a', 'iteration': '1', 'language': 'en', 'naturalness': '4',
           'factual_accuracy': '5', 'citation_support': 'NA'}
    result = summarize_review([row])['en']['ratings']
    assert result['naturalness'] == {'count': 1, 'mean': 4.0}
    assert result['citation_support']['count'] == 0
    with pytest.raises(ValueError):
        summarize_review([row, row])
    with pytest.raises(ValueError):
        summarize_review([{**row, 'naturalness': '6'}])


def test_export_language_filter(tmp_path):
    path = tmp_path / 'filtered.csv'
    report = {'results': [{'id': 'a', 'language': 'en'}, {'id': 'b', 'language': 'te-en'}]}
    export_review(report, [{'id': 'a', 'query': 'A'}, {'id': 'b', 'query': 'B'}], path, 'te-en')
    with path.open(encoding='utf-8-sig', newline='') as handle:
        assert [row['case_id'] for row in csv.DictReader(handle)] == ['b']


def test_export_includes_cited_evidence(tmp_path):
    path = tmp_path / 'evidence.csv'
    report = {'results': [{'id': 'a', 'language': 'en', 'response': {
        'citations': [{'source_id': 'policy-a', 'excerpt': 'Returns within 30 days.'}]}}]}
    export_review(report, [{'id': 'a', 'query': 'When?'}], path)
    with path.open(encoding='utf-8-sig', newline='') as handle:
        assert 'Returns within 30 days.' in next(csv.DictReader(handle))['source_evidence']
