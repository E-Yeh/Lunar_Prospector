"""Compatibility entry point. Use run.py; notebooks no longer generate code."""
from run import main


if __name__ == '__main__':
    print('Compatibility launcher: use python run.py. Python files are authoritative; no notebook export occurs.')
    raise SystemExit(main())
