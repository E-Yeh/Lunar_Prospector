"""Protect direct Python edits from the former notebook export workflow."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class PythonSourceWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ['run.py', 'run_notebooks.py']:
            shutil.copyfile(ROOT/name, self.root/name)
        for name in ['app', 'core', 'rasters', 'test_app']:
            (self.root/f'{name}.py').write_text('DIRECT_EDIT = 530\nraise RuntimeError("syntax check must not execute modules")\n')
        (self.root/'MoonScout.ipynb').write_text('This is not an export source.')

    def hashes(self):
        return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir() if p.is_file()}

    def check(self, launcher):
        return subprocess.run([sys.executable,str(self.root/launcher),'--check'],cwd=self.root,
                              capture_output=True,text=True)

    def test_direct_checks_do_not_read_notebook_or_overwrite_edits(self):
        before=self.hashes()
        result=self.check('run.py')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.hashes(),before)

    def test_legacy_launcher_cannot_regenerate_modules(self):
        before=self.hashes()
        result=self.check('run_notebooks.py')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('no notebook export occurs',result.stdout)
        self.assertEqual(self.hashes(),before)

    def test_bad_python_is_reported_without_replacing_it(self):
        (self.root/'core.py').write_text('def broken(:\n')
        before=self.hashes()
        result=self.check('run.py')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('SyntaxError',result.stderr)
        self.assertEqual(self.hashes(),before)


if __name__ == '__main__':
    unittest.main()
