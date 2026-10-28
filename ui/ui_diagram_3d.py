"""
ASME B31.8 Pipeline Designer
İnteraktif 3D CAD Boru ve Branşman Modeli (3D CAD Surface / Mesh Diagram)
Plotly 3D ile 360° dönebilen ana boru, branşman, fitting (olet / tee / sleeve /
saddle / pad), kaynak dikişleri, vent deliği ve ebat etiketleri modeli.

Seçilen fitting tipine göre bağlantı görseli özelleştirilir:
  - WELDOLET : Uzun konik dövme integral gövde + branşman namlusu
  - SOCKOLET : Kısa, bodur, soket yuvalı gövde + branşman namlusu
  - OLET     : Jenerik dövme olet gövdesi
  - WELDING TEE : Fabrika tee (geniş yaka + branşman namlusu + köşe kaynak)
  - SPLIT TEE / FULL ENCIRCLEMENT SLEEVE : Ana hattı saran tam manşon
      (basınçlı = kalın basınç taşıyan manşon; takviye = ince takviye manşonu)
  - SADDLE : Ana hattı kısmen saran yarım eyer manşonu
  - REINFORCING PAD : Eyer takviye pedi + vent deliği
  - FABRICATED BRANCH : Takviyesiz çıplak branşman
"""

import math
import numpy as np
import plotly.graph_objects as go
from typing import Dict, Any, Optional

from i18n import t


def _lateral_offset(z, r_h, cos_b, sin_b):
    """Eğik (lateral) branşmanda X ekseni yönündeki kayma (mm)."""
    return (z - r_h) * (cos_b / sin_b if sin_b > 0.1 else 0.0)


def _ring_trace(phi, x, y, z, color, width, name, hovertext):
    """Silindirik bir halka (ring) çizgi izi üretir."""
    return go.Scatter3d(
        x=x, y=y, z=z,
        mode="lines",
        line=dict(color=color, width=width),
        name=name,
        hoverinfo="text",
        hovertext=hovertext,
    )


def _solid_rgb(colorstr):
    """'rgba(r,g,b,a)' veya '#hex' renk değerini opak 'rgb(r,g,b)' biçimine çevirir."""
    c = (colorstr or "").strip()
    if c.startswith("rgba(") and c.endswith(")"):
        parts = c[5:-1].split(",")
        try:
            r = int(float(parts[0].strip()))
            g = int(float(parts[1].strip()))
            b = int(float(parts[2].strip()))
            return f"rgb({r},{g},{b})"
        except (ValueError, IndexError):
            pass
    h = c.lstrip("#")
    if len(h) == 6:
        try:
            return f"rgb({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)})"
        except ValueError:
            pass
    return "rgb(148,163,184)"


