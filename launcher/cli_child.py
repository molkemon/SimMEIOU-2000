"""The command line inside the Python with the server's packages; the current folder stays the caller's."""
import sys
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
    from simlab.cli import main
    sys.exit(main())
