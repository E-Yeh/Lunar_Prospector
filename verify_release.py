"""Run Python-source checks and write an auditable portfolio verification record.

This is implementation verification, not a live-LLM or helium-3 accuracy benchmark.
Run from the repository root after installing requirements.txt.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import unittest
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent


class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.records.append({'test': test.id(), 'status': 'passed'})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.records.append({'test': test.id(), 'status': 'failed'})

    def addError(self, test, err):
        super().addError(test, err)
        self.records.append({'test': test.id(), 'status': 'error'})

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.records.append({'test': test.id(), 'status': 'skipped'})

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.records.append({'test': subtest.id(), 'status': 'failed subtest'})


def main():
    os.chdir(ROOT)
    from run import check_sources
    check_sources()
    # Capture revision before AppTest fixtures temporarily alter the environment.
    # Archives without Git still have exact source hashes in the report.
    try:
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True,
                                           stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = None
    suite = unittest.TestSuite([
        unittest.defaultTestLoader.discover(str(ROOT), pattern='test_app.py'),
        unittest.defaultTestLoader.discover(str(ROOT), pattern='test_source_workflow.py'),
    ])
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
    tracked_sources = ['MoonScout.ipynb', 'core.py', 'rasters.py', 'app.py',
                       'test_app.py', 'requirements.txt', 'verify_release.py',
                       'run.py', 'run_notebooks.py', 'test_source_workflow.py']
    report = {
        'scope': 'Implementation checks; not live LLM performance or geological accuracy',
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
        'python': platform.python_version(),
        'base_commit': revision,
        'source_sha256': {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                          for name in tracked_sources},
        'tests_run': result.testsRun, 'successful': result.wasSuccessful(),
        'failures': len(result.failures), 'errors': len(result.errors),
        'skipped': len(result.skipped), 'tests': result.records,
        'reference_baseline': 'Hand-calculated index values, analytical exposure limits, and independent orbital quadrature',
        'limitations': ['Provider responses are mocked', 'No independent helium-3 validation',
                        'No follow-up user study', 'Cached publisher rasters used'],
    }
    if result.wasSuccessful():
        from rasters import load_sources
        from core import add_prospectivity
        import numpy as np
        raw, provenance = load_sources()
        values = add_prospectivity(raw)
        report['data'] = {
            'paired_samples': len(values),
            'usable_index_samples': int(np.isfinite(values.prospectivity_index).sum()),
            'below_tio2_detection': int((values.tio2 < 2).sum()),
            'zero_omat': int((values.omat == 0).sum()),
            'source_provenance': provenance,
        }
    destination = ROOT/'docs/assets/verification.json'
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')
    print(f'Verification record: {destination}')
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
