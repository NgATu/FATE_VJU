# -*- coding: utf-8 -*-
"""THAY DOI DOT XUAT cua mot giang vien: lich da xep xong, gio nguoi do bao ban them mot
ngay, hoac muon day gon trong it ngay hon.

Khac hai pha giai (scheduler_core): hai pha do tim lich TOT NHAT tu dau, con o day lich
da gui di roi nen cau hoi la "phai DONG VAO IT NHAT bao nhieu lop". Thu tu uu tien:

    1. khong lop nao mat cho
    2. it gio KHOA dang ky / nguoi dung ghim phai doi nhat (doi la phai di hoi)
    3. khong them vu trung lich sinh vien nao (tranh_trung_sv=True thi muc nay len truoc muc 2)
    4. khong day lop nao sang ca toi neu giang vien chua khai day duoc ca toi
    5. it lop phai doi gio nhat
    6. khong ai phai len them ngay, khong ai day hai co so trong mot ngay
    7. con lai: it ngay len truong nhat, roi gan gio cu nhat (de cung mot cau hoi thi ra
       cung mot phuong an)

xem_truoc() chi doc: tinh tren ban sao va giu phuong an trong STATE["thay_doi"].
ap_dung() ghi dung phuong an do, va tu choi neu luoi da khac luc xem truoc.
"""

import copy

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain import nhom_sinh_vien as nsv
from domain.availability import gio_ranh_chung
from domain.hoan_tac import dat_moc
from domain.luoi import dong_bo_ket_qua, slot_dang_hien
from domain.luu_luoi import cap_nhat_trang_thai, gio_tu_slot, luu_luoi
from domain.nguon_gio import KHOA, MAY, TAY, duoc_giu, nguon_dang_hien
from domain.pinning import mien_khi_duoc_xep_lai
from domain.teachers import sync_teacher_sections
from domain.time_rules import apply_section_time
from snapshot import save_snapshot
from state import STATE

GIAY_MOI_BUOC = 8


def _gv(s):
    return s.get("teacher_ids") or [s["teacher_id"]]


def _vi_tri(data):
    """{sid: slot} cua moi lop KHOA PHAI XEP dang nam tren luoi."""
    ra = {sid: slot_dang_hien(data, sid)
          for sid, s in data["sections"].items() if sc.khoa_phai_xep(s)}
    return {sid: slot for sid, slot in ra.items() if slot is not None}


def _cac_buoi(data, vi_tri):
    """Gom lop thanh BUOI (nhom hoc chung la mot buoi): {sid dai dien: [sid]}."""
    dai_dien = sc.dai_dien_hoc_chung(data)
    ra = {}
    for sid in sorted(vi_tri):
        ra.setdefault(dai_dien.get(sid, sid), []).append(sid)
    return {ds[0]: ds for ds in ra.values()}


def _mien(data, sids):
    """Cac khung mot buoi duoc phep nam neu xep lai: giao mien cua moi lop trong buoi."""
    p, giao = data["params"], None
    for sid in sids:
        s = data["sections"][sid]
        mien = mien_khi_duoc_xep_lai(data, sid)
        if not mien and not gio_ranh_chung(data, _gv(s))[1]:
            mien = sc.valid_starts(p["numDays"], p["slotsPerDay"], s["duration"], s["teacher_type"])
        if mien:
            mien = sc.loc_theo_khoi_buoi(mien, s["duration"], p["slotsPerDay"], sc.khoi_ca_hoc(s))
        giao = set(mien) if giao is None else giao & set(mien)
    return giao


