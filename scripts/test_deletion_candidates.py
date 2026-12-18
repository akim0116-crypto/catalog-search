import unittest
from sync_catalog_dev import build, excluded

class DeletionCandidateTests(unittest.TestCase):
    def test_exclude_even_approved(self):
        legacy={str(i) for i in range(615)}
        pages=[{'properties':{'DriveファイルID':{'rich_text':[{'plain_text':i}]},'整理区分':{'select':{'name':'削除候補'}},'公開可否':{'select':{'name':'公開可'}}}} for i in legacy]
        self.assertEqual(build([],pages,legacy),[])
    def test_other_categories(self):
        for name in ('継続掲載','修正必要','旧版・参考資料','判断待ち',None):
            self.assertFalse(excluded({'整理区分':{'select':{'name':name} if name else None}}))
    def test_missing_property_fails_closed(self):
        with self.assertRaises(KeyError): excluded({})
    def test_explicit_exclusion_of_legacy_rows(self):
        legacy={str(i) for i in range(615)}
        pages=[{'properties':{'DriveファイルID':{'rich_text':[{'plain_text':i}]},'整理区分':{'select':{'name':'継続掲載'}},'公開可否':{'select':{'name':'公開対象外'}}}} for i in legacy]
        self.assertEqual(build([],pages,legacy),[])
    def test_invalid_approval_not_hidden_by_deletion_candidate(self):
        legacy={str(i) for i in range(615)}
        pages=[{'properties':{'DriveファイルID':{'rich_text':[{'plain_text':i}]},'整理区分':{'select':{'name':'削除候補'}},'公開可否':{'select':{'name':'invalid'}}}} for i in legacy]
        with self.assertRaisesRegex(RuntimeError,'Invalid approval'):
            build([],pages,legacy)
