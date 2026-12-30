# -*- coding: utf-8 -*-
"""LUU LUOI: chep vi tri dang hien tren luoi thanh gio chinh thuc cua tung lop.

Dung chung cho nut "Luu thoi khoa bieu" va cho viec ap dung mot thay doi dot xuat
(domain/thay_doi.py) - ca hai deu la mot lan "chot nhung gi dang thay tren man".
"""

import scheduler_core as sc
from domain.luoi import dong_bo_ket_qua, slot_dang_hien
from domain.nguon_gio import MAY, co_gio_co_dinh, khong_xep_duoc, nguon_dang_hien
from domain.time_rules import apply_section_time, overlaps
from state import STATE


def gio_tu_slot(data, slot, duration):
    day, period0 = divmod(slot, data["params"]["slotsPerDay"])
    return {"day": day, "period_start": period0 + 1, "period_end": period0 + duration}


def luu_luoi(data):
    """Ghi vi tri dang hien vao sections KEM NGUON (domain/nguon_gio.py), nen mo lai phan
    mem van biet lop nao may xep. Tra ve {savedCount, problemCount, missingCount}."""
    vi_tri = {sid: slot_dang_hien(data, sid) for sid in data["sections"]}
    nguon = {sid: nguon_dang_hien(data, sid) for sid in data["sections"]}

    da_luu = 0
    for sid, s in data["sections"].items():
        teacher = data["teachers"][s["teacher_id"]]
        slot = vi_tri[sid]
        if slot is None:
            # Lop duoc xep lai nhung khong con cho: gio cu khong con dung, giu lai la mo
            # phan mem len thay lop nam de len lop khac.
            if khong_xep_duoc(sid) and co_gio_co_dinh(s):
                apply_section_time(data, sid, teacher, s["duration"], None)
            continue
        apply_section_time(data, sid, teacher, s["duration"],
                           gio_tu_slot(data, slot, s["duration"]), nguon[sid])
        if nguon[sid] == MAY:
            STATE["bo_ghim"].add(sid)
        da_luu += 1

    dem = cap_nhat_trang_thai(data)
    dong_bo_ket_qua(data)
    return {"savedCount": da_luu, **dem}


def cap_nhat_trang_thai(data):
    """Dat lai schedule_status cho TOAN BO lop: problem / missing / scheduled."""
    theo_gv = {}
    for s in data["sections"].values():
        if co_gio_co_dinh(s):
            theo_gv.setdefault(s["teacher_id"], []).append(s)

    trung = set()
    for nhom in theo_gv.values():
        for i, a in enumerate(nhom):
            for b in nhom[i + 1:]:
                # HOC CHUNG: hai lop cung nhom la MOT buoi, cung gio la DUNG Y.
                if sc.cung_nhom_hoc_chung(data, a["id"], b["id"]):
                    continue
                if overlaps(a["original_slot"], a["duration"], b["original_slot"], b["duration"]):
                    trung |= {a["id"], b["id"]}

    dem = {"problemCount": 0, "missingCount": 0}
    for sid, s in data["sections"].items():
        if sid in trung:
            s["schedule_status"] = "problem"
            dem["problemCount"] += 1
        elif not co_gio_co_dinh(s):
            s["schedule_status"] = "missing"
            dem["missingCount"] += 1
        else:
            s["schedule_status"] = "scheduled"
    return dem
