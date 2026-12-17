import pathlib
import tempfile
import unittest
from unittest.mock import patch
from sync_catalog_dev import replace_outputs

class OutputTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.paths=[pathlib.Path(self.temp.name)/name for name in ('dev.js','live.js','ledger.json')]
        for p in self.paths: p.write_text('old',encoding='utf-8')
        self.outputs={p:'new' for p in self.paths}

    def assert_clean(self):
        self.assertFalse(list(pathlib.Path(self.temp.name).glob('*.pending')))

    def test_success(self):
        replace_outputs(self.outputs)
        self.assertTrue(all(p.read_text()=='new' for p in self.paths))
        self.assert_clean()

    def test_staging_failure(self):
        original=pathlib.Path.write_text
        def fail(p,*args,**kwargs):
            if p.name=='live.js.pending': raise OSError('simulated staging failure')
            return original(p,*args,**kwargs)
        with patch.object(pathlib.Path,'write_text',fail):
            with self.assertRaises(OSError): replace_outputs(self.outputs)
        self.assertTrue(all(p.read_text()=='old' for p in self.paths))
        self.assert_clean()

    def test_replacement_failure(self):
        original=pathlib.Path.replace
        def fail(p,target):
            if p.name=='ledger.json.pending': raise OSError('simulated replacement failure')
            return original(p,target)
        with patch.object(pathlib.Path,'replace',fail):
            with self.assertRaises(OSError): replace_outputs(self.outputs)
        self.assertTrue(all(p.read_text()=='old' for p in self.paths))
        self.assert_clean()

    def test_new_file_rollback(self):
        self.paths[0].unlink()
        original=pathlib.Path.replace
        def fail(p,target):
            if p.name=='live.js.pending': raise OSError('simulated replacement failure')
            return original(p,target)
        with patch.object(pathlib.Path,'replace',fail):
            with self.assertRaises(OSError): replace_outputs(self.outputs)
        self.assertFalse(self.paths[0].exists())
        self.assertTrue(all(p.read_text()=='old' for p in self.paths[1:]))
        self.assert_clean()
