"""
ASME B31.8 Pipeline Designer — 2D Ölçekli Kesit SVG Üretici.

Amaç: Plotly bağımlılığı olmadan, tarayıcıda hoversız anlaşılabilen, ölçekli ve
kendi kendine yeten (inline-stil) bir mühendislik kesiti ve gömülü hesap özeti
(HUD) üretmek.

Geometri, alan telafisi (Appendix F / Fig. I-1.1-1) kesit görünümüdür:
ana hat (header) boyuna kesiti, üst duvar açıklığı (d_hole), branşman borusu
(açılı bağlantılarda gerçek β eğimli), seçilen fitting profili (Weldolet/Sockolet/
Welding Tee/Pad/Split Tee/Saddle/Fabricated), kaynak metali (A3) ve A1/A2/A4
fazlalık bölgeleri renk kodlu olarak çizilir.

Mühendislik hesabı bu modülde YAPILMAZ: `ar` (analysis_results) içindeki hazır
değerler yalnızca okunup etiketlenir.
"""

import math
from html import escape
from typing import Any, Dict, List, Optional, Tuple

Point = Tuple[float, float]

# Renk paleti (A bölgeleri + nötr çelik + ölçü)
_C_STEEL_FILL = "#E2E8F0"
_C_STEEL_STROKE = "#475569"
_C_A1_FILL = "#BFDBFE"
_C_A1_STROKE = "#1D4ED8"
_C_A2_FILL = "#BBF7D0"
_C_A2_STROKE = "#15803D"
_C_A3_FILL = "#FED7AA"
_C_A3_STROKE = "#EA580C"
_C_A4_FILL = "#E9D5FF"
_C_A4_STROKE = "#7E22CE"
_C_FIT_FILL = "#FEF3C7"
_C_FIT_STROKE = "#B45309"
_C_TEE_FILL = "#DBEAFE"
_C_TEE_STROKE = "#1D4ED8"
_C_HT_FILL = "#FECACA"
_C_HT_STROKE = "#DC2626"
_C_DIM = "#475569"
_C_DIM_FAINT = "#94A3B8"
_C_TEXT = "#0F172A"


class _Fig:
    """World koordinatlarında (mm, y-yukarı) eleman toplar; sonra px'e çevirir."""

    def __init__(self) -> None:
        self.shapes: List[Dict[str, Any]] = []
        self.minx = self.miny = float("inf")
        self.maxx = self.maxy = float("-inf")

    # -- bounds --
    def _touch(self, pts: List[Point]) -> None:
        for x, y in pts:
            if x < self.minx:
                self.minx = x
            if x > self.maxx:
                self.maxx = x
            if y < self.miny:
                self.miny = y
            if y > self.maxy:
                self.maxy = y

    # -- primitives (world) --
    def poly(self, pts: List[Point], fill: str, stroke: str, sw: float = 1.2, dash: Optional[str] = None) -> None:
        self._touch(pts)
        self.shapes.append({"k": "poly", "pts": pts, "fill": fill, "stroke": stroke, "sw": sw, "dash": dash})

    def polyline(self, pts: List[Point], stroke: str, sw: float = 1.2, dash: Optional[str] = None) -> None:
        self._touch(pts)
        self.shapes.append({"k": "polyline", "pts": pts, "stroke": stroke, "sw": sw, "dash": dash})

    def line(self, a: Point, b: Point, color: str, sw: float = 1.2, dash: Optional[str] = None) -> None:
        self._touch([a, b])
        self.shapes.append({"k": "line", "a": a, "b": b, "color": color, "sw": sw, "dash": dash})

    def circle(self, c: Point, r: float, fill: str, stroke: str = "none", sw: float = 1.0) -> None:
        self._touch([(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)])
        self.shapes.append({"k": "circle", "c": c, "r": r, "fill": fill, "stroke": stroke, "sw": sw})

    def text(self, p: Point, s: str, size: float = 10.5, fill: str = _C_TEXT,
             anchor: str = "middle", weight: Optional[str] = None,
             dx: float = 0.0, dy: float = 0.0) -> None:
        self._touch([p])
        self.shapes.append({"k": "text", "p": p, "s": s, "size": size, "fill": fill,
                            "anchor": anchor, "weight": weight, "dx": dx, "dy": dy})

    def arrow(self, tip: Point, dirn: Point, size: float = 6.5, color: str = _C_DIM) -> None:
        """World uç noktası + dışa bakan birim yön ile px sabit boyutlu ok ucu."""
        self.shapes.append({"k": "arrow", "tip": tip, "dirn": dirn, "size": size, "color": color})

    # -- dimension helper --
    def dim(self, p0: Point, p1: Point, offset: Point, label: str, color: str = _C_DIM,
            anchor: str = "middle", dx: float = 0.0, dy: float = 0.0, size: float = 10.5) -> None:
        a = (p0[0] + offset[0], p0[1] + offset[1])
        b = (p1[0] + offset[0], p1[1] + offset[1])
        self.line(p0, a, _C_DIM_FAINT, 0.8)
        self.line(p1, b, _C_DIM_FAINT, 0.8)
        self.line(a, b, color, 1.3)
        dx_, dy_ = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx_, dy_) or 1.0
        ux, uy = dx_ / L, dy_ / L
        self.arrow(a, (-ux, -uy), color=color)
        self.arrow(b, (ux, uy), color=color)
        mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        self.text(mid, label, size=size, fill=color, anchor=anchor, dx=dx, dy=dy, weight="600")


