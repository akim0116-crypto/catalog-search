import unittest
from sync_catalog_dev import select_baseline, candidate_digest, verify_candidate

class PreviewModesTests(unittest.TestCase):
    def setUp(self):
        self.live=[{'id':'a','title':'old'},{'id':'b','title':'old'}]
        self.dev=[{'id':'a','title':'new'}]

    def test_preview_uses_employee_baseline(self):
        self.assertEqual(select_baseline(self.dev,self.live,'preview'),self.live)

    def test_promote_uses_employee_baseline(self):
        self.assertEqual(select_baseline(self.dev,self.live,'promote'),self.live)

    def test_release_requires_equal_baselines(self):
        with self.assertRaises(RuntimeError):
            select_baseline(self.dev,self.live,'release')
        self.assertEqual(select_baseline(self.live,self.live,'release'),self.live)

    def test_duplicate_ids_rejected_in_every_mode(self):
        for mode in ('preview','promote','release'):
            for dev,live in ((self.dev*2,self.live),(self.dev,self.live*2)):
                with self.subTest(mode=mode), self.assertRaises(RuntimeError):
                    select_baseline(dev,live,mode)

    def test_unknown_mode_rejected(self):
        with self.assertRaises(RuntimeError):
            select_baseline(self.live,self.live,'unknown')

    def test_candidate_change_rejected(self):
        with self.assertRaises(RuntimeError):
            verify_candidate(self.live,candidate_digest(self.dev))
        verify_candidate(self.dev,candidate_digest(self.dev))

if __name__=='__main__':
    unittest.main()
