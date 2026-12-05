"""CLI: python -m monti.corpus.seed  (or python -m monti.corpus)."""
from __future__ import annotations

import os
import sys

from ..database import connect
from .seed import seed_corpus


def main() -> int:
    url = os.getenv('MONTI_DATABASE_URL', 'sqlite:///./monti.sqlite3')
    factory = connect(url)
    with factory() as session:
        try:
            result = seed_corpus(session, replace_active='--replace' in sys.argv)
        except ValueError as exc:
            print(f'ERROR: {exc}', file=sys.stderr)
            return 1
    print(result)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