def _n(v: Any, nd: int = 0) -> str:
    try:
        fv = float(v)
        if not math.isfinite(fv):
            return "-"
        return f"{fv:.{nd}f}"
    except (TypeError, ValueError):
        return "-"


def _render_calc_hud(
    svg_w: float,
    hud_y: float,
    ar: Dict[str, Any],
    fitting_type: Optional[str],
    pad_props: Dict[str, Any],
    is_sleeve: bool,
    is_saddle: bool,
    is_olet: bool,
    is_welding_tee: bool,
) -> Tuple[List[str], float]:
    """Fitting tipine göre gömülü SVG hesap özeti kartı (saf biçimlendirme)."""
    parts: List[str] = []
    ft_label = fitting_type or "FABRICATED BRANCH (Takviyesiz)"
    is_exempt = bool(ar.get("is_exempt", False))
    need_reinf = bool(ar.get("Need_Reinf", False))
    overall_pass = ar.get("overall_pass")
    ht = ar.get("hot_tap") if isinstance(ar.get("hot_tap"), dict) and ar.get("hot_tap") else None
    st_info = ar.get("split_tee") if isinstance(ar.get("split_tee"), dict) and ar.get("split_tee") else None

    if is_exempt and (overall_pass is None or overall_pass is True):
        badge_text = "MUAF / STANDART ÜRÜN"
        badge_bg, badge_fg, border_col = "#DBEAFE", "#1D4ED8", "#93C5FD"
    elif overall_pass is False or (overall_pass is None and need_reinf):
        badge_text = "YETERSİZ / KONTROL"
        badge_bg, badge_fg, border_col = "#FEE2E2", "#B91C1C", "#FCA5A5"
    elif ar.get("branch_angle_warning") == "INDIVIDUAL_STUDY_REQUIRED":
        badge_text = "KOŞULLU (β<85°)"
        badge_bg, badge_fg, border_col = "#FEF3C7", "#B45309", "#FCD34D"
    else:
        badge_text = "UYGUN / PASS"
        badge_bg, badge_fg, border_col = "#DCFCE7", "#15803D", "#86EFAC"

    hud_x = 18.0
    hud_w = max(320.0, svg_w - 36.0)
    hud_h = 104.0 if ht else 84.0

    parts.append(
        f'<rect x="{hud_x:.1f}" y="{hud_y:.1f}" width="{hud_w:.1f}" height="{hud_h:.1f}" '
        f'rx="8" fill="#F8FAFC" stroke="{border_col}" stroke-width="1.2"/>'
    )
    # Üst şerit: Fitting adı + Durum rozeti
    parts.append(
        f'<text x="{hud_x + 12:.1f}" y="{hud_y + 18:.1f}" font-size="11" font-weight="700" '
        f'fill="{_C_TEXT}">Seçili Fitting: {escape(ft_label)}</text>'
    )
    bw = max(125.0, len(badge_text) * 6.5 + 16.0)
    bx = hud_x + hud_w - bw - 10.0
    parts.append(
        f'<rect x="{bx:.1f}" y="{hud_y + 5:.1f}" width="{bw:.1f}" height="18" rx="9" '
        f'fill="{badge_bg}" stroke="{border_col}" stroke-width="0.9"/>'
    )
    parts.append(
        f'<text x="{bx + bw / 2:.1f}" y="{hud_y + 17.5:.1f}" text-anchor="middle" '
        f'font-size="9.5" font-weight="700" fill="{badge_fg}">{escape(badge_text)}</text>'
    )

    # Satır 1: Barlow & Gerilme özeti (varsa)
    p_mpa = ar.get("P_MPa")
    sr = ar.get("Stress_Ratio")
    d_rat = ar.get("d_ratio")
    t_h = ar.get("t_h_mm")
    t_b = ar.get("t_b_mm")
    sif = ar.get("sif") if isinstance(ar.get("sif"), dict) else {}
    row1_items = [
        f"P={_n(p_mpa, 2)} MPa" if p_mpa is not None else None,
        f"SR={_n(float(sr) * 100.0, 1)}%" if isinstance(sr, (int, float)) else None,
        f"d/D={_n(d_rat, 3)}" if d_rat is not None else None,
        f"t_req(h/b)={_n(t_h, 2)}/{_n(t_b, 2)} mm" if t_h is not None and t_b is not None else None,
        f"SIF(ii/io)={_n(sif.get('ii'), 2)}/{_n(sif.get('io'), 2)}" if sif else None,
    ]
    row1 = " · ".join(x for x in row1_items if x) or "Hesap özeti hazır değerlerden okunur"
    parts.append(
        f'<text x="{hud_x + 12:.1f}" y="{hud_y + 38:.1f}" font-size="10" fill="#334155">{escape(row1)}</text>'
    )

    # Satır 2: Fitting tipine özel hesap satırı + A_req / A_avail çubuğu
    a_req = float(ar.get("A_req", 0.0) or 0.0)
    a_avail = float(ar.get("A_avail", 0.0) or 0.0)
    missing = float(ar.get("Missing", 0.0) or 0.0)
    w_p = float(ar.get("W_p", 0.0) or 0.0)
    min_w = ar.get("min_welds") if isinstance(ar.get("min_welds"), dict) else {}

    if is_exempt:
        clause_txt = "MSS SP-97 / Para 831.4.2(k)" if is_olet else "ASME B31.8 Para 831.4.2(a)/(b) Wrought Tee"
        row2 = (
            f"Muafiyet: {clause_txt} | d_hole={_n(ar.get('d_hole'), 1)} mm | "
            f"L_eff={_n(ar.get('L_eff'), 1)} mm"
        )
    elif is_sleeve or st_info is not None:
        t_slv = (st_info or {}).get("T_sleeve_mm", pad_props.get("T_pad"))
        l_slv = (st_info or {}).get("sleeve_length_mm", pad_props.get("D_pad"))
        press_lbl = "Basınçlı 831.4.2(j)" if (st_info or {}).get("sleeve_pressure_containing") else "Takviye (Appendix F)"
        row2 = (
            f"{press_lbl} | A1=0 (Note 1) | A_req={_n(a_req, 0)} vs A_avail={_n(a_avail, 0)} mm² | "
            f"T_s={_n(t_slv, 1)} mm · L_s={_n(l_slv, 0)} mm"
        )
    else:
        pct = (a_avail / a_req * 100.0) if a_req > 1e-6 else 100.0
        row2 = (
            f"Alan Telafisi: A_req={_n(a_req, 0)} mm² vs A_avail={_n(a_avail, 0)} mm² (%{pct:.0f})"
            + (f" | W_p={_n(w_p, 1)} mm" if w_p > 0 else "")
            + (f" | Min W1={_n(min_w.get('w_inner_min'), 1)} mm" if min_w.get("w_inner_min") else "")
            + (f" | Eksik={_n(missing, 0)} mm²" if missing > 0 else "")
        )

    parts.append(
        f'<text x="{hud_x + 12:.1f}" y="{hud_y + 56:.1f}" font-size="10" font-weight="600" '
        f'fill="#0F172A">{escape(row2)}</text>'
    )

    # Sağ alt mini A_avail / A_req doluluk çubuğu (muaf değilse ve A_req > 0 ise)
    if (not is_exempt) and a_req > 1e-6:
        bar_w = min(150.0, max(70.0, hud_w * 0.2))
        bar_x = hud_x + hud_w - bar_w - 12.0
        bar_y = hud_y + 66.0
        ratio = max(0.0, min(1.0, a_avail / a_req))
        fill_col = "#16A34A" if a_avail >= a_req else "#DC2626"
        parts.append(
            f'<rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="7" rx="3.5" fill="#E2E8F0"/>'
        )
        parts.append(
            f'<rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_w * ratio:.1f}" height="7" rx="3.5" fill="{fill_col}"/>'
        )

    # Satır 3: Hot Tap P_safe / t_eff / d_pen (varsa)
    if ht:
        ht_pass = ht.get("pass")
        if ht_pass is True:
            ht_col, ht_stat = "#15803D", "PASS"
        elif ht_pass is False:
            ht_col, ht_stat = "#DC2626", "FAIL"
        else:
            ht_col, ht_stat = "#64748B", "N/A"
        t_eff_val = ht.get("t_effective_mm") if ht.get("t_effective_mm") is not None else ht.get("t_eff_mm")
        d_pen_val = ht.get("d_penetration_mm") if ht.get("d_penetration_mm") is not None else ht.get("d_pen_mm")
        if ht.get("derating_pct") is not None:
            derat_val = ht.get("derating_pct")
        elif ht.get("derating_ratio") is not None:
            derat_val = float(ht.get("derating_ratio")) * 100.0
        else:
            derat_val = None
        row3 = (
            f"API RP 2201 Hot Tap [{ht_stat}]: P_safe={_n(ht.get('P_safe_MPa'), 2)} MPa | "
            f"t_eff={_n(t_eff_val, 2)} mm | d_pen={_n(d_pen_val, 1)} mm | "
            f"P_safe/P_op=%{_n(derat_val, 1)}"
        )
        parts.append(
            f'<text x="{hud_x + 12:.1f}" y="{hud_y + 92:.1f}" font-size="10" font-weight="700" '
            f'fill="{ht_col}">{escape(row3)}</text>'
        )
    elif is_welding_tee:
        parts.append(
            f'<text x="{hud_x + 12:.1f}" y="{hud_y + 73:.1f}" font-size="9.5" fill="#475569">'
            f'Fabrika Tee profili (ASME B16.9 / MSS SP-75) — alın kaynaklı boyun birleşimi</text>'
        )
    elif is_saddle:
        parts.append(
            f'<text x="{hud_x + 12:.1f}" y="{hud_y + 73:.1f}" font-size="9.5" fill="#475569">'
            f'Saddle (Half-Sleeve) — üst yarım kuşatma takviyesi, alt çevre kesikli şematik</text>'
        )

    return parts, hud_h