def _add_2d_section_plane(fig, run_data, branch_data, analysis_res, pad_props,
                          branch_angle_deg, fitting_type, op_type, r_h):
    """2D kesit profilini 3D sahnenin y=0 düzlemine yarı saydam kesit kartı olarak yerleştirir.

    Aynı 2D çizim fonksiyonuyla üretilen doldurulmuş bölgeleri (duvar, A1-A4, açıklık)
    üçgenleştirip tek bir Mesh3d (yüz renkli) + tek bir kenar çizgisi izi olarak ekler.
    """
    try:
        from ui.ui_diagram import create_cross_section_figure

        fig2d = create_cross_section_figure(
            run_data, branch_data, analysis_res,
            pad_props=pad_props, weld_legs=None,
            branch_angle_deg=branch_angle_deg, fitting_type=fitting_type,
            d_hole_type=None, op_type=op_type,
        )
    except Exception:
        return

    all_x, all_y, all_z = [], [], []
    all_i, all_j, all_k = [], [], []
    face_colors = []
    edge_x, edge_y, edge_z = [], [], []

    for tr in fig2d.data:
        if getattr(tr, "fill", None) != "toself":
            continue
        xs = list(tr.x or [])
        ys = list(tr.y or [])
        if len(xs) < 3:
            continue
        pts = list(zip(xs, ys))
        if pts and pts[0] == pts[-1]:
            pts = pts[:-1]
        n = len(pts)
        if n < 3:
            continue
        base = len(all_x)
        for px, py in pts:
            all_x.append(px)
            all_y.append(0.0)
            all_z.append(py + r_h)
        color = _solid_rgb(getattr(tr, "fillcolor", None))
        for i in range(1, n - 1):
            all_i.append(base)
            all_j.append(base + i)
            all_k.append(base + i + 1)
            face_colors.append(color)
        for px, py in pts:
            edge_x.append(px)
            edge_y.append(0.0)
            edge_z.append(py + r_h)
        edge_x.append(pts[0][0])
        edge_y.append(0.0)
        edge_z.append(pts[0][1] + r_h)
        edge_x.append(None)
        edge_y.append(None)
        edge_z.append(None)

    if not all_x:
        return

    plane_name = t("diagram.section_plane_name", "Kesit düzlemi (2D profil)")
    fig.add_trace(go.Mesh3d(
        x=all_x, y=all_y, z=all_z,
        i=all_i, j=all_j, k=all_k,
        facecolor=face_colors, flatshading=True,
        opacity=0.45,
        name=plane_name,
        hoverinfo="text",
        hovertext=plane_name,
        showlegend=False,
    ))
    fig.add_trace(go.Scatter3d(
        x=edge_x, y=edge_y, z=edge_z,
        mode="lines",
        line=dict(color="#0F172A", width=3),
        name=plane_name,
        hoverinfo="text",
        hovertext=plane_name,
        showlegend=True,
    ))
    fig.add_trace(go.Scatter3d(
        x=[0.0], y=[0.0], z=[-r_h - 40.0],
        mode="text",
        text=[plane_name],
        textfont=dict(size=12, color="#0F172A"),
        name=plane_name,
        hoverinfo="text",
        hovertext=plane_name,
        showlegend=False,
    ))


