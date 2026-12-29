# -*- coding: utf-8 -*-
"""THAY DOI DOT XUAT cua mot giang vien: xem truoc roi moi ap dung (domain/thay_doi.py)."""

from flask import Blueprint, jsonify, request

from api.common import can_du_lieu, loi, tra_du_lieu
from domain.availability import parse_availability_slots
from domain.thay_doi import ap_dung, xem_truoc

bp = Blueprint("thay_doi", __name__)


@bp.post("/api/manual/teacher/<int:teacher_id>/thay-doi/xem-truoc")
@can_du_lieu
def api_thay_doi_xem_truoc(data, teacher_id):
    """Body: {availability: [slot], soNgay: int|null, giuNguyen: [sectionId],
    tranhTrungSinhVien: bool}."""
    if teacher_id not in data["teachers"]:
        return loi(f"Không tìm thấy giảng viên id={teacher_id}.")
    body = request.get_json(force=True)
    khung, err = parse_availability_slots(data, body)
    if err:
        return loi(err)
    try:
        so_ngay = None if body.get("soNgay") in (None, "") else int(body["soNgay"])
        giu_nguyen = [int(x) for x in body.get("giuNguyen") or []]
    except (TypeError, ValueError):
        return loi("Số ngày và danh sách lớp giữ nguyên phải là số nguyên.")
    if so_ngay is not None and not 1 <= so_ngay <= data["params"]["numDays"]:
        return loi(f"Số ngày tối đa phải từ 1 đến {data['params']['numDays']}.")
    return jsonify(xem_truoc(data, teacher_id, khung, so_ngay, giu_nguyen,
                             bool(body.get("tranhTrungSinhVien"))))


@bp.post("/api/manual/thay-doi/ap-dung")
@can_du_lieu
def api_thay_doi_ap_dung(data):
    """Body: {id, dongY: [sectionId]} - dongY la cac gio da giu ma nguoi dung cho doi."""
    body = request.get_json(force=True)
    try:
        ma, dong_y = int(body["id"]), {int(x) for x in body.get("dongY") or []}
    except (KeyError, TypeError, ValueError):
        return loi("Thiếu hoặc sai mã phương án.")
    so, err = ap_dung(data, ma, dong_y)
    if err:
        return loi(err, 409)
    return tra_du_lieu(data, changedCount=so)
