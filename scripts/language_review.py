"""Export and summarize human reviews of saved synthetic evaluation answers."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

FIELDS = ('case_id', 'iteration', 'language', 'query', 'answer', 'outcome',
          'cited_sources', 'source_evidence', 'naturalness', 'factual_accuracy', 'citation_support', 'notes')
RATINGS = ('naturalness', 'factual_accuracy', 'citation_support')


def export_review(report, cases, destination, language=None):
    queries = {case['id']: case['query'] for case in cases}
    with Path(destination).open('x', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in report['results']:
            if language and row['language'] != language:
                continue
            response = row.get('response') or {}
            writer.writerow({'case_id': row['id'], 'iteration': row.get('iteration', 1),
                             'language': row['language'], 'query': queries[row['id']],
                             'answer': response.get('answer', ''),
                             'outcome': response.get('outcome', ''),
                             'cited_sources': ' | '.join(row.get('cited_sources', [])),
                             'source_evidence': '\n'.join(
                                 f"{source.get('source_id', '')} — {source.get('excerpt', '')}"
                                 for source in response.get('citations', []))})


def summarize_review(rows):
    groups = defaultdict(list)
    seen = set()
    for row in rows:
        key = (row['case_id'], row['iteration'])
        if key in seen:
            raise ValueError(f'Duplicate review: {key}')
        seen.add(key)
        scores = {}
        for field in RATINGS:
            value = (row.get(field) or '').strip()
            if value in ('', 'NA'):
                continue
            if value not in ('1', '2', '3', '4', '5'):
                raise ValueError(f'{key}: {field} must be 1–5, NA, or blank')
            scores[field] = int(value)
        groups[row['language']].append(scores)
    result = {}
    for language, items in sorted(groups.items()):
        ratings = {}
        for field in RATINGS:
            values = [item[field] for item in items if field in item]
            ratings[field] = {'count': len(values),
                              'mean': round(sum(values) / len(values), 2) if values else None} 
        result[language] = {'rows': len(items), 'ratings': ratings}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    export = commands.add_parser('export')
    export.add_argument('--report', type=Path, required=True)
    export.add_argument('--cases', type=Path, default=Path('evaluation/cases.json'))
    export.add_argument('--output', type=Path, required=True)
    export.add_argument('--language', help='Export only this language code')
    summary = commands.add_parser('summary')
    summary.add_argument('worksheet', type=Path)
    args = parser.parse_args()
    if args.command == 'export':
        export_review(json.loads(args.report.read_text(encoding='utf-8')),
                      json.loads(args.cases.read_text(encoding='utf-8')), args.output, args.language)
    else:
        with args.worksheet.open(encoding='utf-8-sig', newline='') as handle:
            print(json.dumps(summarize_review(csv.DictReader(handle)), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
