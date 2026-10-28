"""
ASME B31.8 Pipeline Designer — 2D Ölçekli Kesit SVG Üretici.

Amaç: Plotly bağımlılığı olmadan, tarayıcıda hoversız anlaşılabilen, ölçekli ve
kendi kendine yeten (inline-stil) bir mühendislik kesiti üretmek.

Geometri, alan telafisi (Appendix F / Fig. I-1.1-1) dik kesit görünümüdür:
ana hat (header) boyuna kesiti, üst duvar açıklığı (d_hole), branşman borusu,
takviye pedi/manşonu (A4), kaynak metali (A3) ve A1/A2 fazlalık bölgeleri
renk kodlu olarak çizilir. Ölçüler ok/hat uçlarıyla verilir.

Mühendislik hesabı bu modülde YAPILMAZ: `ar` (analysis_results) içindeki
A1-A4, d_hole, L_eff, wt_*_net, t_*_mm değerleri yalnızca etiketlenir.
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
        # uzatma çizgileri
        self.line(p0, a, _C_DIM_FAINT, 0.8)
        self.line(p1, b, _C_DIM_FAINT, 0.8)
        # ölçü çizgisi + ok uçları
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
        return f"{float(v):.{nd}f}"
    except (TypeError, ValueError):
        return "-"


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
    """Ölçekli A1-A4 alan telafisi kesitini bağımsız SVG metnine çevirir."""
    # ------------------------------------------------------------------
    # 1. Girdi çözümleme (motor çıktıları; hesap yapılmaz)
    # ------------------------------------------------------------------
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

    r_h_out = run_od / 2.0
    y_top_h = r_h_out
    y_top_in = r_h_out - wt_h
    y_bot_in = -(r_h_out - wt_h)
    y_bot_h = -r_h_out

    r_hole = d_hole / 2.0
    r_b_out = branch_od / 2.0
    r_b_in = max(1.0, r_b_out - wt_b)

    pad_props = pad_props or {}
    has_pad = bool(pad_props.get("has_pad"))
    t_pad = float(pad_props.get("T_pad", 0.0) or 0.0) if has_pad else 0.0
    d_pad = float(pad_props.get("D_pad", branch_od * 1.6) or branch_od * 1.6) if has_pad else 0.0
    half_pad = d_pad / 2.0

    weld_legs = weld_legs or {}
    w_inner = float(weld_legs.get("inner", 0.0) or 0.0)
    w_outer = float(weld_legs.get("outer", 0.0) or 0.0) if has_pad else 0.0

    ftype = (fitting_type or "").upper()
    is_sleeve = ("SPLIT TEE" in ftype) or ("FULL ENCIRCLEMENT" in ftype) or (
        "SLEEVE" in ftype and "SADDLE" not in ftype
    )
    is_saddle = "SADDLE" in ftype

    excess_h = wt_h - t_h_req
    excess_b = wt_b - t_b_req

    x_span = max(r_h_out * 1.6, half_pad + 80.0, d_hole + 120.0)
    branch_h = max(L_eff * 2.0, r_b_out * 3.0, 150.0)
    y_weld = y_top_h + (t_pad if has_pad else 0.0)

    fig = _Fig()

    # ------------------------------------------------------------------
    # 2. Ana hat (header) — boyuna kesit bandı
    # ------------------------------------------------------------------
    # alt duvar (tam)
    fig.poly(
        [(-x_span, y_bot_h), (x_span, y_bot_h), (x_span, y_bot_in), (-x_span, y_bot_in)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
    )
    # üst duvar — açıklık sol ve sağ parçaları
    fig.poly(
        [(-x_span, y_top_h), (-r_hole, y_top_h), (-r_hole, y_top_in), (-x_span, y_top_in)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
    )
    fig.poly(
        [(r_hole, y_top_h), (x_span, y_top_h), (x_span, y_top_in), (r_hole, y_top_in)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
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
    # 4. A4 — takviye pedi / manşon (mor)
    # ------------------------------------------------------------------
    if has_pad and t_pad > 0:
        y_pad_top = y_top_h + t_pad
        # üst band (branşman için merkez deliği)
        fig.poly(
            [(-half_pad, y_top_h), (-r_b_out, y_top_h), (-r_b_out, y_pad_top), (-half_pad, y_pad_top)],
            _C_A4_FILL, _C_A4_STROKE, 1.4,
        )
        fig.poly(
            [(r_b_out, y_top_h), (half_pad, y_top_h), (half_pad, y_pad_top), (r_b_out, y_pad_top)],
            _C_A4_FILL, _C_A4_STROKE, 1.4,
        )
        if is_sleeve:
            # tam çevre manşon: alt band da çizilir
            fig.poly(
                [(-half_pad, y_bot_h), (half_pad, y_bot_h), (half_pad, y_bot_h - t_pad), (-half_pad, y_bot_h - t_pad)],
                _C_A4_FILL, _C_A4_STROKE, 1.4,
            )
            if is_saddle:
                fig.poly(
                    [(-half_pad, y_bot_h), (half_pad, y_bot_h), (half_pad, y_bot_h - t_pad), (-half_pad, y_bot_h - t_pad)],
                    "none", _C_A4_STROKE, 1.0, dash="4 3",
                )

    # ------------------------------------------------------------------
    # 5. Branşman duvarları (sol / sağ)
    # ------------------------------------------------------------------
    y_branch_top = y_top_h + branch_h
    fig.poly(
        [(-r_b_out, y_top_h), (-r_b_out, y_branch_top), (-r_b_in, y_branch_top), (-r_b_in, y_top_h)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
    )
    fig.poly(
        [(r_b_in, y_top_h), (r_b_in, y_branch_top), (r_b_out, y_branch_top), (r_b_out, y_top_h)],
        _C_STEEL_FILL, _C_STEEL_STROKE, 1.4,
    )

    # ------------------------------------------------------------------
    # 6. A2 — branşman fazlalığı (yeşil, dış şerit; tabandan L_eff'e)
    # ------------------------------------------------------------------
    if excess_b > 1e-6 and a2 > 0:
        y_a2 = y_top_h + L_eff
        fig.poly(
            [(-r_b_out, y_top_h), (-r_b_out, y_a2), (-r_b_out + excess_b, y_a2), (-r_b_out + excess_b, y_top_h)],
            _C_A2_FILL, _C_A2_STROKE, 1.0,
        )
        fig.poly(
            [(r_b_out - excess_b, y_top_h), (r_b_out - excess_b, y_a2), (r_b_out, y_a2), (r_b_out, y_top_h)],
            _C_A2_FILL, _C_A2_STROKE, 1.0,
        )

    # ------------------------------------------------------------------
    # 7. A3 — kaynak metali (turuncu üçgen filletler)
    # ------------------------------------------------------------------
    if w_inner > 0:
        fig.poly(
            [(-r_b_out, y_weld), (-r_b_out - w_inner, y_weld), (-r_b_out, y_weld + w_inner)],
            _C_A3_FILL, _C_A3_STROKE, 1.0,
        )
        fig.poly(
            [(r_b_out, y_weld), (r_b_out + w_inner, y_weld), (r_b_out, y_weld + w_inner)],
            _C_A3_FILL, _C_A3_STROKE, 1.0,
        )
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
    # WT_h (ana hat et kalınlığı) — sol
    fig.dim((-x_span, y_top_in), (-x_span, y_top_h), (-gap, 0.0),
            f"WT_h = {_n(wt_h, 1)} mm", _C_A1_STROKE, anchor="end", dx=-7.0)
    # Ana hat OD — sağ
    fig.dim((x_span, y_bot_h), (x_span, y_top_h), (gap, 0.0),
            f"OD = {_n(run_od, 1)} mm", _C_DIM, anchor="start", dx=7.0)
    # d_hole — alt projeksiyon
    fig.dim((-r_hole, y_top_in), (r_hole, y_top_in), (0.0, -gap),
            f"d_hole = {_n(d_hole, 1)} mm" + (f" ({d_hole_basis})" if d_hole_basis else ""),
            "#0284C7", anchor="middle", dy=6.0)
    # Pad / manşon boyu — alt projeksiyon (d_hole'un altında)
    if has_pad and t_pad > 0:
        pad_len_label = f"L_sleeve = {_n(d_pad, 0)} mm" if (is_sleeve or is_saddle) else f"D_pad = {_n(d_pad, 0)} mm"
        fig.dim((-half_pad, y_top_h), (half_pad, y_top_h), (0.0, -2.0 * gap - 10.0),
                pad_len_label, _C_A4_STROKE, anchor="middle", dy=6.0)
    # L_eff — branşman solu
    fig.dim((-r_b_out, y_top_h), (-r_b_out, y_top_h + L_eff), (-gap, 0.0),
            f"L_eff = {_n(L_eff, 1)} mm", "#10B981", anchor="end", dx=-7.0)
    # WT_b — branşman sağı (orta yükseklikte)
    y_wtb = y_top_h + branch_h * 0.5
    fig.dim((r_b_in, y_wtb), (r_b_out, y_wtb), (gap, 0.0),
            f"WT_b = {_n(wt_b, 1)} mm", _C_A2_STROKE, anchor="start", dx=7.0)
    # Branşman OD — üst uç
    fig.dim((-r_b_out, y_branch_top), (r_b_out, y_branch_top), (0.0, gap * 0.6),
            f"OD_b = {_n(branch_od, 1)} mm", "#64748B", anchor="middle", dy=-6.0)
    # T_p (pad/manşon kalınlığı) — sağ uç
    if has_pad and t_pad > 0:
        fig.dim((half_pad, y_top_h), (half_pad, y_top_h + t_pad), (gap * 0.7, 0.0),
                f"T_p = {_n(t_pad, 1)} mm", _C_A4_STROKE, anchor="start", dx=7.0)

    # Açı yayı (β) — branşman tabanı sağında
    ra = r_b_out + 24.0
    n_arc = 24
    arc_pts = [(ra * math.cos(math.radians(beta) * i / n_arc),
                y_top_h + ra * math.sin(math.radians(beta) * i / n_arc)) for i in range(n_arc + 1)]
    fig.poly(arc_pts, "none", "#EF4444", 1.2)
    ang_mid = math.radians(beta) / 2.0
    fig.text((ra * math.cos(ang_mid), y_top_h + ra * math.sin(ang_mid)),
             f"β = {_n(beta, 0)}°", size=11, fill="#EF4444", anchor="start", dx=6.0, dy=-4.0, weight="600")
    # branşman ekseni (kesikli referans) — üstten
    fig.line((0.0, y_top_h), (0.0, y_branch_top), _C_DIM_FAINT, 0.9, dash="6 4")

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
        _zone_label((r_b_out - excess_b / 2.0, y_top_h + L_eff * 0.5), (rx, y_top_h + L_eff * 0.5),
                    f"A2 = {_n(a2, 0)} mm²", _C_A2_STROKE, "start")
    if (w_inner > 0 or w_outer > 0) and a3 > 0:
        _zone_label((r_b_out + w_inner / 2.0, y_weld + w_inner / 2.0), (rx, y_weld + w_inner + 10.0),
                    f"A3 = {_n(a3, 0)} mm²", _C_A3_STROKE, "start")
    if has_pad and t_pad > 0 and a4 > 0:
        _zone_label((half_pad - 12.0, y_top_h + t_pad / 2.0), (rx, y_top_h + t_pad + 16.0),
                    f"A4 = {_n(a4, 0)} mm²", _C_A4_STROKE, "start")

    # ------------------------------------------------------------------
    # 10. Render (world -> px, y-flip)
    # ------------------------------------------------------------------
    if fig.maxx <= fig.minx or fig.maxy <= fig.miny:
        # boş geometri — tek güvenli sınır üret
        fig.minx, fig.maxx = -10.0, 10.0
        fig.miny, fig.maxy = -10.0, 10.0

    px_margin_x = 110.0
    px_margin_top = 46.0
    px_margin_bot = 78.0
    world_w = max(1.0, fig.maxx - fig.minx)
    world_h = max(1.0, fig.maxy - fig.miny)
    avail_w = max(120.0, width_px - 2.0 * px_margin_x)
    scale = min(avail_w / world_w, 800.0 / world_h)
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
        f'fill="{_C_TEXT}">ASME B31.8-2025 — Alan Telafisi Kesiti (A1–A4)</text>',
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
            ux, uy = s["dirn"][0], -s["dirn"][1]  # y-flip
            sz = s["size"]
            hw = sz * 0.45
            px_, py_ = -uy, ux  # dik birim (px)
            bx, by = tx - ux * sz, ty - uy * sz
            p1 = (bx + px_ * hw, by + py_ * hw)
            p2 = (bx - px_ * hw, by - py_ * hw)
            parts.append(
                f'<polygon points="{tx:.1f},{ty:.1f} {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}" '
                f'fill="{s["color"]}"/>'
            )

    # Legend (px alanında, alt orta)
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
    ly = svg_h - 34.0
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

    parts.append("</svg>")
    return "".join(parts)