def _ngay_len_truong(data, vi_tri):
    """{gv: {ngay: {co so}}} - buoi truc tuyen khong tinh la mot ngay phai di."""
    ra = {}
    for sid, slot in vi_tri.items():
        s = data["sections"][sid]
        if sc.hoc_truc_tuyen(s):
            continue
        for tid in _gv(s):
            ra.setdefault(tid, {}).setdefault(slot // data["params"]["slotsPerDay"], set()) \
              .add(sc.khu_vuc(s))
    return ra


def _tim(data, teacher_id, khung, so_ngay, giu_nguyen, vi_tri, tranh_trung_sv):
    """{sid: slot moi hoac None} cho moi lop, va co biet chac la it nhat khong."""
    p = data["params"]
    spd = p["slotsPerDay"]
    buoi = _cac_buoi(data, vi_tri)
    cua_buoi = {sid: u for u, ds in buoi.items() for sid in ds}
    m = cp_model.CpModel()

    x, dat, bien_sv, co_dinh_sv = {}, {}, {}, dict(
        (sid, (slot, data["sections"][sid]["duration"]))
        for sid, slot in nsv.gio_lop_khong_xep(data).items())
    gv, dur, dang_o, giu, toi = {}, {}, {}, {}, []
    for u, ds in buoi.items():
        s = data["sections"][u]
        dang_o[u], dur[u] = vi_tri[u], s["duration"]
        gv[u] = {t for sid in ds for t in _gv(data["sections"][sid])}
        giu[u] = any(duoc_giu(data, sid) for sid in ds)
        hop_khung = (teacher_id not in gv[u] or not khung
                     or all(dang_o[u] + k in khung for k in range(dur[u])))
        if giu_nguyen & set(ds):
            mien = {dang_o[u]}
        else:
            mien = _mien(data, ds) | ({dang_o[u]} if hop_khung else set())
        x[u] = {slot: m.NewBoolVar(f"x_{u}_{slot}") for slot in sorted(mien)}
        dat[u] = m.NewBoolVar(f"dat_{u}")
        m.Add(sum(x[u].values()) == dat[u])
        if not gio_ranh_chung(data, sorted(gv[u]))[1]:
            toi += [b for slot, b in x[u].items()
                    if slot != dang_o[u] and slot % spd + dur[u] > sc.TIET_CUOI_BAN_NGAY]
        for slot, b in x[u].items():
            m.AddHint(b, slot == dang_o[u])
        if x[u]:
            start = m.NewIntVarFromDomain(cp_model.Domain.FromValues(sorted(x[u])), f"start_{u}")
            for slot, b in x[u].items():
                m.Add(start == slot).OnlyEnforceIf(b)
            bien_sv[u] = (start, dat[u], dur[u], sorted(x[u]))

    # Moi nguoi mot buoi, moi phong mot buoi. Tran la so buoi DANG chong nhau o tiet do:
    # luoi co san cho trung thi khong bat nguoi dung sua ca nhung cho khong lien quan.
    phu = {u: {} for u in buoi}
    for u in buoi:
        for slot, b in x[u].items():
            for k in range(slot, slot + dur[u]):
                phu[u].setdefault(k, []).append(b)
    nguon_luc = {}
    for u in buoi:
        loai = data["sections"][u]["room_type"]
        nguon_luc.setdefault(("phong", loai), []).append(u)
        for t in gv[u]:
            nguon_luc.setdefault(("gv", t), []).append(u)
    for (kieu, ten), ds in nguon_luc.items():
        suc_chua = 1 if kieu == "gv" else (p["ltPool"] if ten == "LT" else p["labPool"])
        if len(ds) <= suc_chua:
            continue
        for k in range(p["numDays"] * spd):
            o = [b for u in ds for b in phu[u].get(k, ())]
            if o:
                dang_chong = sum(dang_o[u] <= k < dang_o[u] + dur[u] for u in ds)
                m.Add(sum(o) <= max(suc_chua, dang_chong))

    # Sinh vien: chi phat vu trung MOI, vu dang co san khong tinh cho thay doi nay.
    dang_trung = {(v["a"], v["b"]) for v in nsv.cac_vu_trung(
        data, {**{sid: g for sid, (g, _) in co_dinh_sv.items()}, **vi_tri})}
    cap = {}
    for (a, b), ten in nsv.cac_cap_can_ne(data).items():
        a2, b2 = cua_buoi.get(a, a), cua_buoi.get(b, b)
        if a2 != b2 and (a, b) not in dang_trung:
            cap[(min(a2, b2), max(a2, b2))] = ten
    trung_sv = sc._rang_buoc_nhom_sinh_vien(m, cap, bien_sv, co_dinh_sv)

    truoc = _ngay_len_truong(data, vi_tri)
    them_ngay, hai_co_so, so_ngay_di = [], [], []
    theo_gv = {}
    for u in buoi:
        s = data["sections"][u]
        if sc.hoc_truc_tuyen(s):
            continue
        for t in gv[u]:
            for slot, b in x[u].items():
                theo_gv.setdefault(t, {}).setdefault(slot // spd, {}) \
                       .setdefault(sc.khu_vuc(s), []).append(b)
    for t, theo_ngay in theo_gv.items():
        co_mat = []
        for ngay, theo_kv in theo_ngay.items():
            len_truong = m.NewBoolVar(f"ngay_{t}_{ngay}")
            co_so = []
            for i, (kv, bools) in enumerate(theo_kv.items()):
                o_day = m.NewBoolVar(f"kv_{t}_{ngay}_{i}")
                for b in bools:
                    m.AddImplication(b, o_day)
                m.AddImplication(o_day, len_truong)
                if kv is not None:
                    co_so.append(o_day)
            co_mat.append(len_truong)
            so_ngay_di.append(len_truong)
            if len(co_so) > 1 and len(truoc.get(t, {}).get(ngay, set()) - {None}) < 2:
                v = m.NewBoolVar(f"haicoso_{t}_{ngay}")
                m.Add(sum(co_so) <= 1 + v * (len(co_so) - 1))
                hai_co_so.append(v)
        them = m.NewIntVar(0, p["numDays"], f"them_{t}")
        m.Add(sum(co_mat) <= len(truoc.get(t, {})) + them)
        them_ngay.append(them)
        if t == teacher_id and so_ngay is not None:
            m.Add(sum(co_mat) <= so_ngay)

    mat_cho = [1 - dat[u] for u in buoi]
    da_doi = {u: 1 - x[u].get(dang_o[u], 0) for u in buoi}
    phai_hoi = [da_doi[u] for u in buoi if giu[u]]

    def thu_tu(*cac_muc):
        """Gop cac muc thanh mot ham muc tieu tu dien; moi muc = (tong, gia tri toi da)."""
        he_so, ham = 1, 0
        for tong, toi_da in reversed(cac_muc):
            ham += he_so * tong
            he_so *= toi_da + 1
        return ham

    hoi, trung = (sum(phai_hoi), len(buoi)), (sum(trung_sv), len(trung_sv))
    nang = thu_tu((sum(mat_cho), len(buoi)),
                  *((trung, hoi) if tranh_trung_sv else (hoi, trung)))
    nhe = thu_tu((sum(toi), len(buoi)), (sum(da_doi.values()), len(buoi)),
                 (sum(them_ngay), p["numDays"] * len(them_ngay)),
                 (sum(hai_co_so), len(hai_co_so)))
    xa_gio_cu = [abs(slot - dang_o[u]) * b for u in buoi for slot, b in x[u].items()]
    cuoi = thu_tu((sum(so_ngay_di), len(so_ngay_di)),
                  (sum(xa_gio_cu), p["numDays"] * spd * len(buoi)))

    giai = cp_model.CpSolver()
    giai.parameters.max_time_in_seconds = GIAY_MOI_BUOC
    giai.parameters.num_search_workers = 8
    chac_chan = True
    cac_buoc = (nang, nhe, cuoi)
    for i, ham in enumerate(cac_buoc):
        m.Minimize(ham)
        tt = giai.Solve(m)
        if tt not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            raise RuntimeError(f"Bộ giải trả về {giai.StatusName(tt)}.")
        chac_chan = chac_chan and tt == cp_model.OPTIMAL
        if i + 1 < len(cac_buoc):
            m.Add(ham <= int(round(giai.ObjectiveValue())))
            m.ClearHints()
            for u in buoi:
                for b in x[u].values():
                    m.AddHint(b, giai.Value(b))

    sau = {}
    for u, ds in buoi.items():
        slot = next((g for g, b in x[u].items() if giai.Value(b)), None)
        sau.update((sid, slot) for sid in ds)
    return sau, chac_chan


def _the_vu_trung(data, v):
    def ten(sid):
        s = data["sections"][sid]
        return {"sectionId": sid, "classCode": s.get("class_code"), "courseName": s.get("course_name")}
    return {"nhom": v["nhom"], "slot": v["slot"], "a": ten(v["a"]), "b": ten(v["b"])}


def xem_truoc(data, teacher_id, khung, so_ngay=None, giu_nguyen=(), tranh_trung_sv=False):
    """Phuong an doi it nhat, KHONG ghi gi. khung=[] nghia la ranh ca tuan."""
    ban_sao = copy.deepcopy(data)
    ban_sao.setdefault("manual_teacher_windows", {})[teacher_id] = list(khung)
    vi_tri = _vi_tri(data)
    sau, chac_chan = _tim(ban_sao, teacher_id, set(khung), so_ngay, set(giu_nguyen), vi_tri,
                          tranh_trung_sv)

    doi = []
    for sid in sorted(vi_tri):
        if sau[sid] == vi_tri[sid]:
            continue
        s = data["sections"][sid]
        doi.append({
            "sectionId": sid, "classCode": s.get("class_code"), "courseName": s.get("course_name"),
            "programLabel": sc.section_program_label(data, s), "cohort": s.get("cohort"),
            "teachers": [data["teachers"][t].get("name") for t in _gv(s)],
            "duration": s["duration"], "tu": vi_tri[sid], "den": sau[sid],
            "nguonGio": nguon_dang_hien(data, sid), "canHoi": duoc_giu(data, sid),
            "cuaGiangVien": teacher_id in _gv(s),
        })

    con_cho = {sid: slot for sid, slot in sau.items() if slot is not None}
    ngay_truoc, ngay_sau = _ngay_len_truong(data, vi_tri), _ngay_len_truong(data, con_cho)
    anh_huong = []
    for t in sorted({t for d in doi for t in _gv(data["sections"][d["sectionId"]])} | {teacher_id}):
        anh_huong.append({
            "teacherId": t, "name": data["teachers"][t].get("name"),
            "soLopDoi": sum(t in _gv(data["sections"][d["sectionId"]]) for d in doi),
            "ngayTruoc": sorted(ngay_truoc.get(t, {})), "ngaySau": sorted(ngay_sau.get(t, {})),
        })
    anh_huong.sort(key=lambda g: (g["teacherId"] != teacher_id, g["name"] or ""))

    khong_xep = nsv.gio_lop_khong_xep(data)
    cu = {(v["a"], v["b"]) for v in nsv.cac_vu_trung(data, {**khong_xep, **vi_tri})}
    trung = [_the_vu_trung(data, v) for v in nsv.cac_vu_trung(data, {**khong_xep, **con_cho})
             if (v["a"], v["b"]) not in cu]

    ma = (STATE["thay_doi"] or {}).get("id", 0) + 1
    STATE["thay_doi"] = {"id": ma, "teacherId": teacher_id, "khung": list(khung),
                         "soNgay": so_ngay, "viTri": vi_tri, "doi": doi}
    return {"id": ma, "doi": doi, "giangVien": anh_huong, "trungSinhVien": trung,
            "chacChan": chac_chan,
            "chuaCoGio": sum(1 for sid, s in data["sections"].items()
                             if teacher_id in _gv(s) and sc.khoa_phai_xep(s) and sid not in vi_tri)}


def ap_dung(data, ma, dong_y):
    """Ghi phuong an vua xem truoc. Tra ve (so lop doi, None) hoac (None, loi)."""
    pa = STATE["thay_doi"]
    if pa is None or pa["id"] != ma or pa["viTri"] != _vi_tri(data):
        return None, "Lịch đã đổi sau khi xem trước. Hãy xem trước lại."
    chua_hoi = [d for d in pa["doi"] if d["canHoi"] and d["sectionId"] not in dong_y]
    if chua_hoi:
        return None, (f"Còn {len(chua_hoi)} lớp có giờ khoa đăng ký hoặc người dùng ghim "
                      "chưa được đồng ý đổi.")

    teacher_id = pa["teacherId"]
    ten = data["teachers"][teacher_id].get("name")
    luu_luoi(data)
    dat_moc(f"trước khi đổi lịch của {ten}")

    data.setdefault("manual_teacher_windows", {})[teacher_id] = list(pa["khung"])
    sync_teacher_sections(data, teacher_id)
    for d in pa["doi"]:
        _doi_mot_lop(data, d["sectionId"], d["den"], f"Đổi theo thay đổi của {ten}")
    if pa["soNgay"] is not None:
        # Hai pha giai khong biet "toi da N ngay", nen gio da gom phai duoc giu lai.
        for sid, s in data["sections"].items():
            if teacher_id in _gv(s) and s.get("nguon_gio") == MAY:
                _ghim(data, sid, f"Gom lịch của {ten}")

    cap_nhat_trang_thai(data)
    dong_bo_ket_qua(data, [d["sectionId"] for d in pa["doi"]])
    save_snapshot()
    STATE["thay_doi"] = None
    return len(pa["doi"]), None


def _doi_mot_lop(data, sid, slot, ly_do):
    s = data["sections"][sid]
    giu = duoc_giu(data, sid)
    teacher = data["teachers"][s["teacher_id"]]
    STATE["overrides"].pop(sid, None)
    if slot is None:
        STATE["bo_ghim"].discard(sid)
        apply_section_time(data, sid, teacher, s["duration"], None)
        (data.get("courses", {}).get(s.get("course_id")) or {}).pop("chot", None)
        return
    gio = gio_tu_slot(data, slot, s["duration"])
    apply_section_time(data, sid, teacher, s["duration"], gio, TAY if giu else MAY)
    if not giu:
        STATE["bo_ghim"].add(sid)
        return
    _ghim(data, sid, ly_do)
    chot = (data.get("courses", {}).get(s.get("course_id")) or {}).get("chot")
    if chot:
        chot["truoc"][str(sid)] = {"day": gio["day"], "periodStart": gio["period_start"],
                                   "periodEnd": gio["period_end"], "timeAssumed": False,
                                   "nguonGio": TAY}


def _ghim(data, sid, ly_do):
    s = data["sections"][sid]
    if s["nguon_gio"] != KHOA:
        s["nguon_gio"] = TAY
    STATE["bo_ghim"].discard(sid)
    STATE["overrides"][sid] = {"slot": s["original_slot"], "reason": ly_do, "problem": None}
