import { useMemo, useState } from "react";
import { ArrowLeft, ArrowRight, Check, TriangleAlert } from "lucide-react";
import { useAppData } from "../../context/AppDataContext";
import { slotRangeLabel } from "../../adapters/crossConflictAnalysis";
import { NGUON_GIO_META } from "../../adapters/nguonGio";
import SubmissionWindowGrid from "../submissions/SubmissionWindowGrid";
import { Notice } from "@/components/shared/notice";
import { Pill } from "@/components/shared/pill";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect } from "@/components/ui/native-select";
import { cn } from "@/lib/utils";

// Tiet duoc bat san cho mot ngay: 2-9. Tiet 1 va ca toi chi vao khung khi giao vu tu
// tick, hoac khi giang vien dang day dung luc do.
const TIET_MAC_DINH = [1, 2, 3, 4, 5, 6, 7, 8];
const NGAY_MAC_DINH = 5; // thu 2 - thu 6

const tenNgay = (d) => (d === 6 ? "CN" : `T${d + 2}`);
const maLop = (l) => l.classCode || `#${l.sectionId}`;

/** Cac tiet giang vien DANG day theo luoi hien tai, ke ca gio may xep chua luu. */
function tietDangDay(teacherId, ...ketQua) {
  const slots = new Set();
  for (const l of ketQua.flatMap((r) => r?.lessons ?? [])) {
    if (!(l.teacherIds?.length ? l.teacherIds : [l.teacherId]).includes(teacherId)) continue;
    for (let k = 0; k < (l.duration || 1); k++) slots.add(l.slot + k);
  }
  return [...slots].sort((a, b) => a - b);
}

/**
 * THAY DOI DOT XUAT cua mot giang vien sau khi lich da xep: bao ban them mot ngay, hoac
 * muon day gon trong it ngay hon. Khai thay doi -> xem lop nao doi, ai bi anh huong ->
 * ap dung. Chua bam "Áp dụng" thi lich khong doi gi.
 */
