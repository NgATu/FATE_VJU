# -*- coding: utf-8 -*-
"""KIEM TRA NGUON GIO va THAY DOI DOT XUAT (domain/nguon_gio.py, domain/thay_doi.py).

Chay:  py kiem_tra_thay_doi.py        (tu thu muc webapp/)

Di qua dung cac API ma giao dien goi, tren mot bo du lieu NHO tu dung trong thu muc tam:
khong doc va khong ghi manual_state_snapshot.json.
"""

import json
import os
import tempfile
import unittest

import snapshot
from domain import hoan_tac

TAM = tempfile.TemporaryDirectory()
snapshot.SNAPSHOT_PATH = os.path.join(TAM.name, "du_lieu.json")
hoan_tac.MOC_PATH = os.path.join(TAM.name, "moc.json")

from app import app  # noqa: E402
from state import STATE, reset_ket_qua  # noqa: E402

T2, T3, T4, T5, T6 = range(5)
SPD = 13


def o(ngay, tiet):
    return ngay * SPD + tiet - 1


def khung(*ngay, tu=2, den=9):
    return [o(n, t) for n in ngay for t in range(tu, den + 1)]


class Kiem(unittest.TestCase):
    def setUp(self):
        self.c = app.test_client()
        self.goi("post", "/api/manual/init")
        assert STATE["data"]["params"]["slotsPerDay"] == SPD
        self.an, self.binh = self.giang_vien("An"), self.giang_vien("Bình")

    # --- cong cu -----------------------------------------------------------
    def goi(self, kieu, url, ma=200, **body):
        r = getattr(self.c, kieu)(url, json=body)
        self.assertEqual(r.status_code, ma, r.get_data(as_text=True)[:300])
        return r.get_json()

    def giang_vien(self, ten):
        d = self.goi("post", "/api/manual/teacher", name=ten, teacherType="RESIDENT")
        return max(t["id"] for t in d["teachers"])

    def body_lop(self, ma, gv, khoa, gio, **them):
        ngay, dau = gio if gio else (None, None)
        return {"courseId": self.hoc_phan[ma], "teacherIds": gv, "duration": 4, "classCode": ma,
                "program": "ABC", "cohort": khoa, "location": "Hòa Lạc", "day": ngay,
                "periodStart": dau, "periodEnd": dau and dau + 3, **them}

    def lop(self, ma, gv, khoa="K1", gio=None):
        d = self.goi("post", "/api/manual/course", name=f"Môn {ma}", code=ma)
        self.hoc_phan = {c["code"]: c["id"] for c in d["courses"]}
        d = self.goi("post", "/api/manual/section", **self.body_lop(ma, gv, khoa, gio))
        return max(x["sectionId"] for x in d["classes"])

    def dat_nguon(self, **nguon):
        """Dung lai trang thai "mo phan mem len" voi nguon gio cho truoc."""
        for ma, n in nguon.items():
            next(s for s in STATE["data"]["sections"].values()
                 if s["class_code"] == ma)["nguon_gio"] = n
        snapshot.save_snapshot()
        self.mo_lai()

    def mo_lai(self):
        reset_ket_qua()
        STATE["data"] = None
        snapshot.load_snapshot()

    def lop_dang_co(self):
        d = self.goi("get", "/api/data")
        return {x["classCode"]: x for x in d["classes"]}

    def luoi(self):
        r = self.goi("get", "/api/results")
        ten = {s["id"]: s["class_code"] for s in STATE["data"]["sections"].values()}
        return {ten[l["id"]]: l["slot"] for k in ("guestResult", "residentResult")
                for l in (r[k] or {}).get("lessons", [])}

    def xem(self, gv, availability, **them):
        return self.goi("post", f"/api/manual/teacher/{gv}/thay-doi/xem-truoc",
                        availability=availability, **them)

    def giai(self):
        self.goi("post", "/api/solve-guest")
        self.goi("post", "/api/solve-resident")

    # --- nguon gio ---------------------------------------------------------
    def test_luu_roi_mo_lai_van_biet_lop_nao_may_xep(self):
        self.lop("TAY1", [self.an], gio=(T3, 2))
        self.lop("MAY1", [self.binh])
        self.giai()
        self.goi("post", "/api/manual/save-schedule")
        truoc = self.luoi()
        self.mo_lai()

        lop = self.lop_dang_co()
        self.assertEqual(lop["TAY1"]["nguonGio"], "TAY")
        self.assertEqual(lop["MAY1"]["nguonGio"], "MAY")
        self.assertIsNone(lop["MAY1"]["courseChot"])
        self.assertEqual(self.luoi(), truoc)
        self.goi("post", "/api/move-lesson", sectionId=lop["MAY1"]["sectionId"], slot=o(T6, 6))

    def test_giai_lai_chi_doi_gio_may_xep(self):
        self.lop("KHOA1", [self.an], gio=(T3, 2))
        self.lop("MAY1", [self.an], gio=(T3, 2))
        self.dat_nguon(KHOA1="KHOA", MAY1="MAY")
        self.giai()
        self.assertEqual(self.luoi()["KHOA1"], o(T3, 2))
        self.assertNotEqual(self.luoi()["MAY1"], o(T3, 2))

    def test_sua_thong_tin_khac_khong_bien_gio_may_xep_thanh_gio_ghim(self):
        sid = self.lop("MAY1", [self.an], gio=(T3, 2))
        self.dat_nguon(MAY1="MAY")
        self.goi("patch", f"/api/manual/section/{sid}",
                 **self.body_lop("MAY1", [self.an], "K1", (T3, 2), notes="x"))
        self.assertEqual(self.lop_dang_co()["MAY1"]["nguonGio"], "MAY")
        self.goi("patch", f"/api/manual/section/{sid}",
                 **self.body_lop("MAY1", [self.an], "K1", (T4, 2)))
        self.assertEqual(self.lop_dang_co()["MAY1"]["nguonGio"], "TAY")

    def test_du_lieu_cu_khong_co_nguon(self):
        self.lop("FILE", [self.an], gio=(T3, 2))
        self.lop("MOLAI", [self.binh], gio=(T4, 2))
        with open(snapshot.SNAPSHOT_PATH, encoding="utf-8") as f:
            cu = json.load(f)
        for s in cu["data"]["sections"].values():
            del s["nguon_gio"]
        for hp in cu["data"]["courses"].values():
            hp["chot"] = {"by": "Nhập từ Excel", "at": "", "tuFile": True, "truoc": {},
                          "note": "Giờ đã chốt sẵn trong " + ("a.xlsx (sheet 'FATE')"
                                                              if hp["code"] == "FILE" else "file")}
        with open(snapshot.SNAPSHOT_PATH, "w", encoding="utf-8") as f:
            json.dump(cu, f)
        self.mo_lai()
        lop = self.lop_dang_co()
        self.assertEqual((lop["FILE"]["nguonGio"], bool(lop["FILE"]["courseChot"])), ("KHOA", True))
        self.assertEqual((lop["MOLAI"]["nguonGio"], bool(lop["MOLAI"]["courseChot"])), ("TAY", False))

    # --- thay doi dot xuat -------------------------------------------------
    def test_ban_mot_ngay_chi_doi_lop_vuong_va_huy_duoc(self):
        self.lop("A1", [self.an], "K1", (T6, 2))
        self.lop("A2", [self.an], "K1", (T3, 2))
        self.lop("B1", [self.binh], "K1", (T3, 6))
        self.dat_nguon(A1="MAY", A2="MAY", B1="KHOA")
        truoc = self.luoi()

        pa = self.xem(self.an, khung(T2, T3, T4, T5))
        self.assertEqual([d["classCode"] for d in pa["doi"]], ["A1"])
        self.assertFalse(pa["doi"][0]["canHoi"])
        self.assertEqual(pa["trungSinhVien"], [])
        self.assertEqual(self.luoi(), truoc, "xem trước không được ghi gì")

        d = self.goi("post", "/api/manual/thay-doi/ap-dung", id=pa["id"])
        self.assertEqual(d["changedCount"], 1)
        sau = self.luoi()
        self.assertEqual({k: v for k, v in sau.items() if k != "A1"},
                         {k: v for k, v in truoc.items() if k != "A1"})
        self.assertNotEqual(sau["A1"] // SPD, T6)
        self.assertEqual(self.lop_dang_co()["A1"]["nguonGio"], "MAY")
        self.mo_lai()
        self.assertEqual(self.luoi(), sau, "mở lại phải ra đúng lịch vừa áp dụng")

        self.goi("post", "/api/manual/hoan-tac")
        self.assertEqual(self.luoi(), truoc)

    def test_gio_khoa_dang_ky_phai_hoi_truoc(self):
        sid = self.lop("A1", [self.an], "K1", (T6, 2))
        self.dat_nguon(A1="KHOA")
        pa = self.xem(self.an, khung(T2, T3))
        self.assertTrue(pa["doi"][0]["canHoi"])
        self.goi("post", "/api/manual/thay-doi/ap-dung", 409, id=pa["id"])
        self.assertEqual(self.luoi()["A1"], o(T6, 2))
        self.goi("post", "/api/manual/thay-doi/ap-dung", id=pa["id"], dongY=[sid])
        self.assertIn(self.luoi()["A1"] // SPD, (T2, T3))
        self.assertEqual(self.lop_dang_co()["A1"]["nguonGio"], "TAY")

    def test_uu_tien_doi_gio_may_xep_truoc_gio_khoa(self):
        """An chi con sang T2, dang bi Binh chiem mot lop chung. Lop cua Binh ma may xep
        thi doi; Binh ma khoa dang ky thi lop cua An van phai co cho khac hoac bao ra."""
        self.lop("A1", [self.an], "K1", (T6, 2))
        self.lop("CHUNG", [self.an, self.binh], "K2", (T2, 2))
        self.dat_nguon(A1="KHOA", CHUNG="MAY")
        pa = self.xem(self.an, khung(T2))
        self.assertEqual({d["classCode"]: d["den"] for d in pa["doi"]}, {"A1": o(T2, 6)})

    def test_giu_nguyen_lop_thi_bao_khong_con_cho(self):
        a = self.lop("A1", [self.an], "K1", (T2, 2))
        self.lop("A2", [self.an], "K2", (T6, 2))
        self.dat_nguon(A1="KHOA", A2="MAY")
        pa = self.xem(self.an, khung(T2, den=5), giuNguyen=[a])
        self.assertEqual([(d["classCode"], d["den"]) for d in pa["doi"]], [("A2", None)])
        self.goi("post", "/api/manual/thay-doi/ap-dung", id=pa["id"])
        self.assertNotIn("A2", self.luoi())

    def test_tranh_trung_sinh_vien_la_lua_chon(self):
        """An chi con sang T2, dung gio Binh day cung khoa. Mac dinh giu gio khoa dang ky
        cua Binh va bao trung sinh vien; bat uu tien thi doi gio cua Binh, co hoi."""
        self.lop("A1", [self.an], "K1", (T6, 2))
        self.lop("B1", [self.binh], "K1", (T2, 2))
        self.dat_nguon(A1="MAY", B1="KHOA")
        pa = self.xem(self.an, khung(T2, den=5))
        self.assertEqual([d["classCode"] for d in pa["doi"]], ["A1"])
        self.assertEqual(len(pa["trungSinhVien"]), 1)
        pa = self.xem(self.an, khung(T2, den=5), tranhTrungSinhVien=True)
        self.assertEqual({d["classCode"]: d["canHoi"] for d in pa["doi"]}, {"A1": False, "B1": True})
        self.assertEqual(pa["trungSinhVien"], [])

    def test_gom_ngay_va_giu_duoc_sau_khi_giai_lai(self):
        for i, ngay in enumerate((T2, T3, T4, T5)):
            self.lop(f"A{i}", [self.an], f"K{i}", (ngay, 2))
        self.dat_nguon(A0="KHOA", A1="MAY", A2="MAY", A3="MAY")
        pa = self.xem(self.an, [], soNgay=2)
        gv = pa["giangVien"][0]
        self.assertEqual((len(gv["ngayTruoc"]), len(gv["ngaySau"])), (4, 2))
        self.assertEqual(len(pa["doi"]), 2)
        self.assertIn(T2, gv["ngaySau"])
        self.goi("post", "/api/manual/thay-doi/ap-dung", id=pa["id"])
        sau = self.luoi()
        self.giai()
        self.assertEqual(self.luoi(), sau)

    def test_xem_truoc_cu_thi_khong_ap_dung(self):
        a = self.lop("A1", [self.an], "K1", (T6, 2))
        self.dat_nguon(A1="MAY")
        pa = self.xem(self.an, khung(T2))
        self.goi("post", "/api/move-lesson", sectionId=a, slot=o(T5, 2))
        self.goi("post", "/api/manual/thay-doi/ap-dung", 409, id=pa["id"])

    def test_hoc_chung_doi_ca_nhom(self):
        a = self.lop("A1", [self.an], "K1", (T6, 2))
        b = self.lop("A2", [self.an], "K2", (T6, 2))
        self.goi("post", "/api/manual/hoc-chung", sectionIds=[a, b])
        self.dat_nguon(A1="MAY", A2="MAY")
        pa = self.xem(self.an, khung(T3))
        self.goi("post", "/api/manual/thay-doi/ap-dung", id=pa["id"])
        luoi = self.luoi()
        self.assertEqual(luoi["A1"], luoi["A2"])
        self.assertEqual(luoi["A1"] // SPD, T3)

    def test_nhieu_cach_bang_nhau_thi_don_ngay_va_gan_gio_cu(self):
        self.lop("A1", [self.an], "K1", (T6, 2))
        self.lop("A2", [self.an], "K2", (T3, 2))
        self.dat_nguon(A1="MAY", A2="MAY")
        pa = self.xem(self.an, khung(T2, T3, T4, T5))
        self.assertEqual({d["classCode"]: d["den"] for d in pa["doi"]}, {"A1": o(T3, 6)})

    def test_khong_day_nguoi_chua_khai_sang_ca_toi(self):
        """An chi con sang T2, dang la gio cua Binh cung khoa. Ca tuan cua Binh con trong
        nhung chi ca toi T2 gan nhat: van phai chon ban ngay."""
        self.lop("A1", [self.an], "K1", (T6, 2))
        self.lop("B1", [self.binh], "K1", (T2, 2))
        self.lop("B2", [self.binh], "K2", (T2, 6))
        self.dat_nguon(A1="MAY", B1="MAY", B2="MAY")
        pa = self.xem(self.an, khung(T2, den=5), tranhTrungSinhVien=True)
        den = {d["classCode"]: d["den"] for d in pa["doi"]}
        self.assertEqual(sorted(den), ["A1", "B1"])
        self.assertLessEqual(den["B1"] % SPD + 4, 9)

    def test_khong_vuong_gi_thi_khong_doi_gi(self):
        self.lop("A1", [self.an], "K1", (T3, 2))
        self.dat_nguon(A1="KHOA")
        self.assertEqual(self.xem(self.an, khung(T3))["doi"], [])


if __name__ == "__main__":
    unittest.main()
