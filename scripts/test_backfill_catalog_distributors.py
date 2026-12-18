import unittest
from backfill_catalog_distributors import candidate, plan, REL, NOTE, DRIVE

A="00000000-0000-4000-8000-000000000001"
B="00000000-0000-4000-8000-000000000002"
C="00000000-0000-4000-8000-000000000003"
def txt(s,kind="rich_text"):
    return {kind:[{"plain_text":s}]}
def master(id=A,confirmed=True):
    return {"id":id,"properties":{"会社名":txt("株式会社啓愛義肢材料販売所","title"),"検索表示名":txt("啓愛義肢材料販売"),"別名・表記ゆれ":txt("啓愛;Keiai"),"名称確認状況":{"select":{"name":"確認済み" if confirmed else "推定"}}}}
def row(note="取り扱いは啓愛",existing=None,id=B,drive="test-id"):
    return {"id":id,"properties":{NOTE:txt(note),DRIVE:txt(drive),REL:{"relation":existing or [],"has_more":False}}}
class BackfillTests(unittest.TestCase):
    def test_alias(self):
        for name in ("啓愛","啓愛義肢材料販売","啓愛義肢材料販売所"):
            self.assertEqual(candidate("取り扱いは"+name),"啓愛義肢材料販売")
    def test_uncertain(self):
        for note in ("取り扱いは啓愛かな","取り扱いは啓愛？","メーカーは啓愛","取り扱いは啓愛ではない"):
            self.assertIsNone(candidate(note))
    def test_plan(self):
        self.assertEqual(plan([row()],[master()]),[(B,"test-id","取り扱いは啓愛",A)])
    def test_existing(self):
        self.assertEqual(plan([row(existing=[{"id":C}])],[master()]),[])
    def test_ambiguous(self):
        self.assertEqual(plan([row()],[master(),master(C)]),[])
    def test_unconfirmed(self):
        self.assertEqual(plan([row()],[master(confirmed=False)]),[])
    def test_duplicate(self):
        with self.assertRaises(RuntimeError):
            plan([row(),row(id=C)],[master()])
    def test_missing_drive(self):
        with self.assertRaises(RuntimeError):
            plan([row(drive="")],[master()])
if __name__=="__main__": unittest.main()
