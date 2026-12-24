"""Regenerate llms-full.txt from the documentation set.

Usage: python scripts/build_llms_full.py          # write llms-full.txt
       python scripts/build_llms_full.py --check  # exit 1 if llms-full.txt is stale
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ['README.md', 'docs/README.md', 'docs/getting-started.md', 'docs/orchestration.md', 'docs/architecture.md', 'docs/api.md',
           'docs/faq.md', 'docs/troubleshooting.md', 'docs/user-guide.md', 'docs/team-delivery.md', 'docs/deliverables.md',
           'docs/project-rooms.md', 'docs/configuration.md', 'docs/status.md', 'CHANGELOG.md']


def render():
    parts = ['# TheOffice documentation']
    for rel in SOURCES:
        parts.append(f'## {rel}\n\n' + (ROOT / rel).read_text().strip())
    return '\n\n'.join(parts) + '\n'


if __name__ == '__main__':
    target = ROOT / 'llms-full.txt'
    if '--check' in sys.argv[1:]:
        if target.read_text() != render():
            sys.exit('llms-full.txt is stale: run python scripts/build_llms_full.py')
        print('llms-full.txt is current')
    else:
        target.write_text(render())
        print('wrote', target.relative_to(ROOT))