def build_section_svg(
    run: Dict[str, Any],
    branch: Dict[str, Any],
    ar: Dict[str, Any],
    fitting_type: Optional[str],
    pad_props: Optional[Dict[str, Any]],
    weld_legs: Optional[Dict[str, Any]],
    branch_angle_deg: float,
    width_px: int = 860,
) -> str:
    """Ölçekli A1-A4 alan telafisi kesitini ve hesap HUD'unu bağımsız SVG metnine çevirir."""
    run = run or {}
    branch = branch or {}
    ar = ar or {}

    run_od = float(run.get("OD_mm", 609.6) or 609.6)
    branch_od = float(branch.get("OD_mm", 273.0) or 273.0)
    run_wt_nom = float(run.get("WT_mm", 14.3) or 14.3)
    branch_wt_nom = float(branch.get("WT_mm", 9.3) or 9.3)

    wt_h = float(ar.get("wt_h_net", run_wt_nom) or run_wt_nom)
    wt_b = float(ar.get("wt_b_net", branch_wt_nom) or branch_wt_nom)
    t_h_req = float(ar.get("t_h_mm", 0.5 * wt_h) or 0.5 * wt_h)
    t_b_req = float(ar.get("t_b_mm", 0.5 * wt_b) or 0.5 * wt_b)
    d_hole = float(ar.get("d_hole", branch_od) or branch_od)
    d_hole_basis = str(ar.get("d_hole_basis") or "")
    L_eff = float(ar.get("L_eff", 2.5 * wt_h) or 2.5 * wt_h)
    a1 = float(ar.get("A1", 0.0) or 0.0)
    a2 = float(ar.get("A2", 0.0) or 0.0)
    a3 = float(ar.get("A3", 0.0) or 0.0)
    a4 = float(ar.get("A4", 0.0) or 0.0)

    beta = float(branch_angle_deg if branch_angle_deg is not None else ar.get("branch_angle_deg", 90.0) or 90.0)
    beta = max(30.0, min(90.0, beta))
    beta_rad = math.radians(beta)
    cos_b = math.cos(beta_rad)
    sin_b = math.sin(beta_rad)
    cot_b = cos_b / max(sin_b, 1e-6)

    r_h_out = run_od / 2.0
    y_top_h = r_h_out
    y_top_in = r_h_out - wt_h
    y_bot_in = -(r_h_out - wt_h)
    y_bot_h = -r_h_out

    r_hole = d_hole / 2.0
    r_b_out = branch_od / 2.0
    r_b_in = max(1.0, r_b_out - wt_b)
    r_b_proj = r_b_out / max(sin_b, 1e-6)

    pad_props = pad_props or {}
    has_pad = bool(pad_props.get("has_pad"))
    t_pad = float(pad_props.get("T_pad", 0.0) or 0.0) if has_pad else 0.0
    d_pad = float(pad_props.get("D_pad", branch_od * 1.6) or branch_od * 1.6) if has_pad else 0.0
    half_pad = d_pad / 2.0

    weld_legs = weld_legs or {}
    w_inner = float(weld_legs.get("inner", 0.0) or 0.0)
    w_outer = float(weld_legs.get("outer", 0.0) or 0.0) if has_pad else 0.0

    ftype = (fitting_type or "").upper()
    is_weldolet = "WELDOLET" in ftype
    is_sockolet = "SOCKOLET" in ftype and not is_weldolet
    is_olet = is_weldolet or is_sockolet or ("OLET" in ftype)
    is_welding_tee = "WELDING TEE" in ftype or "FACTORY TEE" in ftype
    is_sleeve = ("SPLIT TEE" in ftype) or ("FULL ENCIRCLEMENT" in ftype) or (
        "SLEEVE" in ftype and "SADDLE" not in ftype
    )
    is_saddle = "SADDLE" in ftype

    excess_h = wt_h - t_h_req
    excess_b = wt_b - t_b_req

    branch_h = max(L_eff * 2.0, r_b_out * 3.0, 150.0)
    s_top_branch = abs(r_b_out * cot_b) + branch_h
    x_span = max(r_h_out * 1.6, half_pad + 80.0, d_hole + 120.0, r_b_proj + s_top_branch * cos_b + 70.0)
    y_weld = y_top_h + (t_pad if has_pad else 0.0)

    def bp(s_ax: float, x_loc: float) -> Point:
        """Eğimli (β) branşman ekseni dönüşümü; β=90° iken tam düşey."""
        return (
            x_loc * sin_b + s_ax * cos_b,
            y_top_h - x_loc * cos_b + s_ax * sin_b,
        )

    def s_wall(x_loc: float) -> float:
        """x_loc branşman lifinin ana hat üst duvarıyla (y = y_top_h) kesişim mesafesi."""
        return x_loc * cot_b

    fig = _Fig()

    # ------------------------------------------------------------------
    # 2. Ana hat (header) — boyuna kesit bandı
    # ------------------------------------------------------------------
    fig.poly(
        [(-x_span, y_bot_h), (x_span, y_bot_h), (x_span, y_bot_in), (-x_span, y_bot_in)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
    )
    fig.poly(
        [(-x_span, y_top_h), (-r_hole, y_top_h), (-r_hole, y_top_in), (-x_span, y_top_in)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
    )
    fig.poly(
        [(r_hole, y_top_h), (x_span, y_top_h), (x_span, y_top_in), (r_hole, y_top_in)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
    )

    # ------------------------------------------------------------------
    # 2b. Hot Tap elektrot penetrasyon katmanı (API RP 2201)
    # ------------------------------------------------------------------
    ht_info = ar.get("hot_tap") if isinstance(ar.get("hot_tap"), dict) else None
    is_ht = bool(ht_info) or ("hot tap" in str(ar.get("op_type", "")).lower())
    if is_ht and ht_info:
        d_pen_raw = ht_info.get("d_penetration_mm") if ht_info.get("d_penetration_mm") is not None else ht_info.get("d_pen_mm", 0.0)
        d_pen = float(d_pen_raw or 0.0)
        if d_pen > 0:
            pen_vis = min(d_pen, wt_h * 0.85)
            fig.poly(
                [(-x_span, y_top_h), (-r_hole, y_top_h), (-r_hole, y_top_h - pen_vis), (-x_span, y_top_h - pen_vis)],
                _C_HT_FILL, _C_HT_STROKE, 0.9, dash="3 2",
            )
            fig.poly(
                [(r_hole, y_top_h), (x_span, y_top_h), (x_span, y_top_h - pen_vis), (r_hole, y_top_h - pen_vis)],
                _C_HT_FILL, _C_HT_STROKE, 0.9, dash="3 2",
            )

    # ------------------------------------------------------------------
    # 3. A1 — ana hat fazlalığı (mavi, dış et kalınlığı şeridi)
    # ------------------------------------------------------------------
    if excess_h > 1e-6 and a1 > 0:
        fig.poly(
            [(-x_span, y_top_h), (-r_hole, y_top_h), (-r_hole, y_top_h - excess_h), (-x_span, y_top_h - excess_h)],
            _C_A1_FILL, _C_A1_STROKE, 1.0,
        )
        fig.poly(
            [(r_hole, y_top_h), (x_span, y_top_h), (x_span, y_top_h - excess_h), (r_hole, y_top_h - excess_h)],
            _C_A1_FILL, _C_A1_STROKE, 1.0,
        )
        fig.poly(
            [(-x_span, y_bot_h), (x_span, y_bot_h), (x_span, y_bot_h + excess_h), (-x_span, y_bot_h + excess_h)],
            _C_A1_FILL, _C_A1_STROKE, 1.0,
        )

    # ------------------------------------------------------------------
    # 4. A4 — takviye pedi / manşon / fitting profili
    # ------------------------------------------------------------------
    if has_pad and t_pad > 0:
        y_pad_top = y_top_h + t_pad
        fig.poly(
            [(-half_pad, y_top_h), (-r_b_proj, y_top_h), (-r_b_proj, y_pad_top), (-half_pad, y_pad_top)],
            _C_A4_FILL, _C_A4_STROKE, 1.4,
        )
        fig.poly(
            [(r_b_proj, y_top_h), (half_pad, y_top_h), (half_pad, y_pad_top), (r_b_proj, y_pad_top)],
            _C_A4_FILL, _C_A4_STROKE, 1.4,
        )
        if not is_sleeve and not is_saddle:
            # Pad weep hole (ø 6 mm vent) göstergesi
            wx = -max(r_b_proj + (half_pad - r_b_proj) * 0.55, r_b_proj + 10.0)
            fig.line((wx, y_top_h), (wx, y_pad_top), "#0F172A", 1.8)
            fig.text((wx, y_pad_top + 6.0), "weep ø6", size=8.5, fill="#64748B", anchor="middle")
        if is_sleeve:
            fig.poly(
                [(-half_pad, y_bot_h), (half_pad, y_bot_h), (half_pad, y_bot_h - t_pad), (-half_pad, y_bot_h - t_pad)],
                _C_A4_FILL, _C_A4_STROKE, 1.4,
            )
        elif is_saddle:
            fig.poly(
                [(-half_pad, y_bot_h), (half_pad, y_bot_h), (half_pad, y_bot_h - t_pad), (-half_pad, y_bot_h - t_pad)],
                "none", _C_A4_STROKE, 1.0, dash="4 3",
            )
    elif is_olet:
        # Dövme Weldolet / Sockolet / Olet entegre yakalı kesit profili
        boss_h = max(wt_h * 1.9, r_b_out * 0.35, 24.0)
        flare = max(wt_b * 1.6, r_b_out * 0.25, 16.0)
        for sx in (-1.0, 1.0):
            s_out = s_wall(sx * r_b_out)
            base_pt = bp(s_out, sx * (r_b_out + flare))
            top_pt = bp(s_out + boss_h, sx * (r_b_out + wt_b * 0.55))
            in_top = bp(s_out + boss_h, sx * r_b_out)
            in_bot = bp(s_out, sx * r_b_out)
            fig.poly([base_pt, top_pt, in_top, in_bot], _C_FIT_FILL, _C_FIT_STROKE, 1.3)
            if is_sockolet:
                soc_top = bp(s_out + boss_h + 12.0, sx * (r_b_out + wt_b * 0.85))
                soc_in_top = bp(s_out + boss_h + 12.0, sx * r_b_out)
                fig.poly([top_pt, soc_top, soc_in_top, in_top], _C_FIT_FILL, _C_FIT_STROKE, 1.2)
        fig.text(bp(s_wall(0.0) + boss_h * 0.5, 0.0), "OLET" if not is_sockolet else "SOCKOLET",
                 size=9.0, fill=_C_FIT_STROKE, anchor="middle", weight="700")
    elif is_welding_tee:
        # Fabrika kaynak tee kalınlaştırılmış omuz geçişi
        crotch_h = max(wt_h * 2.0, 26.0)
        crotch_w = max(wt_h * 1.8, 24.0)
        for sx in (-1.0, 1.0):
            s_out = s_wall(sx * r_b_out)
            fig.poly([
                (sx * r_b_proj, y_top_h),
                (sx * (r_b_proj + crotch_w), y_top_h),
                bp(s_out + crotch_h, sx * (r_b_out + wt_b * 0.6)),
                bp(s_out + crotch_h, sx * r_b_out),
                bp(s_out, sx * r_b_out),
            ], _C_TEE_FILL, _C_TEE_STROKE, 1.3)

    # ------------------------------------------------------------------
    # 5. Branşman duvarları (sol / sağ — açılı β destekli, üst uç dik)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        x_out = sx * r_b_out
        x_in = sx * r_b_in
        fig.poly([
            bp(s_wall(x_out), x_out),
            bp(s_top_branch, x_out),
            bp(s_top_branch, x_in),
            bp(s_wall(x_in), x_in),
        ], _C_STEEL_FILL, _C_STEEL_STROKE, 1.4)

    # ------------------------------------------------------------------
    # 6. A2 — branşman fazlalığı (yeşil, dış şerit; tabandan L_eff'e)
    # ------------------------------------------------------------------
    if excess_b > 1e-6 and a2 > 0:
        for sx in (-1.0, 1.0):
            x_out = sx * r_b_out
            x_ex = sx * (r_b_out - excess_b)
            s0_out = s_wall(x_out)
            s0_ex = s_wall(x_ex)
            fig.poly([
                bp(s0_out, x_out),
                bp(s0_out + L_eff, x_out),
                bp(s0_ex + L_eff, x_ex),
                bp(s0_ex, x_ex),
            ], _C_A2_FILL, _C_A2_STROKE, 1.0)

    # Takviye Zonu sınırı (kesikli çerçeve: ±d_hole, y_top_h + L_eff * sin(β))
    if L_eff > 1.0 and d_hole > 1.0:
        z_top = y_top_h + L_eff * max(sin_b, 0.5)
        fig.line((-d_hole, y_top_h), (-d_hole, z_top), _C_DIM_FAINT, 0.85, dash="4 3")
        fig.line((d_hole, y_top_h), (d_hole, z_top), _C_DIM_FAINT, 0.85, dash="4 3")
        fig.line((-d_hole, z_top), (d_hole, z_top), _C_DIM_FAINT, 0.85, dash="4 3")

    # ------------------------------------------------------------------
    # 7. A3 — kaynak metali (turuncu üçgen filletler; pad/header yatay yüzeyine oturur)
    # ------------------------------------------------------------------
    if w_inner > 0:
        y_surf = y_weld
        dy_surf = y_surf - y_top_h
        for sx in (-1.0, 1.0):
            x_out = sx * r_b_out
            s_root = (x_out * cos_b + dy_surf) / max(sin_b, 1e-6)
            p_root = bp(s_root, x_out)
            p_toe_h = (p_root[0] + sx * w_inner, y_surf)
            p_toe_b = bp(s_root + w_inner, x_out)
            fig.poly([p_root, p_toe_h, p_toe_b], _C_A3_FILL, _C_A3_STROKE, 1.0)
    if has_pad and w_outer > 0:
        fig.poly(
            [(-half_pad, y_top_h), (-half_pad - w_outer, y_top_h), (-half_pad, y_top_h + t_pad)],
            _C_A3_FILL, _C_A3_STROKE, 1.0,
        )
        fig.poly(
            [(half_pad, y_top_h), (half_pad + w_outer, y_top_h), (half_pad, y_top_h + t_pad)],
            _C_A3_FILL, _C_A3_STROKE, 1.0,
        )

    # ------------------------------------------------------------------
    # 8. Ölçüler (ok + uç hatlı)
    # ------------------------------------------------------------------
    gap = 26.0
    fig.dim((-x_span, y_top_in), (-x_span, y_top_h), (-gap, 0.0),
            f"WT_h = {_n(wt_h, 1)} mm", _C_A1_STROKE, anchor="end", dx=-7.0)
    fig.dim((x_span, y_bot_h), (x_span, y_top_h), (gap, 0.0),
            f"OD = {_n(run_od, 1)} mm", _C_DIM, anchor="start", dx=7.0)
    fig.dim((-r_hole, y_top_in), (r_hole, y_top_in), (0.0, -gap),
            f"d_hole = {_n(d_hole, 1)} mm" + (f" ({d_hole_basis})" if d_hole_basis else ""),
            "#0284C7", anchor="middle", dy=6.0)
    if has_pad and t_pad > 0:
        pad_len_label = f"L_sleeve = {_n(d_pad, 0)} mm" if (is_sleeve or is_saddle) else f"D_pad = {_n(d_pad, 0)} mm"
        fig.dim((-half_pad, y_top_h), (half_pad, y_top_h), (0.0, -2.0 * gap - 10.0),
                pad_len_label, _C_A4_STROKE, anchor="middle", dy=6.0)

    fig.dim(bp(s_wall(-r_b_out), -r_b_out), bp(s_wall(-r_b_out) + L_eff, -r_b_out),
            (-gap * sin_b, gap * cos_b),
            f"L_eff = {_n(L_eff, 1)} mm", "#10B981", anchor="end", dx=-7.0)

    y_wtb_ax = s_top_branch - branch_h * 0.4
    fig.dim(bp(y_wtb_ax, r_b_in), bp(y_wtb_ax, r_b_out), (gap * sin_b, -gap * cos_b),
            f"WT_b = {_n(wt_b, 1)} mm", _C_A2_STROKE, anchor="start", dx=7.0)

    fig.dim(bp(s_top_branch, -r_b_out), bp(s_top_branch, r_b_out),
            (gap * 0.65 * cos_b, gap * 0.65 * sin_b),
            f"OD_b = {_n(branch_od, 1)} mm", "#64748B", anchor="middle", dy=-6.0)

    if has_pad and t_pad > 0:
        t_lbl = "T_s" if (is_sleeve or is_saddle) else "T_p"
        fig.dim((half_pad, y_top_h), (half_pad, y_top_h + t_pad), (gap * 0.7, 0.0),
                f"{t_lbl} = {_n(t_pad, 1)} mm", _C_A4_STROKE, anchor="start", dx=7.0)

    # Açı yayı (β) — açık yay: doğrudan ana hat üst yüzeyi ile branşman dış kenarı arasında
    # (kapalı çokgen veya ek referans düz çizgisi kullanılmaz)
    arc_y0 = y_top_h + (t_pad if has_pad else 0.0)
    arc_xc = bp((r_b_out * cos_b + (arc_y0 - y_top_h)) / max(sin_b, 1e-6), r_b_out)[0]
    ra = max(w_inner + 22.0, 32.0)
    n_arc = 20
    arc_pts = [(arc_xc + ra * math.cos(beta_rad * i / n_arc),
                arc_y0 + ra * math.sin(beta_rad * i / n_arc)) for i in range(n_arc + 1)]
    fig.polyline(arc_pts, "#EF4444", 1.3)
    fig.arrow(arc_pts[0], (0.0, -1.0), size=5.5, color="#EF4444")
    fig.arrow(arc_pts[-1], (-sin_b, cos_b), size=5.5, color="#EF4444")
    ang_mid = beta_rad / 2.0
    fig.text((arc_xc + ra * math.cos(ang_mid), arc_y0 + ra * math.sin(ang_mid)),
             f"β = {_n(beta, 0)}°", size=11, fill="#EF4444", anchor="start", dx=6.0, dy=-3.0, weight="600")

    # ------------------------------------------------------------------
    # 9. Bölge etiketleri (mm²; renkli lider çizgileriyle)
    # ------------------------------------------------------------------
    def _zone_label(p_zone: Point, p_text: Point, label: str, color: str, anchor: str) -> None:
        fig.line(p_zone, p_text, color, 0.9)
        fig.circle(p_zone, 1.8, color)
        fig.text(p_text, label, size=11, fill=color, anchor=anchor, weight="600")

    rx = x_span + gap + 8.0
    if excess_h > 1e-6 and a1 > 0:
        _zone_label((x_span - 20.0, y_bot_h + excess_h / 2.0), (rx, y_bot_h + 8.0),
                    f"A1 = {_n(a1, 0)} mm²", _C_A1_STROKE, "start")
    if excess_b > 1e-6 and a2 > 0:
        _zone_label(bp(s_wall(r_b_out) + L_eff * 0.5, r_b_out - excess_b / 2.0),
                    (rx, y_top_h + L_eff * 0.5),
                    f"A2 = {_n(a2, 0)} mm²", _C_A2_STROKE, "start")
    if (w_inner > 0 or w_outer > 0) and a3 > 0:
        _zone_label(bp(s_wall(r_b_out) + w_inner / 2.0, r_b_out + w_inner / 2.0),
                    (rx, y_weld + w_inner + 10.0),
                    f"A3 = {_n(a3, 0)} mm²", _C_A3_STROKE, "start")
    if has_pad and t_pad > 0 and a4 > 0:
        _zone_label((half_pad - 12.0, y_top_h + t_pad / 2.0), (rx, y_top_h + t_pad + 16.0),
                    f"A4 = {_n(a4, 0)} mm²", _C_A4_STROKE, "start")

    # ------------------------------------------------------------------
    # 10. Render (world -> px, y-flip) + Gömülü Hesap HUD'u
    # ------------------------------------------------------------------
    if fig.maxx <= fig.minx or fig.maxy <= fig.miny:
        fig.minx, fig.maxx = -10.0, 10.0
        fig.miny, fig.maxy = -10.0, 10.0

    has_ht = bool(ht_info)
    hud_reserve = 122.0 if has_ht else 102.0
    px_margin_x = 110.0
    px_margin_top = 46.0
    px_margin_bot = 68.0 + hud_reserve
    world_w = max(1.0, fig.maxx - fig.minx)
    world_h = max(1.0, fig.maxy - fig.miny)
    avail_w = max(120.0, width_px - 2.0 * px_margin_x)
    scale = min(avail_w / world_w, 720.0 / world_h)
    svg_w = world_w * scale + 2.0 * px_margin_x
    svg_h = world_h * scale + px_margin_top + px_margin_bot

    def X(x: float) -> float:
        return px_margin_x + (x - fig.minx) * scale

    def Y(y: float) -> float:
        return px_margin_top + (fig.maxy - y) * scale

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w:.1f} {svg_h:.1f}" '
        f'width="100%" height="100%" preserveAspectRatio="xMidYMid meet" role="img" '
        f'aria-label="ASME B31.8 alan telafisi 2D kesit" '
        f'style="display:block;background:#ffffff;border:1px solid #e2e8f0;border-radius:8px;'
        f'font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Arial,sans-serif;">',
        f'<rect x="0" y="0" width="{svg_w:.1f}" height="{svg_h:.1f}" fill="#ffffff"/>',
        f'<text x="{svg_w/2:.1f}" y="20" text-anchor="middle" font-size="12.5" font-weight="700" '
        f'fill="{_C_TEXT}">ASME B31.8-2025 — Alan Telafisi Kesiti (A1–A4) · {escape(fitting_type or "Fabricated Branch")}</text>',
    ]

    dash_attr = lambda d: f' stroke-dasharray="{d}"' if d else ""

    for s in fig.shapes:
        k = s["k"]
        if k == "poly":
            pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in s["pts"])
            parts.append(
                f'<polygon points="{pts}" fill="{s["fill"]}" stroke="{s["stroke"]}" '
                f'stroke-width="{s["sw"]}"{dash_attr(s["dash"])}/>'
            )
        elif k == "polyline":
            pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in s["pts"])
            parts.append(
                f'<polyline points="{pts}" fill="none" stroke="{s["stroke"]}" '
                f'stroke-width="{s["sw"]}"{dash_attr(s["dash"])}/>'
            )
        elif k == "line":
            parts.append(
                f'<line x1="{X(s["a"][0]):.1f}" y1="{Y(s["a"][1]):.1f}" '
                f'x2="{X(s["b"][0]):.1f}" y2="{Y(s["b"][1]):.1f}" '
                f'stroke="{s["color"]}" stroke-width="{s["sw"]}"{dash_attr(s["dash"])}/>'
            )
        elif k == "circle":
            parts.append(
                f'<circle cx="{X(s["c"][0]):.1f}" cy="{Y(s["c"][1]):.1f}" r="{s["r"] * scale:.1f}" '
                f'fill="{s["fill"]}" stroke="{s["stroke"]}" stroke-width="{s["sw"]}"/>'
            )
        elif k == "text":
            w = f' font-weight="{s["weight"]}"' if s.get("weight") else ""
            dx = f' dx="{s["dx"]}"' if s.get("dx") else ""
            dy = f' dy="{s["dy"]}"' if s.get("dy") else ""
            parts.append(
                f'<text x="{X(s["p"][0]):.1f}" y="{Y(s["p"][1]):.1f}" text-anchor="{s["anchor"]}" '
                f'font-size="{s["size"]}" fill="{s["fill"]}"{w}{dx}{dy}>{escape(s["s"])}</text>'
            )
        elif k == "arrow":
            tx, ty = X(s["tip"][0]), Y(s["tip"][1])
            ux, uy = s["dirn"][0], -s["dirn"][1]
            sz = s["size"]
            hw = sz * 0.45
            px_, py_ = -uy, ux
            bx, by = tx - ux * sz, ty - uy * sz
            p1 = (bx + px_ * hw, by + py_ * hw)
            p2 = (bx - px_ * hw, by - py_ * hw)
            parts.append(
                f'<polygon points="{tx:.1f},{ty:.1f} {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}" '
                f'fill="{s["color"]}"/>'
            )

    # Legend (px alanında, çizim ile HUD arasında)
    legend = [
        ("A1", _C_A1_FILL, _C_A1_STROKE, "ana hat fazlalığı"),
        ("A2", _C_A2_FILL, _C_A2_STROKE, "branşman fazlalığı"),
        ("A3", _C_A3_FILL, _C_A3_STROKE, "kaynak metali"),
        ("A4", _C_A4_FILL, _C_A4_STROKE, "pad/manşon"),
    ]
    lh = 15.0
    lw = 13.0
    total_w = sum(len(lbl) * 6.2 + 34.0 for _, _, _, lbl in legend) + (len(legend) - 1) * 14.0
    lx0 = (svg_w - total_w) / 2.0
    ly = svg_h - hud_reserve - 24.0
    cur = lx0
    for code, fill, stroke, lbl in legend:
        parts.append(
            f'<rect x="{cur:.1f}" y="{ly - lh/2:.1f}" width="{lw:.1f}" height="{lh:.1f}" rx="2" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{cur + lw + 5:.1f}" y="{ly + 3.5:.1f}" text-anchor="start" font-size="10.5" '
            f'fill="{_C_TEXT}">{code} = {escape(lbl)}</text>'
        )
        cur += lw + 5.0 + len(lbl) * 6.2 + 14.0

    # Gömülü Fitting & Hesap Özeti HUD'u
    hud_parts, _ = _render_calc_hud(
        svg_w=svg_w,
        hud_y=svg_h - hud_reserve - 2.0,
        ar=ar,
        fitting_type=fitting_type,
        pad_props=pad_props,
        is_sleeve=is_sleeve,
        is_saddle=is_saddle,
        is_olet=is_olet,
        is_welding_tee=is_welding_tee,
    )
    parts.extend(hud_parts)

    parts.append("</svg>")
    return "".join(parts)
