"""Build a curated portable archive of the local OmniOps project."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
TOP_FILES = ('README.md', 'PORTFOLIO_GUIDE.md', '.env.example', '.gitignore', '.dockerignore',
             'pyproject.toml', 'requirements.lock', 'compose.yaml', 'Dockerfile',
             'Start OmniOps.cmd', 'Start PostgreSQL Demo.cmd')
PATTERNS = ('app/*.py', 'app/static/*.html', 'app/static/*.css', 'app/static/*.js', 'app/static/*.svg',
            'data/*.json', 'data/*.csv', 'scripts/*.py', 'scripts/*.ps1', 'tests/*.py',
            'deploy/*.yaml', 'deploy/*.ps1', 'deploy/*.md', '.github/workflows/*.yml', 'docs/*.docx',
            'evaluation/reviewer-packs/*.csv', 'evaluation/reviewer-packs/*.md')
EVIDENCE = ('LOCAL_COMPLETION.md', 'LANGUAGE_REVIEW.md', 'AI_LANGUAGE_REVIEW.md', 'GEMINI_REVIEW.md',
            'LIVE_LANGUAGE_CHECK.md', 'PORTFOLIO_VERIFICATION.md', 'live-language-20261222.json', 'local-concurrent-20261222.json',
            'demo-workflow.json', 'gemini-language-review.csv', 'language-review-with-evidence.csv', 'cases.json',
            'VERIFICATION.md', 'final-gemini.json', 'final-sqlite-offline.json', 'final-postgres-offline.json',
            'final-sqlite-tests.xml', 'final-postgres-focused-tests.xml', 'fixes-postgres-tests.xml',
            'decision.png', 'orders-mobile.png', 'workspace-desktop.jpg', 'workspace-mobile.jpg')


def selected_files():
    files = {ROOT / name for name in TOP_FILES}
    for pattern in PATTERNS:
        files.update(ROOT.glob(pattern))
    files.update(ROOT / 'evaluation' / name for name in EVIDENCE)
    return sorted((p for p in files if p.is_file()), key=lambda p: p.relative_to(ROOT).as_posix())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new archive filename.')
    manifest = []
    with ZipFile(args.output, 'x', ZIP_DEFLATED) as archive:
        for path in selected_files():
            relative = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            archive.writestr('omniops/' + relative, data)
            manifest.append({'path': relative, 'sha256': hashlib.sha256(data).hexdigest()})
        archive.writestr('omniops/ARCHIVE-MANIFEST.json', json.dumps(manifest, indent=2))
    with ZipFile(args.output) as archive:
        assert archive.testzip() is None
        for row in manifest:
            assert hashlib.sha256(archive.read('omniops/' + row['path'])).hexdigest() == row['sha256']
    print(f'Created and verified {len(manifest)} files in {args.output}')


if __name__ == '__main__':
    main()