def create_3d_cad_model_figure(
    run_data: Dict[str, Any],
    branch_data: Dict[str, Any],
    analysis_res: Dict[str, Any],
    pad_props: Optional[Dict[str, Any]] = None,
    branch_angle_deg: float = 90.0,
    fitting_type: Optional[str] = None,
    op_type: str = "New Construction",
) -> go.Figure:
    fig = go.Figure()
    op_type_hint = op_type

    # Geometrik parametreler (mm)
    run_od = float(run_data.get("OD_mm", 609.6))
    run_wt = float(run_data.get("WT_mm", 14.3))
    branch_od = float(branch_data.get("OD_mm", 273.0))
    branch_wt = float(branch_data.get("WT_mm", 9.3))

    r_h = run_od / 2.0
    r_b = branch_od / 2.0

    pad_props = pad_props or {}
    has_pad = pad_props.get("has_pad", False)
    t_pad = float(pad_props.get("T_pad", 10.0)) if has_pad else 0.0
    d_pad = float(pad_props.get("D_pad", branch_od * 1.6)) if has_pad else branch_od
    r_pad = d_pad / 2.0

    # Fitting tipi sınıflandırması
    ftype = (fitting_type or "").upper()
    is_weldolet = "WELDOLET" in ftype
    is_sockolet = "SOCKOLET" in ftype and not is_weldolet
    is_olet = is_weldolet or is_sockolet or ("OLET" in ftype and not is_weldolet and not is_sockolet)
    is_welding_tee = "WELDING TEE" in ftype or "FACTORY TEE" in ftype
    is_split_tee = "SPLIT TEE" in ftype
    is_saddle = "SADDLE" in ftype
    is_sleeve = is_split_tee or ("FULL ENCIRCLEMENT" in ftype) or ("SLEEVE" in ftype and not is_saddle)
    is_pad = ("REINFORCING PAD" in ftype or "PAD" in ftype) and not is_saddle and not is_sleeve
    is_fabricated = "FABRICATED" in ftype

    # Manşon basınç sınırı bilgisi (analysis_res içindeki split_tee dict'inden)
    st_info = analysis_res.get("split_tee") or {}
    pressure_containing = bool(st_info.get("sleeve_pressure_containing", True))
    split_label = t("diagram.split_label_pressure", "Basınçlı") if pressure_containing else t("diagram.split_label_reinforce", "Takviye")

    beta_deg = float(analysis_res.get("branch_angle_deg", branch_angle_deg or 90.0))
    beta_rad = math.radians(beta_deg)
    cos_b = math.cos(beta_rad)
    sin_b = math.sin(beta_rad)

    d_hole = float(analysis_res.get("d_hole", branch_od))
    min_welds = analysis_res.get("min_welds") or {}

    # Boyutlar
    # Manşon gerçek boyu: D_pad (sleeve tipinde pad_props.D_pad = sleeve_length_mm)
    l_sleeve_real = float(
        st_info.get("sleeve_length_mm") or (pad_props or {}).get("D_pad") or 0.0
    )
    l_header = max(run_od * 1.8, d_pad * 2.2, (l_sleeve_real + run_od * 0.6) if l_sleeve_real else 0.0, 500.0)
    h_branch = max(branch_od * 1.5, 250.0)

    # Fitting gövde boyları
    h_olet = max(r_b * 1.3, 65.0)          # Weldolet (uzun integral)
    h_sock = max(r_b * 0.55, 32.0)         # Sockolet (kısa)
    h_neck = max(r_b * 0.9, 55.0)          # Welding tee boynu

    # Manşon / eyer kalınlığı — gerçek T_sleeve_mm tercih edilir (tahmin yok)
    if is_sleeve:
        if st_info.get("T_sleeve_mm"):
            t_sleeve = float(st_info["T_sleeve_mm"])
        elif has_pad and t_pad > 0:
            t_sleeve = t_pad
        else:
            t_sleeve = max(6.0, run_wt * 0.75)
    elif is_saddle:
        t_sleeve = t_pad if has_pad and t_pad > 0 else max(5.0, run_wt * 0.6)
    else:
        t_sleeve = 0.0

    # Manşon boyu: gerçek sleeve_length, yoksa 2·d (Appendix F)
    l_sleeve = l_sleeve_real if l_sleeve_real > 0 else max(2.0 * d_hole, branch_od * 2.0, 300.0)

    # Branşman borusunun başlangıç yüksekliği (fitting tipine göre)
    if is_olet:
        branch_start = r_h + (h_olet if is_weldolet else h_sock)
    elif is_welding_tee:
        branch_start = r_h + h_neck
    elif is_sleeve:
        branch_start = r_h + t_sleeve + r_b * 0.15
    elif is_saddle:
        branch_start = r_h + t_sleeve + r_b * 0.1
    else:
        branch_start = r_h * 0.98

    # -------------------------------------------------------------
    # 1. 3D ANA BORU (HEADER CYLINDER)
    # -------------------------------------------------------------
    n_x = 48
    n_theta = 60
    x_grid = np.linspace(-l_header / 2.0, l_header / 2.0, n_x)
    theta_grid = np.linspace(0, 2 * np.pi, n_theta)
    X_h, THETA_h = np.meshgrid(x_grid, theta_grid)
    Y_h = r_h * np.cos(THETA_h)
    Z_h = r_h * np.sin(THETA_h)

    fig.add_trace(go.Surface(
        x=X_h, y=Y_h, z=Z_h,
        colorscale=[[0, "#64748B"], [0.5, "#94A3B8"], [1, "#CBD5E1"]],
        showscale=False, opacity=0.40,
        name=t("diagram.header_pipe_name", "Ana Hat (Header Pipe)"),
        hoverinfo="text",
        hovertext=t("diagram.header_pipe_hover", "Ana Boru (Header): OD = {run_od:.1f} mm, WT = {run_wt:.1f} mm", run_od=run_od, run_wt=run_wt),
        lighting=dict(ambient=0.4, diffuse=0.6, specular=0.5, roughness=0.3)
    ))

    # -------------------------------------------------------------
    # 3.5 SEÇİLEN FİTTİNG'E GÖRE GÖVDE KATMANLARI
    # -------------------------------------------------------------
    def _frustum(z0, z1, r0, r1, nz=30, nphi=50, color=None, name=None, hovertext=None, opacity=0.98):
        z = np.linspace(z0, z1, nz)
        phi = np.linspace(0, 2 * np.pi, nphi)
        ZZ, PHI = np.meshgrid(z, phi)
        frac = (ZZ - z0) / max(1e-9, (z1 - z0))
        RR = r0 + (r1 - r0) * frac
        XX = RR * np.cos(PHI)
        YY = RR * np.sin(PHI)
        cs = color or [[0, "#B45309"], [0.5, "#D97706"], [1, "#F59E0B"]]
        fig.add_trace(go.Surface(
            x=XX, y=YY, z=ZZ, colorscale=cs, showscale=False, opacity=opacity,
            name=name, hoverinfo="text", hovertext=hovertext,
            lighting=dict(ambient=0.5, diffuse=0.8, specular=0.7, roughness=0.2)
        ))

    if is_olet:
        if is_sockolet:
            # Sockolet: kısa, bodur gövde + üstte soket yuvası halkası
            _frustum(r_h * 0.99, r_h + h_sock, r_b * 1.5, r_b, 20, 48,
                     [[0, "#7C2D12"], [0.5, "#B45309"], [1, "#F59E0B"]],
                     t("diagram.sockolet_body", "Sockolet Gövdesi (Forged)"),
                     t("diagram.sockolet_hover", "Sockolet: kısa soket-yuvalı dövme gövde (MSS SP-97)"))
            # Soket yuvası üst halkası
            phi = np.linspace(0, 2 * np.pi, 48)
            fig.add_trace(_ring_trace(
                phi, r_b * np.cos(phi), r_b * np.sin(phi),
                np.full_like(phi, r_h + h_sock), "#78350F", 3,
                t("diagram.socket_bore_name", "Soket Yuvası (Socket Bore)"),
                t("diagram.socket_bore_hover", "Sockolet soket yuvası (Socket Bore)")
            ))
        else:
            # Weldolet: uzun konik integral gövde
            _frustum(r_h * 0.99, r_h + h_olet, r_b * 1.3, r_b * 0.9, 26, 50,
                     [[0, "#B45309"], [0.5, "#D97706"], [1, "#F59E0B"]],
                     t("diagram.weldolet_body", "Weldolet Gövdesi (Forged)"),
                     t("diagram.weldolet_hover", "Weldolet: uzun integral takviyeli dövme gövde (MSS SP-97)"))
            # Weldolet taban halkası (ana hatta oturma)
            phi = np.linspace(0, 2 * np.pi, 50)
            fig.add_trace(_ring_trace(
                phi, r_b * 1.3 * np.cos(phi), r_b * 1.3 * np.sin(phi),
                np.full_like(phi, r_h + 1.0), "#92400E", 3,
                t("diagram.weldolet_base_name", "Weldolet Tabanı"),
                t("diagram.weldolet_base_hover", "Weldolet ana hatta oturma (base)")
            ))

    elif is_welding_tee:
        # Tam fabrika Welding Tee: geniş yaka + branşman namlusu
        _frustum(r_h * 0.99, r_h + h_neck, r_b * 1.5, r_b, 26, 50,
                 [[0, "#334155"], [0.5, "#475569"], [1, "#64748B"]],
                 t("diagram.welding_tee_neck", "Welding Tee Yaka & Boyun (Factory)"),
                 t("diagram.welding_tee_hover", "Fabrika welding tee: geniş yaka + kalın boyun (ASME B16.9)"))
        # Yaka üst kenar halkası
        phi = np.linspace(0, 2 * np.pi, 50)
        fig.add_trace(_ring_trace(
            phi, r_b * np.cos(phi), r_b * np.sin(phi),
            np.full_like(phi, r_h + h_neck), "#1E293B", 3,
            t("diagram.tee_neck_end", "Tee Boyun Ucu"),
            t("diagram.tee_neck_end_hover", "Welding tee branşman namlusu başlangıcı")
        ))

    elif is_sleeve:
        # Full encirclement manşon: ana hattı saran tam silindir
        r_slv = r_h + t_sleeve
        n_xs = 34
        n_ths = 50
        xs = np.linspace(-l_sleeve / 2.0, l_sleeve / 2.0, n_xs)
        ths = np.linspace(0, 2 * np.pi, n_ths)
        XS, THS = np.meshgrid(xs, ths)
        YS = r_slv * np.cos(THS)
        ZS = r_slv * np.sin(THS)
        color = [[0, "#164E63"], [0.5, "#0891B2"], [1, "#67E8F9"]] if pressure_containing else \
                [[0, "#164E63"], [0.5, "#06B6D4"], [1, "#67E8F9"]]
        hover_extra = (
            t("diagram.sleeve_hover_extra", " | 831.4.2(j) basınç taşıyan uç çevresel kaynaklı")
            if (pressure_containing and op_type_hint == "Hot Tap")
            else ""
        )
        fig.add_trace(go.Surface(
            x=XS, y=YS, z=ZS, colorscale=color, showscale=False, opacity=0.55,
            name=t("diagram.sleeve_name", "Full Encirclement Sleeve (Manşon)"),
            hoverinfo="text",
            hovertext=(
                t("diagram.sleeve_hover", "{split_label} manşon: T_sleeve = {t_sleeve:.1f} mm, Boy = {l_sleeve:.0f} mm (Appendix F 2d = {d2:.0f} mm)", split_label=split_label, t_sleeve=t_sleeve, l_sleeve=l_sleeve, d2=2.0 * d_hole)
                + hover_extra
            ),
            lighting=dict(ambient=0.5, diffuse=0.7, specular=0.6, roughness=0.3)
        ))
        # Boyuna kaynak hatları (ön + arka)
        for sy, sname in [(-r_slv, t("diagram.sleeve_weld_lower", "Manşon Alt Boyuna Kaynağı")), (r_slv, t("diagram.sleeve_weld_upper", "Manşon Üst Boyuna Kaynağı"))]:
            fig.add_trace(_ring_trace(
                np.linspace(-l_sleeve / 2.0, l_sleeve / 2.0, 20),
                np.linspace(-l_sleeve / 2.0, l_sleeve / 2.0, 20),
                np.full(20, sy), np.full(20, 0.0),
                "#F59E0B", 4, sname,
                t("diagram.sleeve_weld_hover", "Manşon boyuna kök kaynağı (backing strip / ASME B31.8-2025)")
            ))
        # Uç çevresel kaynak halkaları
        for ex in (-l_sleeve / 2.0, l_sleeve / 2.0):
            phi = np.linspace(0, 2 * np.pi, 50)
            fig.add_trace(_ring_trace(
                phi, np.full_like(phi, ex), r_slv * np.cos(phi), r_slv * np.sin(phi),
                "#F59E0B", 4, t("diagram.sleeve_circ_weld", "Manşon Uç Çevresel Kaynağı"),
                t("diagram.sleeve_circ_weld_hover", "Manşon uç çevresel (circumferential) kaynağı")
            ))

    elif is_saddle:
        # Yarım eyer manşonu: ana hattın üstünü saran kısmi silindir
        r_slv = r_h + t_sleeve
        n_xs = 30
        n_ths = 40
        xs = np.linspace(-l_sleeve / 2.0, l_sleeve / 2.0, n_xs)
        ths = np.linspace(-np.pi / 2.2, np.pi / 2.2, n_ths)  # üst yarım
        XS, THS = np.meshgrid(xs, ths)
        YS = r_slv * np.cos(THS)
        ZS = r_slv * np.sin(THS)
        fig.add_trace(go.Surface(
            x=XS, y=YS, z=ZS,
            colorscale=[[0, "#78350F"], [0.5, "#D97706"], [1, "#FBBF24"]],
            showscale=False, opacity=0.75,
            name=t("diagram.saddle_name", "Saddle (Yarım Eyer Manşonu)"),
            hoverinfo="text",
            hovertext=t("diagram.saddle_hover", "Saddle: T ≈ {t_sleeve:.1f} mm, Boy ≈ {l_sleeve:.0f} mm", t_sleeve=t_sleeve, l_sleeve=l_sleeve),
            lighting=dict(ambient=0.5, diffuse=0.7, specular=0.6, roughness=0.3)
        ))
        # Eyer boyuna kaynak kenarları
        for se in (-np.pi / 2.2, np.pi / 2.2):
            xs_l = np.linspace(-l_sleeve / 2.0, l_sleeve / 2.0, 20)
            fig.add_trace(_ring_trace(
                xs_l, xs_l,
                r_slv * np.cos(se) * np.ones_like(xs_l), r_slv * np.sin(se) * np.ones_like(xs_l),
                "#B45309", 4, t("diagram.saddle_weld", "Saddle Boyuna Kaynağı"),
                t("diagram.saddle_weld_hover", "Saddle kenar boyuna kaynağı")
            ))

    elif is_pad:
        # Takviye pedi aşağıda (bölüm 3) çizilir
        pass

    # -------------------------------------------------------------
    # 3. 3D TAKVİYE PEDİ (REINFORCEMENT SADDLE PAD) - pad & (pad tipi) için
    # -------------------------------------------------------------
    if is_pad and has_pad and t_pad > 0:
        n_pad_x = 25
        n_pad_th = 30
        pad_x_vals = np.linspace(-r_pad, r_pad, n_pad_x)
        max_pad_angle = min(np.pi / 2.5, (r_pad / r_h) * 1.1)
        pad_th_vals = np.linspace(-max_pad_angle, max_pad_angle, n_pad_th)
        PX, PTH = np.meshgrid(pad_x_vals, pad_th_vals)
        dist_sq = PX**2 + (r_h * PTH)**2
        valid_mask = (dist_sq >= (r_b * 0.95)**2) & (dist_sq <= r_pad**2)
        r_pad_total = r_h + t_pad
        PY = r_pad_total * np.sin(PTH)
        PZ = r_pad_total * np.cos(PTH)
        PZ_masked = np.where(valid_mask, PZ, np.nan)
        PY_masked = np.where(valid_mask, PY, np.nan)
        PX_masked = np.where(valid_mask, PX, np.nan)
        fig.add_trace(go.Surface(
            x=PX_masked, y=PY_masked, z=PZ_masked,
            colorscale=[[0, "#D97706"], [0.5, "#F59E0B"], [1, "#FDE68A"]],
            showscale=False, opacity=0.98,
            name=t("diagram.pad_saddle_name", "Takviye Pedi / Saddle (Reinforcement)"),
            hoverinfo="text",
            hovertext=t("diagram.pad_saddle_hover", "Takviye (A4): T = {t_pad:.1f} mm, D = {d_pad:.1f} mm", t_pad=t_pad, d_pad=d_pad),
            lighting=dict(ambient=0.5, diffuse=0.8, specular=0.7, roughness=0.2)
        ))
        # Vent deliği (yalnızca kapalı pad tipinde)
        if is_pad:
            wh_angle = max_pad_angle * 0.6
            wh_x = r_pad * 0.5
            wh_y = r_pad_total * np.sin(wh_angle)
            wh_z = r_pad_total * np.cos(wh_angle)
            fig.add_trace(go.Scatter3d(
                x=[wh_x], y=[wh_y], z=[wh_z],
                mode="markers+text",
                marker=dict(size=6, color="#0F172A", symbol="circle"),
                text=[t("diagram.weep_text_3d", "Weep Hole")], textposition="top center",
                name=t("diagram.weep_name", "Vent Deliği (Weep Hole)"),
                hoverinfo="text",
                hovertext=t("diagram.weep_hover_3d", "Takviye Pedi Gaz Tahliye Vent Deliği (ASME B31.8 831.4.1(c))")
            ))

    # -------------------------------------------------------------
    # 2. 3D BRANŞMAN BORUSU (BRANCH CYLINDER)
    # -------------------------------------------------------------
    n_z = 32
    n_phi = 50
    z_local = np.linspace(branch_start, branch_start + h_branch, n_z)
    phi_grid = np.linspace(0, 2 * np.pi, n_phi)
    Z_b_local, PHI_b = np.meshgrid(z_local, phi_grid)
    lat = _lateral_offset(Z_b_local, r_h, cos_b, sin_b)
    X_b = r_b * np.cos(PHI_b) + lat
    Y_b = r_b * np.sin(PHI_b)
    Z_b = Z_b_local

    fig.add_trace(go.Surface(
        x=X_b, y=Y_b, z=Z_b,
        colorscale=[[0, "#475569"], [0.5, "#64748B"], [1, "#94A3B8"]],
        showscale=False, opacity=0.60,
        name=t("diagram.branch_pipe_name", "Branşman (Branch Pipe)"),
        hoverinfo="text",
        hovertext=t("diagram.branch_pipe_hover", "Branşman: OD = {branch_od:.1f} mm, WT = {branch_wt:.1f} mm (Açı = {angle:.1f}°)", branch_od=branch_od, branch_wt=branch_wt, angle=beta_deg),
        lighting=dict(ambient=0.4, diffuse=0.7, specular=0.6, roughness=0.3)
    ))

    # Branşman açık ağız (bevel) halkası
    phi_top = np.linspace(0, 2 * np.pi, 50)
    z_top = branch_start + h_branch
    lat_top = _lateral_offset(z_top, r_h, cos_b, sin_b)
    fig.add_trace(_ring_trace(
        phi_top, r_b * np.cos(phi_top) + lat_top, r_b * np.sin(phi_top),
        np.full_like(phi_top, z_top), "#94A3B8", 3,
        t("diagram.branch_bevel_name", "Branşman Açık Ağız (Bevel)"),
        t("diagram.branch_bevel_hover", "Branşman borusu açık uç / kaynak ağzı")
    ))

    # -------------------------------------------------------------
    # 4. 3D KAYNAK DİKİŞİ HALKALARI (FILLET WELD BEADS)
    # -------------------------------------------------------------
    # Kaynak halkası yarıçapı fitting'e göre: olet/tee = r_b + W1; pad/sleeve = ped kenarı
    weld_phi = np.linspace(0, 2 * np.pi, 50)
    w_leg = float(min_welds.get("W1_min", 4.0) or 4.0)
    if is_olet or is_welding_tee or (not has_pad and not is_sleeve and not is_saddle):
        w_ring_r = r_b + w_leg
    else:
        w_ring_r = min(r_b + w_leg, r_pad)
    weld_top_z = r_h + (t_pad if (is_pad or is_saddle) and has_pad else 0.0)
    w_x = w_ring_r * np.cos(weld_phi)
    w_y = w_ring_r * np.sin(weld_phi)
    w_z = np.sqrt(np.maximum(0.0, (r_h + (t_pad if is_pad and has_pad else 0.0))**2 - w_y**2)) + 2.0
    fig.add_trace(_ring_trace(
        weld_phi, w_x, w_y, w_z, "#A855F7", 6,
        t("diagram.weld_bead_name", "Kaynak Dikişi (Fillet Weld)"),
        t("diagram.weld_bead_hover", "ASME B31.8-2025 Fig. I-1.1-1 köşe kaynağı (min W1 = {w_leg:.1f} mm, 3B/8 ≥ 6.35)", w_leg=w_leg)
    ))

    # d_hole açık ağız dash halkası (branşman geçişinde)
    d_hole_ring_phi = np.linspace(0, 2 * np.pi, 50)
    r_hole_3d = d_hole / 2.0
    fig.add_trace(go.Scatter3d(
        x=r_hole_3d * np.cos(d_hole_ring_phi),
        y=r_hole_3d * np.sin(d_hole_ring_phi),
        z=np.full_like(d_hole_ring_phi, r_h + 0.5),
        mode="lines",
        line=dict(color="#0284C7", width=4, dash="dash"),
        name=t("diagram.d_hole_3d_name", "d_hole ({basis})", basis=analysis_res.get('d_hole_basis') or 'ID'),
        hoverinfo="text",
        hovertext=t("diagram.d_hole_3d_hover", "Açıklık delik çapı d = {d:.1f} mm ({basis}) — 831.4.1(c)", d=d_hole, basis=analysis_res.get('d_hole_basis') or 'ID'),
        showlegend=True,
    ))

    # Pad/Saddle dış kaynağı
    if is_pad and has_pad:
        pw_phi = np.linspace(0, 2 * np.pi, 60)
        pw_x = r_pad * np.cos(pw_phi)
        pw_y = (r_pad * 0.7) * np.sin(pw_phi)
        pw_z = np.sqrt(np.maximum(0.0, r_h**2 - pw_y**2))
        fig.add_trace(_ring_trace(
            pw_phi, pw_x, pw_y, pw_z, "#9333EA", 5,
            t("diagram.pad_outer_weld_name", "Pad Dış Kaynak Dikişi"),
            t("diagram.pad_outer_weld_hover_3d", "Pad-Ana Hat Çevresel Kaynak Dikişi")
        ))

    # -------------------------------------------------------------
    # 5. EBAT ETİKETLERİ (DIMENSION LABELS)
    # -------------------------------------------------------------
    labels = []
    labels.append(dict(
        x=[l_header / 2.0], y=[r_h + 20], z=[0.0], text=[t("diagram.dim_text_od", "OD {od:.0f} mm", od=run_od)],
        color="#334155", name=t("diagram.dim_header_od", "Ebat: Ana Hat OD")))
    labels.append(dict(
        x=[lat_top], y=[0.0], z=[z_top + 40], text=[t("diagram.dim_text_od", "OD {od:.0f} mm", od=branch_od)],
        color="#334155", name=t("diagram.dim_branch_od", "Ebat: Branşman OD")))
    labels.append(dict(
        x=[0.0], y=[0.0], z=[r_h - 40], text=[t("diagram.dim_text_angle", "Açı {angle:.0f}°", angle=beta_deg)],
        color="#334155", name=t("diagram.dim_branch_angle", "Ebat: Branşman Açısı")))
    if is_sleeve or is_saddle:
        labels.append(dict(
            x=[l_sleeve / 2.0 + 30], y=[0.0], z=[0.0], text=[t("diagram.dim_text_t_approx", "T ≈ {t:.0f} mm", t=t_sleeve)],
            color="#0E7490", name=t("diagram.dim_sleeve_thickness", "Ebat: Manşon Kalınlığı")))
    if is_pad and has_pad:
        labels.append(dict(
            x=[r_pad + 20], y=[0.0], z=[0.0], text=[t("diagram.dim_text_t", "T {t:.0f} mm", t=t_pad)],
            color="#92400E", name=t("diagram.dim_pad_thickness", "Ebat: Pad Kalınlığı")))

    for lab in labels:
        fig.add_trace(go.Scatter3d(
            x=lab["x"], y=lab["y"], z=lab["z"],
            mode="text",
            text=lab["text"],
            textfont=dict(size=12, color=lab["color"]),
            name=lab["name"], hoverinfo="text", hovertext=lab["text"],
            showlegend=True
        ))

    # -------------------------------------------------------------
    # 5b. KESİT DÜZLEMİ (y=0): 2D profil yarı saydam kesit kartı
    # -------------------------------------------------------------
    _add_2d_section_plane(
        fig, run_data, branch_data, analysis_res, pad_props,
        branch_angle_deg, fitting_type, op_type, r_h,
    )

    # -------------------------------------------------------------
    # 6. 3D CAD LAYOUT & KAMERA
    # -------------------------------------------------------------
    _title_3d = t(
        "diagram.title_3d",
        "<b>3D CAD İnteraktif Boru & Branşman Modeli</b> — {run_od:.0f} mm × {branch_od:.0f} mm (Açı: {angle:.1f}°)",
        run_od=run_od, branch_od=branch_od, angle=beta_deg,
    )
    _title_3d += f" | Fitting: {fitting_type or 'Fabricated Branch'}"
    if is_sleeve:
        _title_3d += f" | {split_label}"
    fig.update_layout(
        title=dict(
            text=_title_3d,
            font=dict(size=15, color="#0F172A", family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif")
        ),
        scene=dict(
            xaxis=dict(title=t("diagram.axis_length_x", "Uzunluk X (mm)"), showbackground=True, backgroundcolor="#F1F5F9", gridcolor="#CBD5E1"),
            yaxis=dict(title=t("diagram.axis_width_y", "Genişlik Y (mm)"), showbackground=True, backgroundcolor="#F1F5F9", gridcolor="#CBD5E1"),
            zaxis=dict(title=t("diagram.axis_height_z", "Yükseklik Z (mm)"), showbackground=True, backgroundcolor="#F8FAFC", gridcolor="#CBD5E1"),
            aspectmode="data",
            camera=dict(eye=dict(x=1.6, y=-1.6, z=1.3), up=dict(x=0, y=0, z=1))
        ),
        paper_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5, font=dict(size=10)),
        margin=dict(l=20, r=20, t=50, b=50),
        height=600,
    )

    return fig
