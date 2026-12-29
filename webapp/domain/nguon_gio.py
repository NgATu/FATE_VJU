# -*- coding: utf-8 -*-
"""NGUON GIO: gio cua mot lop do AI dat ra. Quyet dinh lan giai sau duoc doi hay khong.

    KHOA  khoa/giang vien da dang ky (doc tu file Excel)      -> GIU
    TAY   giao vu tu dat: go o form, keo-tha, chot hoc phan   -> GIU
    MAY   he thong xep roi giao vu bam "Luu"                  -> lan giai sau duoc xep lai

VI SAO CAN: "Luu thoi khoa bieu" ghi vi tri tren luoi vao chinh cho luu gio dang ky.
Khong ghi kem nguon thi mo lai phan mem la khong con phan biet duoc hai thu: moi gio
may xep deu bi coi la da cam ket voi giang vien, bi khoa, va khi co thay doi dot xuat
thi khong biet lop nao doi duoc, lop nao phai hoi truoc.

Nguon nam o section["nguon_gio"], chi co nghia khi lop co gio co dinh (time_assumed
False). Ghi qua time_rules.apply_section_time - ham do tu choi ghi gio ma khong khai
nguon. Lop MAY luon nam trong STATE["bo_ghim"]: do la co che san co de ca hai pha giai
coi lop la "duoc xep lai" (xem domain/pinning.tam_bo_ghim).
"""

from state import STATE

KHOA, TAY, MAY = "KHOA", "TAY", "MAY"
TAT_CA = (KHOA, TAY, MAY)

NHAN = {KHOA: "Khoa đăng ký", TAY: "Người dùng ghim", MAY: "Máy xếp"}

GHI_CHU_CHOT_KHI_MO_LAI = "Giờ đã chốt sẵn trong file"


def co_gio_co_dinh(s):
    return not s.get("time_assumed") and s.get("original_slot") is not None


def nguon_dang_hien(data, sid):
    """Nguon cua gio DANG HIEN tren luoi, ke ca phan chua bam Luu."""
    s = data["sections"][sid]
    ov = STATE["overrides"].get(sid)
    if ov and ov.get("slot") is not None:
        if co_gio_co_dinh(s) and ov["slot"] == s["original_slot"] and s.get("nguon_gio") == KHOA:
            return KHOA
        return TAY
    if sid in STATE["bo_ghim"] or not co_gio_co_dinh(s):
        return MAY
    return s["nguon_gio"]


def duoc_giu(data, sid):
    """Gio nay la quyet dinh cua con nguoi -> khong duoc doi neu chua hoi."""
    return nguon_dang_hien(data, sid) != MAY


def khong_xep_duoc(sid):
    """Lan giai gan nhat da thu va khong tim duoc cho cho lop nay."""
    return any(u["id"] == sid
               for res in (STATE["guestResult"], STATE["residentResult"])
               for u in (res or {}).get("unplaced") or [])


def bo_sung_cho_ban_cu(data):
    """Du lieu luu truoc khi co nguon_gio: suy lai nguon, goi bao nhieu lan cung ra mot ket qua.

    Hoc phan chot luc NAP FILE co ghi ten file trong `note`, nen gio do chac chan la
    KHOA. Hoc phan bi chot luc MO LAI phan mem thi ghi chu khong co ten file: cai chot do
    khong ai bam, phai go. Gio cua nhung lop con lai khong biet cua ai nen coi la TAY -
    giu lai va hoi truoc khi doi, an toan hon la tu y xep lai."""
    chua_co = [s for s in data["sections"].values()
               if co_gio_co_dinh(s) and s.get("nguon_gio") not in TAT_CA]
    if not chua_co:
        return
    courses = data.get("courses") or {}
    for hp in courses.values():
        chot = hp.get("chot")
        if chot and chot.get("tuFile") and chot.get("note") == GHI_CHU_CHOT_KHI_MO_LAI:
            hp.pop("chot")
    for hp in courses.values():
        chot = hp.get("chot") or {}
        for cu in (chot.get("truoc") or {}).values():
            if not cu.get("timeAssumed"):
                cu.setdefault("nguonGio", KHOA if chot.get("tuFile") else TAY)
    for s in chua_co:
        chot = (courses.get(s.get("course_id")) or {}).get("chot") or {}
        s["nguon_gio"] = KHOA if chot.get("tuFile") else TAY
