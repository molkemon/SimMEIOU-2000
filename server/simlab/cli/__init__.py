"""The command line `simmeiou` (python -m simlab.cli): commands.py what it can do, text.py how people see it, schema.py what --json gives."""


def main(argv=None):
    from .commands import main as run
    return run(argv)
