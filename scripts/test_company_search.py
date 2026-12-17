import unittest
from backfill_catalog_manufacturers import plan, explicit, REL
from test_backfill_catalog_distributors import master, row, A, B, C, txt
from sync_catalog_dev import company_search

def company(id=A,role="メーカー",confirmed=True):
    m=master(id,confirmed)
    m["properties"].update({"企業区分":{"multi_select":[{"name":role}]},"読み仮名":txt("けいあい"),"ブランド名":txt("TestBrand")})
    return m
def catalog(note="製造元は啓愛",existing=None):
    r=row(note)
    r["properties"][REL]={"relation":existing or [],"has_more":False}
    return r
class ManufacturerTests(unittest.TestCase):
    def test_explicit(self):
        self.assertEqual(plan([catalog()],[company()]),[(B,"test-id","製造元は啓愛",A)])
    def test_distributor_not_manufacturer(self):
        self.assertEqual(plan([catalog()],[company(role="販売代理店")]),[])
    def test_uncertain(self):
        self.assertIsNone(explicit("製造元は啓愛かな"))
    def test_existing(self):
        self.assertEqual(plan([catalog(existing=[{"id":C}])],[company()]),[])
    def test_ambiguous(self):
        self.assertEqual(plan([catalog()],[company(),company(C,confirmed=False)]),[])
class SearchTests(unittest.TestCase):
    def test_distributor_aliases(self):
        p={"製造元マスター":{"relation":[]},"発行元・取扱元マスター":{"relation":[{"id":A}]},"資料記載ブランド":txt("ProductBrand")}
        out=company_search(p,{A:company()["properties"]})
        for s in ("啓愛","啓愛義肢材料販売","株式会社啓愛義肢材料販売所","けいあい","Keiai"):
            self.assertIn(s,out["aliases"])
        self.assertEqual(out["publishers"],["啓愛義肢材料販売"])
        self.assertIn("ProductBrand",out["brands"])
    def test_group_search_terms_keep_distributor_role(self):
        p={"製造元マスター":{"relation":[]},"発行元・取扱元マスター":{"relation":[{"id":A}]},"資料記載ブランド":txt("ProductBrand")}
        group,=company_search(p,{A:company()["properties"]},include_groups=True)["companyGroups"]
        self.assertEqual(group["role"],"publisher")
        self.assertIn("Keiai",group["aliases"])
        self.assertEqual(group["brands"],["TestBrand"])
        self.assertEqual(group["reading"],"けいあい")

    def test_reading_matches_display_company(self):
        p={"メーカー":txt("啓愛義肢材料販売"),"製造元マスター":{"relation":[]},"発行元・取扱元マスター":{"relation":[{"id":A}]},"資料記載ブランド":txt("")}
        self.assertEqual(company_search(p,{A:company()["properties"]})["makerReading"],"けいあい")
        p["メーカー"]=txt("別会社")
        self.assertEqual(company_search(p,{A:company()["properties"]})["makerReading"],"")
    def test_reading_uses_actual_output_maker(self):
        p={"メーカー":txt("New Maker"),"製造元マスター":{"relation":[]},"発行元・取扱元マスター":{"relation":[{"id":A}]},"資料記載ブランド":txt("")}
        self.assertEqual(company_search(p,{A:company()["properties"]}, "啓愛義肢材料販売")["makerReading"],"けいあい")
        self.assertEqual(company_search(p,{A:company()["properties"]}, "Other")["makerReading"],"")
    def test_ampersand_company(self):
        p={"製造元マスター":{"relation":[]},"発行元・取扱元マスター":{"relation":[]},"資料記載ブランド":txt("LaunchPad O&P")}
        self.assertIn("LaunchPad O&P",company_search(p,{})["brands"])
    def test_markup_rejected(self):
        p={"製造元マスター":{"relation":[]},"発行元・取扱元マスター":{"relation":[]},"資料記載ブランド":txt("<script>")}
        with self.assertRaises(RuntimeError): company_search(p,{})
    def test_missing_company(self):
        p={"製造元マスター":{"relation":[{"id":A}]},"発行元・取扱元マスター":{"relation":[]},"資料記載ブランド":txt("")}
        with self.assertRaises(RuntimeError): company_search(p,{})
if __name__=="__main__": unittest.main()