export default function ThayDoiDialog({ teacher, onClose }) {
  const {
    data, guestResult, residentResult, loading, doXemTruocThayDoi, doApDungThayDoi,
  } = useAppData();
  const spd = data.slotsPerDay;
  const soNgayTrongTuan = Math.min(data.numDays, teacher.type === "GUEST" ? 6 : 5);

  const dangDay = useMemo(
    () => tietDangDay(teacher.id, guestResult, residentResult),
    [teacher.id, guestResult, residentResult],
  );
  const numDays = Math.max(soNgayTrongTuan, ...dangDay.map((s) => Math.floor(s / spd) + 1));

  const khungNgay = (d) => {
    const cuaNgay = (ds) => ds.filter((s) => Math.floor(s / spd) === d);
    const daKhai = cuaNgay(teacher.availabilitySlots ?? []);
    const nen = daKhai.length > 0 ? daKhai : TIET_MAC_DINH.map((t) => d * spd + t);
    return [...new Set([...nen, ...cuaNgay(dangDay)])];
  };

  // `nap` la thu day XUONG luoi, `khung` la thu luoi bao LEN: chi doi `nap` khi bam nut
  // ngay, vi luoi ve lai tu dau moi lan `nap` doi.
  const [nap, setNap] = useState(() => {
    if (teacher.availabilitySlots?.length) return teacher.availabilitySlots;
    const ngay = new Set([
      ...Array.from({ length: NGAY_MAC_DINH }, (_, d) => d),
      ...dangDay.map((s) => Math.floor(s / spd)),
    ]);
    return [...ngay].flatMap(khungNgay);
  });
  const [khung, setKhung] = useState(nap);
  const [soNgay, setSoNgay] = useState("");
  const [giuNguyen, setGiuNguyen] = useState([]); // cac dong `doi` nguoi dung khong cho doi
  const [tranhTrung, setTranhTrung] = useState(false);
  const [phuongAn, setPhuongAn] = useState(null);
  const [dongY, setDongY] = useState(() => new Set());
  const [loiHien, setLoiHien] = useState(null);

  const ngayDuoc = new Set(khung.map((s) => Math.floor(s / spd)));

  const batTatNgay = (d) => {
    const conLai = khung.filter((s) => Math.floor(s / spd) !== d);
    const moi = ngayDuoc.has(d) ? conLai : [...conLai, ...khungNgay(d)];
    setNap(moi);
    setKhung(moi);
  };

  const xemTruoc = async (giu = giuNguyen, tranh = tranhTrung) => {
    setLoiHien(null);
    try {
      const pa = await doXemTruocThayDoi(teacher.id, {
        availability: khung,
        soNgay: soNgay === "" ? null : Number(soNgay),
        giuNguyen: giu.map((l) => l.sectionId),
        tranhTrungSinhVien: tranh,
      });
      setPhuongAn(pa);
      setGiuNguyen(giu);
      setTranhTrung(tranh);
      setDongY(new Set());
    } catch (err) {
      setLoiHien(err.message);
    }
  };

  const apDung = async () => {
    setLoiHien(null);
    try {
      await doApDungThayDoi(phuongAn.id, [...dongY], teacher.nameRaw || teacher.name);
      onClose();
    } catch (err) {
      setLoiHien(err.message);
    }
  };

  const suaLai = () => {
    setPhuongAn(null);
    setGiuNguyen([]);
    setTranhTrung(false);
    setNap(khung);
    setLoiHien(null);
  };

  const conPhaiHoi = (phuongAn?.doi ?? []).filter((l) => l.canHoi && !dongY.has(l.sectionId));

  return (
    <Dialog open onOpenChange={(o) => !o && !loading && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>Có thay đổi — {teacher.nameRaw || teacher.name}</DialogTitle>
          <DialogDescription>
            {phuongAn ? "Lịch chưa đổi cho tới khi bấm Áp dụng." : "Bỏ chọn ngày giảng viên không dạy được."}
          </DialogDescription>
        </DialogHeader>

        {phuongAn == null ? (
          <KhaiThayDoi
            numDays={numDays}
            spd={spd}
            nap={nap}
            dangDay={dangDay}
            ngayDuoc={ngayDuoc}
            onBatTatNgay={batTatNgay}
            onKhung={setKhung}
            soNgay={soNgay}
            onSoNgay={setSoNgay}
            loading={loading}
          />
        ) : (
          <PhuongAn
            pa={phuongAn}
            spd={spd}
            dongY={dongY}
            onDongY={setDongY}
            giuNguyen={giuNguyen}
            onGiuNguyen={(ds) => xemTruoc(ds)}
            tranhTrung={tranhTrung}
            onTranhTrung={(v) => xemTruoc(giuNguyen, v)}
            loading={loading}
          />
        )}

        {loiHien && (
          <Notice tone="red" icon={TriangleAlert}>
            {loiHien}
          </Notice>
        )}

        <DialogFooter>
          {phuongAn == null ? (
            <>
              <Button variant="outline" onClick={onClose} disabled={loading}>
                Hủy
              </Button>
              <Button onClick={() => xemTruoc()} disabled={loading || khung.length === 0}>
                {loading ? "Đang tìm…" : "Xem trước"}
                <ArrowRight className="size-4" />
              </Button>
            </>
          ) : (
            <>
              <Button variant="outline" onClick={suaLai} disabled={loading}>
                <ArrowLeft className="size-4" />
                Sửa lại
              </Button>
              <Button onClick={apDung} disabled={loading || conPhaiHoi.length > 0}>
                <Check className="size-4" />
                {loading
                  ? "Đang xử lý…"
                  : conPhaiHoi.length > 0
                    ? `Còn ${conPhaiHoi.length} lớp chưa đồng ý`
                    : "Áp dụng và lưu"}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function KhaiThayDoi({
  numDays, spd, nap, dangDay, ngayDuoc, onBatTatNgay, onKhung, soNgay, onSoNgay, loading,
}) {
  const [chiTiet, setChiTiet] = useState(false);
  const soTiet = (d) => dangDay.filter((s) => Math.floor(s / spd) === d).length;

  return (
    <div className="space-y-4 text-sm">
      <div className="flex flex-wrap gap-2">
        {Array.from({ length: numDays }, (_, d) => {
          const duoc = ngayDuoc.has(d);
          return (
            <button
              key={d}
              type="button"
              disabled={loading}
              aria-pressed={duoc}
              onClick={() => onBatTatNgay(d)}
              className={cn(
                "min-w-20 flex-1 rounded-lg border px-2 py-2 text-center transition-colors",
                duoc
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-800"
                  : "border-red-500/30 bg-red-500/10 text-red-700",
              )}
            >
              <span className="block font-semibold">{tenNgay(d)}</span>
              <span className="block text-xs">{duoc ? "dạy được" : "không dạy"}</span>
              <span className="block text-xs opacity-75 tabular-nums">
                {soTiet(d) > 0 ? `đang dạy ${soTiet(d)} tiết` : "đang trống"}
              </span>
            </button>
          );
        })}
      </div>

      <label className="flex items-center gap-3">
        <span>Số ngày dạy tối đa</span>
        <NativeSelect value={soNgay} onChange={(e) => onSoNgay(e.target.value)} disabled={loading}>
          <option value="">Không giới hạn</option>
          {Array.from({ length: numDays }, (_, i) => (
            <option key={i} value={i + 1}>{i + 1} ngày</option>
          ))}
        </NativeSelect>
      </label>

      <div>
        <button
          type="button"
          className="text-muted-foreground hover:text-foreground text-xs font-medium underline"
          aria-expanded={chiTiet}
          onClick={() => setChiTiet(!chiTiet)}
        >
          {chiTiet ? "Ẩn khung theo tiết" : "Chỉnh theo từng tiết"}
        </button>
        <div className={cn("mt-2", !chiTiet && "hidden")}>
          <SubmissionWindowGrid
            numDays={numDays}
            slotsPerDay={spd}
            initialSlots={nap}
            teachingSlots={dangDay}
            saving={loading}
            onChange={onKhung}
          />
        </div>
      </div>
    </div>
  );
}

function PhuongAn({
  pa, spd, dongY, onDongY, giuNguyen, onGiuNguyen, tranhTrung, onTranhTrung, loading,
}) {
  const matCho = pa.doi.filter((l) => l.den == null);
  const datDongY = (sid, co) => {
    const moi = new Set(dongY);
    if (co) moi.add(sid);
    else moi.delete(sid);
    onDongY(moi);
  };

  return (
    <div className="space-y-4 text-sm">
      {pa.doi.length === 0 && (
        <Notice tone="emerald" icon={Check}>
          Không lớp nào phải đổi giờ.
        </Notice>
      )}
      {matCho.length > 0 && (
        <Notice tone="red" icon={TriangleAlert}>
          {matCho.length} lớp không còn chỗ: {matCho.map(maLop).join(", ")}. Áp dụng thì các lớp này
          thành chưa có giờ.
        </Notice>
      )}
      {!pa.chacChan && (
        <Notice tone="amber" icon={TriangleAlert}>
          Hết thời gian tìm, có thể còn cách đổi ít lớp hơn.
        </Notice>
      )}

      {pa.doi.length > 0 && (
        <section className="space-y-1.5">
          <h4 className="font-semibold">Lớp đổi giờ ({pa.doi.length})</h4>
          <div className="divide-y rounded-lg border">
            {pa.doi.map((l) => {
              const nguon = NGUON_GIO_META[l.nguonGio];
              return (
                <div key={l.sectionId} className="space-y-1.5 px-3 py-2">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <span className="font-medium">{maLop(l)}</span>
                    <span className="min-w-0">{l.courseName}</span>
                    <span className="text-muted-foreground text-xs">
                      {[l.programLabel, l.cohort, l.teachers.join(", ")].filter(Boolean).join(" · ")}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                    <span className="tabular-nums">
                      <span className="text-muted-foreground line-through">
                        {slotRangeLabel(l.tu, l.duration, spd)}
                      </span>
                      {" → "}
                      <strong className={l.den == null ? "text-red-700" : undefined}>
                        {l.den == null ? "chưa có giờ" : slotRangeLabel(l.den, l.duration, spd)}
                      </strong>
                    </span>
                    <Pill tone={nguon.tone}>{nguon.label}</Pill>
                    <span className="ml-auto inline-flex items-center gap-3">
                      {l.canHoi && (
                        <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium">
                          <Checkbox
                            checked={dongY.has(l.sectionId)}
                            disabled={loading}
                            onCheckedChange={(co) => datDongY(l.sectionId, co === true)}
                          />
                          Đồng ý đổi
                        </label>
                      )}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={loading}
                        onClick={() => onGiuNguyen([...giuNguyen, l])}
                      >
                        Giữ nguyên giờ cũ
                      </Button>
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {giuNguyen.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-muted-foreground text-xs">Đang giữ nguyên:</span>
          {giuNguyen.map((l) => (
            <Button
              key={l.sectionId}
              type="button"
              variant="outline"
              size="sm"
              disabled={loading}
              aria-label={`Cho đổi lại lớp ${maLop(l)}`}
              onClick={() => onGiuNguyen(giuNguyen.filter((x) => x.sectionId !== l.sectionId))}
            >
              {maLop(l)} ×
            </Button>
          ))}
        </div>
      )}

      {pa.doi.length > 0 && (
        <section className="space-y-1.5">
          <h4 className="font-semibold">Giảng viên bị ảnh hưởng ({pa.giangVien.length})</h4>
          <div className="divide-y rounded-lg border">
            {pa.giangVien.map((g) => {
              const lech = g.ngaySau.length - g.ngayTruoc.length;
              return (
                <div key={g.teacherId} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-1.5">
                  <span className="font-medium">{g.name}</span>
                  <span className="text-muted-foreground text-xs">{g.soLopDoi} lớp đổi giờ</span>
                  <span className="ml-auto text-xs tabular-nums">
                    {g.ngayTruoc.map(tenNgay).join(", ") || "—"} → {g.ngaySau.map(tenNgay).join(", ") || "—"}
                  </span>
                  {lech !== 0 && (
                    <Pill tone={lech > 0 ? "amber" : "emerald"}>
                      {lech > 0 ? `thêm ${lech} ngày` : `bớt ${-lech} ngày`}
                    </Pill>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {pa.trungSinhVien.length > 0 && (
        <section className="space-y-1.5">
          <h4 className="font-semibold">Trùng lịch sinh viên mới ({pa.trungSinhVien.length})</h4>
          <div className="divide-y rounded-lg border border-amber-500/30 bg-amber-500/5 text-xs">
            {pa.trungSinhVien.map((v) => (
              <div key={`${v.a.sectionId}-${v.b.sectionId}`} className="px-3 py-1.5">
                <strong>{maLop(v.a)}</strong> và <strong>{maLop(v.b)}</strong> cùng giờ
                <span className="text-muted-foreground"> · {v.nhom}</span>
              </div>
            ))}
          </div>
        </section>
      )}
      {(pa.trungSinhVien.length > 0 || tranhTrung) && (
        <label className="inline-flex cursor-pointer items-center gap-2">
          <Checkbox
            checked={tranhTrung}
            disabled={loading}
            onCheckedChange={(co) => onTranhTrung(co === true)}
          />
          Ưu tiên tránh trùng lịch sinh viên, dù phải đổi thêm lớp
        </label>
      )}
    </div>
  );
}
