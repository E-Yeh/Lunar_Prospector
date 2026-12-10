"""Check, test, or launch MoonScout directly from its authoritative Python files."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
MODULES = ('app', 'core', 'rasters')


def check_sources(root=ROOT):
    """Compile source text in memory; never generate or overwrite source files."""
    root = Path(root).resolve()
    for name in MODULES:
        if not (root / f'{name}.py').is_file():
            raise FileNotFoundError(f'Missing Python source: {name}.py')
    paths = sorted(root.glob('*.py'))
    for folder in ['tests', 'tools', 'evaluations']:
        paths.extend(sorted((root / folder).glob('*.py')))
    for path in paths:
        compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec')
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8503)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Check Python syntax without executing or rewriting files.')
    mode.add_argument('--test', action='store_true', help='Run tests; may download publisher data on a cold cache.')
    args = parser.parse_args(argv)
    paths = check_sources()
    if args.check:
        print(f'Checked {len(paths)} Python source files; no files regenerated.')
        return 0
    environment = os.environ.copy()
    environment.setdefault('MoonScout_DATA_DIR', str(ROOT / '.data'))
    if args.test:
        command = [sys.executable, '-m', 'unittest', 'discover', '-s', str(ROOT), '-v']
    else:
        if not 1 <= args.port <= 65535:
            parser.error('--port must be between 1 and 65535')
        command = [sys.executable, '-m', 'streamlit', 'run', str(ROOT / 'app.py'),
                   '--server.address', '127.0.0.1', '--server.headless', 'true',
                   '--server.port', str(args.port), '--browser.gatherUsageStats', 'false']
        print(f'Open http://127.0.0.1:{args.port}', flush=True)
    process = subprocess.Popen(command, cwd=ROOT, env=environment)
    try:
        return process.wait()
    except KeyboardInterrupt:
        process.terminate()
        return process.wait()


if __name__ == '__main__':
    raise SystemExit(main())
