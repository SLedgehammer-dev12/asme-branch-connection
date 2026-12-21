"""
ASME B31.8 Pipeline Designer
Gerçekçi 3D CAD Kesit Görüntüleyici (Branch Connection Cutaway Viewer)

Engine mantığı İÇERMEZ: yalnızca `run`/`branch` sözlüklerinden ve `ar`
(analysis_results) çıktısından geometri ve hazır hesap değerlerini okur,
JSON payload üretir ve Streamlit `components.v1.html` üzerinden satır-içi
(inline) vanilla-canvas 3D CAD görüntüleyiciyi çalıştırır. Harici CDN veya
ek bağımlılık YOKTUR; PyInstaller ile sorunsuz paketlenir.

Sorumluluk sınırı: bu modül yalnızca görselleştirme katmanıdır. Hesaplama,
karar matrisi ve alan telafisi değerleri `engine.py` tarafından üretilir.
"""

import json
import math

import streamlit as st


def _f(value, default=0.0):
    """Robust float coercion (None/boş/geçersiz -> default)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return float(default)
    if not math.isfinite(v):
        return float(default)
    return v


def _classify_fit(ftype):
    """Fitting tipini 3D gövde sınıfına çevirir."""
    ftype = (ftype or "").upper()
    is_weldolet = "WELDOLET" in ftype
    is_sockolet = "SOCKOLET" in ftype and not is_weldolet
    is_olet = is_weldolet or is_sockolet or ("OLET" in ftype)
    is_welding_tee = "WELDING TEE" in ftype or "FACTORY TEE" in ftype
    is_split_tee = "SPLIT TEE" in ftype
    is_saddle = "SADDLE" in ftype
    is_sleeve = is_split_tee or ("FULL ENCIRCLEMENT" in ftype) or ("SLEEVE" in ftype and not is_saddle)
    is_pad = ("REINFORCING PAD" in ftype) or (("PAD" in ftype) and not is_saddle and not is_sleeve)

    if is_weldolet:
        kind = "weldolet"
    elif is_sockolet:
        kind = "sockolet"
    elif is_olet:
        kind = "olet"
    elif is_welding_tee:
        kind = "welding_tee"
    elif is_split_tee:
        kind = "split_tee"
    elif is_saddle:
        kind = "saddle"
    elif is_sleeve:
        kind = "sleeve"
    elif is_pad:
        kind = "pad"
    else:
        kind = "fabricated"

    return {
        "kind": kind,
        "is_weldolet": is_weldolet,
        "is_sockolet": is_sockolet,
        "is_olet": is_olet,
        "is_welding_tee": is_welding_tee,
        "is_split_tee": is_split_tee,
        "is_saddle": is_saddle,
        "is_sleeve": is_sleeve,
        "is_pad": is_pad,
    }


def build_geometry_payload(run, branch, ar, fitting_type, pad_props, weld_legs,
                           branch_angle_deg=90.0, compact=False):
    """Saf (test edilebilir) fonksiyon: 3D görüntüleyici için JSON-serileştirilebilir
    geometri ve hazır hesap özeti payload'ı üretir. Hiçbir mühendislik hesabı yapmaz.
    """
    run = run or {}
    branch = branch or {}
    ar = ar or {}
    pad_props = pad_props or {}
    weld_legs = weld_legs or {}

    run_od = max(_f(run.get("OD_mm"), 609.6), 1.0)
    run_wt = max(_f(run.get("WT_mm"), 14.3), 0.1)
    branch_od = max(_f(branch.get("OD_mm"), 273.0), 1.0)
    branch_wt = max(_f(branch.get("WT_mm"), 9.3), 0.1)

    wt_h_net = _f(ar.get("wt_h_net"), run_wt - 1.5)
    if wt_h_net <= 0:
        wt_h_net = max(run_wt - 1.5, 1.0)
    wt_b_net = _f(ar.get("wt_b_net"), branch_wt - 1.5)
    if wt_b_net <= 0:
        wt_b_net = max(branch_wt - 1.5, 1.0)

    t_h_req = _f(ar.get("t_h_mm"), wt_h_net * 0.5)
    t_b_req = _f(ar.get("t_b_mm"), wt_b_net * 0.5)
    beta = _f(ar.get("branch_angle_deg"), branch_angle_deg)
    if beta <= 0 or beta >= 180:
        beta = 90.0

    d_hole = _f(ar.get("d_hole"), branch_od)
    if d_hole <= 0:
        d_hole = branch_od
    d_hole_basis = str(ar.get("d_hole_basis") or "")
    l_eff = _f(ar.get("L_eff"), 2.5 * wt_h_net)

    r_h = run_od / 2.0
    r_h_in = max(r_h - wt_h_net, r_h * 0.12)
    r_b = branch_od / 2.0
    r_b_in = max(r_b - wt_b_net, r_b * 0.12)

    cf = _classify_fit(fitting_type)
    st_info = ar.get("split_tee") if isinstance(ar.get("split_tee"), dict) else {}
    has_pad = bool(pad_props.get("has_pad", False))
    t_pad = _f(pad_props.get("T_pad"), 10.0) if has_pad else 0.0
    d_pad = _f(pad_props.get("D_pad"), branch_od * 1.6) if has_pad else branch_od
    r_pad = d_pad / 2.0

    if cf["is_sleeve"]:
        t_sleeve = _f(st_info.get("T_sleeve_mm"), t_pad if t_pad > 0 else max(6.0, run_wt * 0.75))
        l_sleeve = _f(st_info.get("sleeve_length_mm"), d_pad if d_pad > branch_od else max(2.0 * d_hole, branch_od * 2.0, 300.0))
        pressure = bool(st_info.get("sleeve_pressure_containing", True))
    elif cf["is_saddle"]:
        t_sleeve = t_pad if t_pad > 0 else max(5.0, run_wt * 0.6)
        l_sleeve = d_pad if d_pad > branch_od else max(2.0 * d_hole, branch_od * 2.0, 300.0)
        pressure = False
    else:
        t_sleeve = 0.0
        l_sleeve = 0.0
        pressure = False

    if cf["is_weldolet"]:
        h_body = max(r_b * 0.95, 55.0)
        r_base, r_top = r_b * 1.48, r_b * 1.02
    elif cf["is_sockolet"]:
        h_body = max(r_b * 0.70, 42.0)
        r_base, r_top = r_b * 1.56, r_b * 1.15
    elif cf["is_olet"]:
        h_body = max(r_b * 0.9, 45.0)
        r_base, r_top = r_b * 1.42, r_b * 1.03
    elif cf["is_welding_tee"]:
        h_body = max(r_b * 0.95, 60.0)
        r_base, r_top = r_b * 1.5, r_b * 1.04
    else:
        h_body = 0.0
        r_base = r_b
        r_top = r_b

    half_len = max(run_od * 0.9, d_hole * 1.6, (l_sleeve / 2.0 + run_od * 0.3) if l_sleeve else 0.0, 300.0)
    branch_h = max(branch_od * 1.5, l_eff * 1.6, 250.0)

    sif_raw = ar.get("sif") if isinstance(ar.get("sif"), dict) else {}
    mw_raw = ar.get("min_welds") if isinstance(ar.get("min_welds"), dict) else {}
    ht_raw = ar.get("hot_tap") if isinstance(ar.get("hot_tap"), dict) else None
    hy_raw = ar.get("hydrotest") if isinstance(ar.get("hydrotest"), dict) else {}

    calc_hot_tap = None
    if ht_raw:
        t_eff_raw = ht_raw.get("t_effective_mm") if ht_raw.get("t_effective_mm") is not None else ht_raw.get("t_eff_mm")
        d_pen_raw = ht_raw.get("d_penetration_mm") if ht_raw.get("d_penetration_mm") is not None else ht_raw.get("d_pen_mm")
        if ht_raw.get("derating_pct") is not None:
            derat_raw = ht_raw.get("derating_pct")
        elif ht_raw.get("derating_ratio") is not None:
            derat_raw = _f(ht_raw.get("derating_ratio"), 0.0) * 100.0
        else:
            derat_raw = 0.0
        calc_hot_tap = {
            "P_safe_MPa": _f(ht_raw.get("P_safe_MPa"), 0.0),
            "t_eff_mm": _f(t_eff_raw, 0.0),
            "d_pen_mm": _f(d_pen_raw, 0.0),
            "pass": ht_raw.get("pass"),
            "derating_pct": _f(derat_raw, 0.0),
        }

    calc_split = None
    if st_info:
        calc_split = {
            "status": str(st_info.get("status", "")),
            "T_sleeve_mm": _f(st_info.get("T_sleeve_mm"), 0.0),
            "sleeve_length_mm": _f(st_info.get("sleeve_length_mm"), 0.0),
            "sleeve_pressure_containing": bool(st_info.get("sleeve_pressure_containing", True)),
        }

    op_type_val = str(ar.get("op_type") or ("Hot Tap" if calc_hot_tap else ""))

    return {
        "compact": bool(compact),
        "run": {
            "OD": run_od, "WT": run_wt, "WT_net": wt_h_net,
            "R": r_h, "Ri": r_h_in, "NPS": str(run.get("NPS", "")),
            "Grade": str(run.get("Grade", "")), "Standard": str(run.get("Standard", "")),
        },
        "branch": {
            "OD": branch_od, "WT": branch_wt, "WT_net": wt_b_net,
            "R": r_b, "Ri": r_b_in, "NPS": str(branch.get("NPS", "")),
        },
        "angle_deg": beta,
        "d_hole": d_hole,
        "d_hole_basis": d_hole_basis,
        "L_eff": l_eff,
        "t_h_req": t_h_req,
        "t_b_req": t_b_req,
        "areas": {
            "A1": _f(ar.get("A1"), 0.0),
            "A2": _f(ar.get("A2"), 0.0),
            "A3": _f(ar.get("A3"), 0.0),
            "A4": _f(ar.get("A4"), 0.0),
            "A_req": _f(ar.get("A_req"), 0.0),
            "A_avail": _f(ar.get("A_avail"), 0.0),
        },
        "fitting_type": fitting_type or "FABRICATED BRANCH (Takviyesiz)",
        "fit": {
            "kind": cf["kind"],
            "h_body": h_body,
            "r_base": r_base,
            "r_top": r_top,
            "t_sleeve": t_sleeve,
            "l_sleeve": l_sleeve,
            "t_pad": t_pad,
            "r_pad": r_pad,
            "has_pad": has_pad,
            "weep": bool(cf["is_pad"] and has_pad and t_pad > 0),
            "pressure": pressure,
        },
        "weld": {
            "inner": _f(weld_legs.get("inner"), 6.0),
            "outer": _f(weld_legs.get("outer"), 6.0),
        },
        "calc": {
            "overall_pass": ar.get("overall_pass"),
            "branch_angle_warning": ar.get("branch_angle_warning"),
            "need_reinf": bool(ar.get("Need_Reinf", False)),
            "missing_area": _f(ar.get("Missing"), 0.0),
            "stress_ratio": _f(ar.get("Stress_Ratio"), 0.0),
            "d_ratio": _f(ar.get("d_ratio"), 0.0),
            "P_MPa": _f(ar.get("P_MPa"), 0.0),
            "W_p": _f(ar.get("W_p"), 0.0),
            "sif": {"ii": _f(sif_raw.get("ii"), 0.0), "io": _f(sif_raw.get("io"), 0.0)},
            "min_welds": {
                "w_inner_min": _f(mw_raw.get("w_inner_min"), 0.0),
                "w_outer_min": _f(mw_raw.get("w_outer_min"), 0.0),
                "t_c_min": _f(mw_raw.get("t_c_min"), 0.0),
            },
            "hot_tap": calc_hot_tap,
            "split_tee": calc_split,
            "hydrotest": {
                "P_test_bar": _f(hy_raw.get("P_test_bar"), 0.0),
                "test_factor": _f(hy_raw.get("test_factor"), 0.0),
            },
        },
        "half_len": half_len,
        "branch_h": branch_h,
        "is_exempt": bool(ar.get("is_exempt", False)),
        "op_type": op_type_val,
    }


# ---------------------------------------------------------------------------
# Satır-içi HTML/JS 3D CAD görüntüleyici (harici CDN yok, tek dosya, PyInstaller dostu)
# ---------------------------------------------------------------------------
_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html,body{margin:0;padding:0;height:100%;overflow:hidden;background:#eef2f7;
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;}
  #wrap{position:relative;width:100%;height:100%;}
  #cv{display:block;width:100%;height:100%;cursor:grab;}
  #cv.drag{cursor:grabbing;}
  #bar{position:absolute;top:6px;left:6px;display:flex;flex-wrap:wrap;gap:4px;z-index:5;max-width:64%;}
  #bar button{font:600 11px/1 system-ui,sans-serif;color:#0f172a;background:rgba(255,255,255,.95);
    border:1px solid #cbd5e1;border-radius:6px;padding:5px 8px;cursor:pointer;
    box-shadow:0 1px 2px rgba(15,23,42,.08);}
  #bar button.on{background:#1d4ed8;color:#fff;border-color:#1d4ed8;}
  #bar button.preset{color:#334155;}
  #legend{position:absolute;top:6px;right:6px;z-index:5;font:600 10.5px/1.4 system-ui,sans-serif;
    color:#1e293b;background:rgba(255,255,255,.92);border:1px solid #cbd5e1;
    border-radius:6px;padding:6px 9px;max-width:34%;pointer-events:none;}
  #legend .f{color:#0f766e;}
  #calcHud{position:absolute;bottom:8px;left:8px;z-index:5;pointer-events:none;
    background:rgba(255,255,255,.92);border:1px solid #cbd5e1;border-radius:8px;
    padding:7px 10px;max-width:370px;font:500 10.5px/1.45 system-ui,sans-serif;color:#0f172a;
    box-shadow:0 3px 10px rgba(15,23,42,.1);}
  #calcHud.dark{background:rgba(15,23,42,.88);border-color:#334155;color:#e2e8f0;}
  #calcHud .hud-top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px;}
  #calcHud .pill{font:700 9.5px/1 system-ui,sans-serif;padding:3px 7px;border-radius:999px;}
  #calcHud .pill.ok{background:#dcfce7;color:#15803d;border:1px solid #86efac;}
  #calcHud .pill.fail{background:#fee2e2;color:#b91c1c;border:1px solid #fca5a5;}
  #calcHud .pill.exempt{background:#dbeafe;color:#1d4ed8;border:1px solid #93c5fd;}
  #calcHud .bar-bg{height:6px;background:#cbd5e1;border-radius:999px;overflow:hidden;margin:4px 0;}
  #calcHud.dark .bar-bg{background:#334155;}
  #calcHud .bar-fg{height:100%;border-radius:999px;}
  #calcHud .ht-box{margin-top:4px;padding:3px 6px;border-radius:5px;font-weight:600;}
  #calcHud .ht-ok{background:#dcfce7;color:#15803d;}
  #calcHud .ht-fail{background:#fee2e2;color:#b91c1c;}
</style>
</head>
<body>
<div id="wrap">
  <canvas id="cv"></canvas>
  <div id="bar">
    <button id="bCut" class="on">Kesit</button>
    <button id="bFull">Tam model</button>
    <button id="bExplode">Patlat</button>
    <button id="bFlange">Flanş</button>
    <button id="bLabel" class="on">Etiketler</button>
    <button id="bCalc" class="on">Hesaplar</button>
    <button id="bZone">Takviye Zonu</button>
    <button id="bTheme">Koyu</button>
    <button id="bReset">Sıfırla</button>
    <button id="bIso" class="preset">İzo</button>
    <button id="bCross" class="preset">Ön</button>
    <button id="bSide" class="preset">Yan</button>
    <button id="bTop" class="preset">Üst</button>
  </div>
  <div id="legend"></div>
  <div id="calcHud"></div>
</div>
<script>
(function(){
"use strict";
const P = __PAYLOAD__;

const isCompact = !!P.compact;
const F = P.fit;
const C = P.calc || {};
const isHotTap = !!(C.hot_tap || (P.op_type && P.op_type.toLowerCase().indexOf('hot tap') !== -1));

let yaw = 0.62, pitch = 0.42, zoom = 1.0;
let cutaway = true, showLabels = true, showCalc = !isCompact, showZone = false, darkBg = false;
let exploded = false;
let showFlange = isHotTap || F.kind === 'split_tee';
let drag = null;
const PRESETS = {
  iso:   {yaw: 0.62, pitch: 0.42, zoom: 1.0},
  cross: {yaw: 0.0,  pitch: 0.02, zoom: 1.05},
  side:  {yaw: 1.57, pitch: 0.06, zoom: 1.02},
  top:   {yaw: 0.5,  pitch: 1.45, zoom: 1.0},
};

const cv = document.getElementById('cv');
const ctx = cv.getContext('2d');
let W = 0, H = 0, dpr = 1;

function resize(){
  dpr = window.devicePixelRatio || 1;
  W = cv.clientWidth || 640;
  H = cv.clientHeight || 400;
  cv.width = Math.round(W * dpr);
  cv.height = Math.round(H * dpr);
}
resize();
window.addEventListener('resize', function(){ resize(); render(); });

// --- Geometry ---
const R   = P.run.R,   Ri  = P.run.Ri;
const Rb  = P.branch.R, Rbi = P.branch.Ri;
const beta = P.angle_deg, betaRad = beta * Math.PI / 180;
const cosB = Math.cos(betaRad), sinB = Math.sin(betaRad);
const dHole = P.d_hole, rHole = dHole / 2;
const LEff = Math.max(P.L_eff, 1);
const halfLen = P.half_len, branchH = P.branch_h;
const weldIn = Math.max(P.weld.inner || 6, 4);
const weldOut = Math.max(P.weld.outer || 6, 4);
const alpha = betaRad - Math.PI / 2;
const safeSinB = Math.max(sinB, 0.25);
const sTopBranch = Math.abs(Rb * cosB / safeSinB) + branchH;

const maxExtent = Math.max(
  R * 2.5,
  halfLen * 1.12,
  R + sTopBranch * sinB + Rb * 1.5,
  sTopBranch * Math.abs(cosB) + Rb * 2.0,
  (F.l_sleeve || 0) / 2 + R
);
const camDist = maxExtent * 3.6;
let pipeOp = cutaway ? 0.96 : 0.42;

function expBranchOff(){ return exploded ? Math.max(R * 0.42, 75) : 0; }
function expPadOff(){ return exploded ? Math.max(R * 0.20, 34) : 0; }

function rotZ(v, a){
  const c = Math.cos(a), s = Math.sin(a);
  return {x: v.x*c - v.y*s, y: v.x*s + v.y*c, z: v.z};
}

function viewTransform(pt){
  const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
  const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
  const x1 = pt.x * cosY + pt.z * sinY;
  const z1 = -pt.x * sinY + pt.z * cosY;
  const y2 = pt.y * cosP - z1 * sinP;
  const z2 = pt.y * sinP + z1 * cosP;
  return {x: x1, y: y2, z: z2};
}

function project(pt){
  const v = viewTransform(pt);
  const baseScale = (Math.min(W, H) * 0.60 * zoom) / maxExtent;
  const persp = camDist / Math.max(camDist - v.z, maxExtent * 0.4);
  const s = baseScale * persp;
  return {x: W/2 + v.x*s, y: H/2 - v.y*s, depth: v.z, scale: s};
}

function branchCoord(sAx, xPerp, z, offY){
  const oy = offY !== undefined ? offY : expBranchOff();
  return {
    x: xPerp * sinB + sAx * cosB,
    y: R + oy - xPerp * cosB + sAx * sinB,
    z: z
  };
}

function branchSBot(xPerp, z){
  const ySurf = Math.sqrt(Math.max(R*R - Math.min(z*z, R*R*0.92), 1e-6));
  return (ySurf - R + xPerp * cosB) / safeSinB;
}

function wallPoint(t, s, r){
  return branchCoord(t, s * r, 0);
}

// --- Blinn-Phong 3D Surface Shading ---
function norm3(x,y,z){
  const L = Math.hypot(x,y,z) || 1;
  return {x:x/L, y:y/L, z:z/L};
}
const L1 = norm3(0.45, 0.78, 0.52);   // key warm-white light
const L2 = norm3(-0.65, 0.25, -0.55); // cool rim/fill light
const H1 = norm3(L1.x, L1.y, L1.z + 1.0);

function shadeQuad(pts, baseRGB, specStrength, shininess, alphaMul){
  const p0 = viewTransform(pts[0]), p1 = viewTransform(pts[1]), p2 = viewTransform(pts[2]);
  const ux = p1.x - p0.x, uy = p1.y - p0.y, uz = p1.z - p0.z;
  const vx = p2.x - p0.x, vy = p2.y - p0.y, vz = p2.z - p0.z;
  let nx = uy*vz - uz*vy, ny = uz*vx - ux*vz, nz = ux*vy - uy*vx;
  const nLen = Math.hypot(nx, ny, nz) || 1;
  nx /= nLen; ny /= nLen; nz /= nLen;
  if (nz < 0){ nx = -nx; ny = -ny; nz = -nz; } // double-sided cutaway faces

  const diff1 = Math.max(0, nx*L1.x + ny*L1.y + nz*L1.z);
  const diff2 = Math.max(0, nx*L2.x + ny*L2.y + nz*L2.z);
  const ndoth = Math.max(0, nx*H1.x + ny*H1.y + nz*H1.z);
  const spec = Math.pow(ndoth, shininess || 18) * (specStrength || 0.35);
  const amb = 0.32;
  const lit = Math.min(1.25, amb + 0.62 * diff1 + 0.22 * diff2);

  const r = Math.min(255, Math.round(baseRGB[0] * lit + 255 * spec));
  const g = Math.min(255, Math.round(baseRGB[1] * lit + 255 * spec));
  const b = Math.min(255, Math.round(baseRGB[2] * lit + 255 * spec * 1.04));
  const a = Math.min(1.0, (alphaMul !== undefined ? alphaMul : pipeOp));
  return `rgba(${r},${g},${b},${a})`;
}

const MAT_STEEL  = [148, 168, 192];
const MAT_BORE   = [52, 65, 84];
const MAT_BEVEL  = [210, 220, 232];
const MAT_OLET   = [194, 118, 42];
const MAT_TEE    = [72, 130, 214];
const MAT_PAD    = [224, 132, 34];
const MAT_SLEEVE = [28, 168, 194];
const MAT_WELD   = [238, 165, 58];
const MAT_FLANGE = [110, 128, 152];
const MAT_BOLT   = [205, 213, 225];

const quads = [];
const lines = [];
const sections = [];

function pushLitQuad(p00, p10, p11, p01, rgb, spec, shine, strokeCol, lw, depthBias, alphaOverride){
  const pts = [p00, p10, p11, p01];
  const fill = shadeQuad(pts, rgb, spec, shine, alphaOverride);
  quads.push({pts, fill, stroke: strokeCol, lw: lw || 0.35, bias: depthBias || 0});
}

function inBranchOpening(x, theta){
  const y = R * Math.sin(theta), z = R * Math.cos(theta);
  if (Math.sin(theta) <= 0.06) return false;
  const xPerp = x * sinB - (y - R) * cosB;
  return Math.hypot(xPerp, z) < Rbi * 0.92;
}

// --- Run pipe cylinder (axis X) with bore cutout + 30° weld-prep end bevels ---
function addRunCylinder(){
  const nZ = 28, nT = 56;
  const bevelW = Math.min(P.run.WT * 0.75, 10);
  const runBodyStart = -halfLen + bevelW, runBodyEnd = halfLen - bevelW;

  for (let iz=0; iz<nZ; iz++){
    const x0 = runBodyStart + (iz/nZ)*(runBodyEnd - runBodyStart);
    const x1 = runBodyStart + ((iz+1)/nZ)*(runBodyEnd - runBodyStart);
    const xMid = (x0 + x1)/2;
    for (let it=0; it<nT; it++){
      const a0 = (it/nT)*2*Math.PI, a1 = ((it+1)/nT)*2*Math.PI;
      const aMid = (a0+a1)/2;
      if (cutaway && Math.cos(aMid) > 0) continue;
      if (inBranchOpening(xMid, aMid)) continue;

      pushLitQuad(
        {x:x0,y:R*Math.sin(a0),z:R*Math.cos(a0)},
        {x:x1,y:R*Math.sin(a0),z:R*Math.cos(a0)},
        {x:x1,y:R*Math.sin(a1),z:R*Math.cos(a1)},
        {x:x0,y:R*Math.sin(a1),z:R*Math.cos(a1)},
        MAT_STEEL, 0.40, 22, `rgba(51,65,85,${0.25*pipeOp})`, 0.35, 0);

      pushLitQuad(
        {x:x0,y:Ri*Math.sin(a0),z:Ri*Math.cos(a0)},
        {x:x1,y:Ri*Math.sin(a0),z:Ri*Math.cos(a0)},
        {x:x1,y:Ri*Math.sin(a1),z:Ri*Math.cos(a1)},
        {x:x0,y:Ri*Math.sin(a1),z:Ri*Math.cos(a1)},
        MAT_BORE, 0.12, 10, 'rgba(15,23,42,0.18)', 0.3, -0.1, Math.min(0.96, pipeOp*1.1));
    }
  }

  // Machined 30° weld bevel + root face at both ends of run pipe
  const rRoot = Math.min(R - 1.5, Ri + Math.max((R - Ri)*0.25, 2.0));
  for (const dir of [-1, 1]){
    const xInner = dir > 0 ? runBodyEnd : runBodyStart;
    const xTip   = dir * halfLen;
    for (let it=0; it<nT; it++){
      const a0=(it/nT)*2*Math.PI, a1=((it+1)/nT)*2*Math.PI, aMid=(a0+a1)/2;
      if (cutaway && Math.cos(aMid) > 0) continue;
      // chamfered bevel slope (R -> rRoot)
      pushLitQuad(
        {x:xInner, y:R*Math.sin(a0), z:R*Math.cos(a0)},
        {x:xTip,   y:rRoot*Math.sin(a0), z:rRoot*Math.cos(a0)},
        {x:xTip,   y:rRoot*Math.sin(a1), z:rRoot*Math.cos(a1)},
        {x:xInner, y:R*Math.sin(a1), z:R*Math.cos(a1)},
        MAT_BEVEL, 0.55, 28, 'rgba(71,85,105,0.45)', 0.4, 0.05, 0.96);
      // flat root land face (rRoot -> Ri)
      pushLitQuad(
        {x:xTip, y:rRoot*Math.sin(a0), z:rRoot*Math.cos(a0)},
        {x:xTip, y:Ri*Math.sin(a0),    z:Ri*Math.cos(a0)},
        {x:xTip, y:Ri*Math.sin(a1),    z:Ri*Math.cos(a1)},
        {x:xTip, y:rRoot*Math.sin(a1), z:rRoot*Math.cos(a1)},
        MAT_BORE, 0.25, 16, 'rgba(15,23,42,0.55)', 0.45, 0.06, 0.96);
    }
  }
}

// --- Branch pipe (exact 3D tilted saddle-cut bottom + flat perpendicular top end + optional ASME flange) ---
function branchRings(radius){
  const nSeg = 48;
  const rings = [];
  for (let j=0; j<=nSeg; j++){
    const a = (j/nSeg)*2*Math.PI;
    const xPerp = radius*Math.cos(a);
    const z = radius*Math.sin(a);
    const sBot = branchSBot(xPerp, z);
    rings.push({
      bot: branchCoord(sBot, xPerp, z),
      top: branchCoord(sTopBranch, xPerp, z)
    });
  }
  return rings;
}

function addBranch(){
  const outer = branchRings(Rb);
  for (let j=0; j<outer.length-1; j++){
    const r0 = outer[j], r1 = outer[j+1];
    const zMid = (r0.bot.z + r0.top.z + r1.bot.z + r1.top.z)/4;
    if (cutaway && zMid > 0) continue;
    pushLitQuad(r0.bot, r1.bot, r1.top, r0.top, MAT_STEEL, 0.42, 22, 'rgba(71,85,105,0.32)', 0.4, 0.02);
  }
  const inner = branchRings(Rbi);
  for (let j=0; j<inner.length-1; j++){
    const r0 = inner[j], r1 = inner[j+1];
    const zMid = (r0.bot.z + r0.top.z + r1.bot.z + r1.top.z)/4;
    if (cutaway && zMid > 0) continue;
    pushLitQuad(r0.bot, r1.bot, r1.top, r0.top, MAT_BORE, 0.12, 10, 'rgba(15,23,42,0.2)', 0.3, -0.08, 0.96);
  }
  // Top annular rim / flange
  if (showFlange){
    addBranchFlange();
  } else {
    for (let j=0; j<outer.length-1; j++){
      const o0 = outer[j].top, o1 = outer[j+1].top;
      const i0 = inner[j].top, i1 = inner[j+1].top;
      const zMid = (o0.z + o1.z + i0.z + i1.z)/4;
      if (cutaway && zMid > 0) continue;
      pushLitQuad(o0, o1, i1, i0, MAT_BEVEL, 0.55, 26, 'rgba(51,65,85,0.55)', 0.45, 0.05, 0.96);
    }
  }
}

// --- ASME B16.5 Raised-Face Weld-Neck Flange + Hex Bolts perpendicular to tilted branch ---
function addBranchFlange(){
  const nSeg = 48;
  const rFl = Math.max(Rb * 1.62, Rb + 36);
  const rRF = Math.max(Rb * 1.24, Rb + 12);
  const flH = Math.max(P.branch.WT * 2.2, 24);
  const rfH = 3.0;
  const baseT = sTopBranch;

  function fPt(t, r, ang){
    return branchCoord(t, r * Math.cos(ang), r * Math.sin(ang));
  }
  for (let j=0; j<nSeg; j++){
    const a0=(j/nSeg)*2*Math.PI, a1=((j+1)/nSeg)*2*Math.PI;
    const zMid = rFl * Math.sin((a0+a1)/2);
    if (cutaway && zMid > 0) continue;
    pushLitQuad(fPt(baseT-flH*0.8, Rb*1.12, a0), fPt(baseT, rFl*0.82, a0), fPt(baseT, rFl*0.82, a1), fPt(baseT-flH*0.8, Rb*1.12, a1),
      MAT_FLANGE, 0.4, 20, 'rgba(51,65,85,0.35)', 0.35, 0.03, 0.96);
    pushLitQuad(fPt(baseT, rFl, a0), fPt(baseT+flH, rFl, a0), fPt(baseT+flH, rFl, a1), fPt(baseT, rFl, a1),
      MAT_FLANGE, 0.45, 24, 'rgba(51,65,85,0.45)', 0.4, 0.04, 0.96);
    pushLitQuad(fPt(baseT, Rb, a0), fPt(baseT, rFl, a0), fPt(baseT, rFl, a1), fPt(baseT, Rb, a1),
      MAT_BORE, 0.2, 12, 'rgba(15,23,42,0.4)', 0.35, 0.03, 0.96);
    pushLitQuad(fPt(baseT+flH, rRF, a0), fPt(baseT+flH, rFl, a0), fPt(baseT+flH, rFl, a1), fPt(baseT+flH, rRF, a1),
      MAT_BEVEL, 0.55, 28, 'rgba(71,85,105,0.4)', 0.35, 0.05, 0.96);
    pushLitQuad(fPt(baseT+flH+rfH, Rbi, a0), fPt(baseT+flH+rfH, rRF, a0), fPt(baseT+flH+rfH, rRF, a1), fPt(baseT+flH+rfH, Rbi, a1),
      [226, 232, 240], 0.65, 32, 'rgba(51,65,85,0.45)', 0.4, 0.06, 0.98);
  }
  const rBolt = (Rb * 1.15 + rFl) * 0.52;
  const rHead = Math.max(flH * 0.24, 5.5);
  for (let ib=0; ib<8; ib++){
    const ang = (ib/8)*2*Math.PI + 0.2;
    const zB = rBolt * Math.sin(ang);
    if (cutaway && zB > 0) continue;
    const xpC = rBolt * Math.cos(ang), zC = rBolt * Math.sin(ang);
    for (let k=0; k<6; k++){
      const ka0=(k/6)*2*Math.PI, ka1=((k+1)/6)*2*Math.PI;
      const dx0 = rHead*Math.cos(ka0), dz0 = rHead*Math.sin(ka0);
      const dx1 = rHead*Math.cos(ka1), dz1 = rHead*Math.sin(ka1);
      const q00 = branchCoord(baseT+flH, xpC+dx0, zC+dz0);
      const q01 = branchCoord(baseT+flH, xpC+dx1, zC+dz1);
      const q10 = branchCoord(baseT+flH+rHead*1.2, xpC+dx0, zC+dz0);
      const q11 = branchCoord(baseT+flH+rHead*1.2, xpC+dx1, zC+dz1);
      pushLitQuad(q00, q10, q11, q01, MAT_BOLT, 0.6, 30, 'rgba(51,65,85,0.6)', 0.4, 0.08, 0.98);
    }
  }
}

// --- Fitting: forged contoured Weldolet / Sockolet OR factory ASME B16.9 Welding Tee ---
function addFrustum(){
  const nSeg = 48, nT = 12;
  const isTee = F.kind === 'welding_tee';
  const rgb = isTee ? MAT_TEE : MAT_OLET;
  const stroke = isTee ? 'rgba(30,64,175,0.45)' : 'rgba(120,53,15,0.45)';
  const offY = expPadOff();
  const sBossTop = Math.abs(F.r_top * cosB / safeSinB) + F.h_body;

  function ptOnBoss(tFrac, r, ang){
    const xp = r * Math.sin(ang), z = r * Math.cos(ang);
    const s0 = branchSBot(xp, z);
    const sAx = s0 + (sBossTop - s0) * tFrac;
    return branchCoord(sAx, xp, z, offY);
  }

  for (let it=0; it<nT; it++){
    const u0 = it/nT, u1 = (it+1)/nT;
    const f0 = Math.pow(1 - u0, 1.75), f1 = Math.pow(1 - u1, 1.75);
    const r0 = F.r_top + (F.r_base - F.r_top) * f0;
    const r1 = F.r_top + (F.r_base - F.r_top) * f1;
    for (let j=0; j<nSeg; j++){
      const a0=(j/nSeg)*2*Math.PI, a1=((j+1)/nSeg)*2*Math.PI;
      const p00 = ptOnBoss(u0, r0, a0), p10 = ptOnBoss(u1, r1, a0);
      const p11 = ptOnBoss(u1, r1, a1), p01 = ptOnBoss(u0, r0, a1);
      const zMid = (p00.z + p10.z + p11.z + p01.z)/4;
      if (cutaway && zMid > 0) continue;
      pushLitQuad(p00, p10, p11, p01, rgb, 0.50, 26, stroke, 0.4, 0.03, 0.96);
    }
  }
  for (let j=0; j<nSeg; j++){
    const a0=(j/nSeg)*2*Math.PI, a1=((j+1)/nSeg)*2*Math.PI;
    const p0 = ptOnBoss(1, F.r_top, a0), p1 = ptOnBoss(1, F.r_top, a1);
    const i0 = ptOnBoss(1, Rbi, a0),     i1 = ptOnBoss(1, Rbi, a1);
    const zMid = (p0.z + p1.z + i0.z + i1.z)/4;
    if (cutaway && zMid > 0) continue;
    pushLitQuad(p0, p1, i1, i0, MAT_BEVEL, 0.55, 28, stroke, 0.4, 0.04, 0.96);
  }

  if (isTee){
    const teeLen = Math.max(F.r_base / safeSinB * 1.35, Rb / safeSinB * 1.85);
    const rTee = R + Math.max(P.run.WT * 0.42, 6.5);
    const nX = 12, nR = 48;
    for (let ix=0; ix<nX; ix++){
      const x0 = -teeLen + (ix/nX)*(2*teeLen), x1 = -teeLen + ((ix+1)/nX)*(2*teeLen);
      for (let it=0; it<nR; it++){
        const a0=(it/nR)*2*Math.PI, a1=((it+1)/nR)*2*Math.PI, aMid=(a0+a1)/2;
        if (cutaway && Math.cos(aMid) > 0) continue;
        if (inBranchOpening((x0+x1)/2, aMid)) continue;
        pushLitQuad(
          {x:x0,y:rTee*Math.sin(a0)+offY,z:rTee*Math.cos(a0)},
          {x:x1,y:rTee*Math.sin(a0)+offY,z:rTee*Math.cos(a0)},
          {x:x1,y:rTee*Math.sin(a1)+offY,z:rTee*Math.cos(a1)},
          {x:x0,y:rTee*Math.sin(a1)+offY,z:rTee*Math.cos(a1)},
          MAT_TEE, 0.48, 24, stroke, 0.35, 0.02, 0.90);
      }
    }
    for (const xEnd of [-teeLen, teeLen]){
      for (let it=0; it<nR; it++){
        const a0=(it/nR)*2*Math.PI, a1=((it+1)/nR)*2*Math.PI, aMid=(a0+a1)/2;
        if (cutaway && Math.cos(aMid) > 0) continue;
        pushLitQuad(
          {x:xEnd, y:R*Math.sin(a0)+offY, z:R*Math.cos(a0)},
          {x:xEnd, y:rTee*Math.sin(a0)+offY, z:rTee*Math.cos(a0)},
          {x:xEnd, y:rTee*Math.sin(a1)+offY, z:rTee*Math.cos(a1)},
          {x:xEnd, y:R*Math.sin(a1)+offY, z:R*Math.cos(a1)},
          MAT_BEVEL, 0.5, 24, stroke, 0.45, 0.04, 0.95);
      }
    }
  }

  if (F.kind === 'sockolet'){
    const colH = Math.max(F.h_body * 0.32, 16);
    const rCol = F.r_top * 1.15;
    for (let j=0; j<nSeg; j++){
      const a0=(j/nSeg)*2*Math.PI, a1=((j+1)/nSeg)*2*Math.PI;
      const xp0 = rCol*Math.sin(a0), z0 = rCol*Math.cos(a0);
      const xp1 = rCol*Math.sin(a1), z1 = rCol*Math.cos(a1);
      const p00 = branchCoord(sBossTop, xp0, z0, offY), p10 = branchCoord(sBossTop + colH, xp0, z0, offY);
      const p11 = branchCoord(sBossTop + colH, xp1, z1, offY), p01 = branchCoord(sBossTop, xp1, z1, offY);
      const zMid = (p00.z + p10.z + p11.z + p01.z)/4;
      if (cutaway && zMid > 0) continue;
      pushLitQuad(p00, p10, p11, p01, [217, 138, 46], 0.52, 26, stroke, 0.45, 0.04, 0.96);
    }
  }
}

// --- Fitting: Split Tee / Full Encirclement Sleeve / Saddle (thick 3D shell + longitudinal side seams) ---
function addSleeve(){
  const nZ = 18, nT = 52;
  const rOut = R + F.t_sleeve;
  const len = F.l_sleeve;
  const isSaddle = F.kind === 'saddle';
  const rgb = F.pressure ? [18, 152, 178] : MAT_SLEEVE;
  const stroke = 'rgba(14,116,144,0.42)';

  for (let iz=0; iz<nZ; iz++){
    const x0=-len/2 + (iz/nZ)*len, x1=-len/2 + ((iz+1)/nZ)*len;
    const xMid = (x0 + x1)/2;
    for (let it=0; it<nT; it++){
      const a0=(it/nT)*2*Math.PI, a1=((it+1)/nT)*2*Math.PI, aMid=(a0+a1)/2;
      if (isSaddle && Math.sin(aMid) < 0) continue;
      if (cutaway && Math.cos(aMid) > 0) continue;
      if (inBranchOpening(xMid, aMid)) continue;

      pushLitQuad(
        {x:x0,y:rOut*Math.sin(a0),z:rOut*Math.cos(a0)},
        {x:x1,y:rOut*Math.sin(a0),z:rOut*Math.cos(a0)},
        {x:x1,y:rOut*Math.sin(a1),z:rOut*Math.cos(a1)},
        {x:x0,y:rOut*Math.sin(a1),z:rOut*Math.cos(a1)},
        rgb, 0.45, 22, stroke, 0.35, 0.04, 0.72);
    }
  }

  // Thick end annular walls (R -> rOut) + golden end fillet welds
  for (const xEnd of [-len/2, len/2]){
    for (let it=0; it<nT; it++){
      const a0=(it/nT)*2*Math.PI, a1=((it+1)/nT)*2*Math.PI, aMid=(a0+a1)/2;
      if (isSaddle && Math.sin(aMid) < 0) continue;
      if (cutaway && Math.cos(aMid) > 0) continue;
      pushLitQuad(
        {x:xEnd, y:R*Math.sin(a0),    z:R*Math.cos(a0)},
        {x:xEnd, y:rOut*Math.sin(a0), z:rOut*Math.cos(a0)},
        {x:xEnd, y:rOut*Math.sin(a1), z:rOut*Math.cos(a1)},
        {x:xEnd, y:R*Math.sin(a1),    z:R*Math.cos(a1)},
        rgb, 0.35, 18, stroke, 0.4, 0.05, 0.92);
    }
  }

  // Longitudinal split-tee backing bars / seam welds at horizontal split plane (y=0, z=-rOut)
  if (!isSaddle){
    const barH = Math.max(F.t_sleeve * 0.7, 7);
    const zSeam = -rOut - 1.5;
    pushLitQuad(
      {x:-len/2, y:-barH, z:zSeam}, {x:len/2, y:-barH, z:zSeam},
      {x:len/2, y:barH, z:zSeam},   {x:-len/2, y:barH, z:zSeam},
      MAT_WELD, 0.55, 24, '#b45309', 0.6, 0.07, 0.96);
  }
}

// --- Fitting: 3D Thick Circular/Elliptical Saddle Reinforcing Pad + Outer Skirt + Weep Boss ---
function addPad(){
  const nR = 7, nAng = 48;
  const rOut = R + F.t_pad;
  const offY = expPadOff();
  const rStart = Math.max(Rb * 0.98, 1);
  const rPadMax = Math.max(F.r_pad, rStart / safeSinB + 18);
  function padPt(frac, a0, radPipe){
    const th = Math.PI/2 + a0;
    const rx = (rStart / safeSinB) + frac * (rPadMax - rStart / safeSinB);
    const rz = rStart + frac * (Math.max(F.r_pad, rStart + 18) - rStart);
    const x = rx * Math.cos(a0);
    const zArc = rz * Math.sin(a0);
    const phi = Math.max(-1.35, Math.min(1.35, zArc / R));
    const thPhi = th * 0 + (Math.PI/2 - phi);
    return {x: x, y: radPipe * Math.sin(thPhi) + offY, z: radPipe * Math.cos(thPhi)};
  }

  for (let ir=0; ir<nR; ir++){
    const f0 = ir/nR, f1 = (ir+1)/nR;
    for (let ia=0; ia<nAng; ia++){
      const a0 = (ia/nAng)*2*Math.PI, a1 = ((ia+1)/nAng)*2*Math.PI;
      const p00 = padPt(f0, a0, rOut), p10 = padPt(f1, a0, rOut);
      const p11 = padPt(f1, a1, rOut), p01 = padPt(f0, a1, rOut);
      const zMid = (p00.z + p10.z + p11.z + p01.z)/4;
      if (cutaway && zMid > 0) continue;
      pushLitQuad(p00, p10, p11, p01, MAT_PAD, 0.48, 24, 'rgba(146,64,14,0.35)', 0.35, 0.04, 0.94);
    }
  }
  for (let ia=0; ia<nAng; ia++){
    const a0 = (ia/nAng)*2*Math.PI, a1 = ((ia+1)/nAng)*2*Math.PI;
    const top0 = padPt(1, a0, rOut), top1 = padPt(1, a1, rOut);
    const bot0 = padPt(1, a0, R),    bot1 = padPt(1, a1, R);
    if (cutaway && (top0.z + top1.z)/2 > 0) continue;
    pushLitQuad(bot0, top0, top1, bot1, [180, 92, 18], 0.35, 16, 'rgba(120,53,15,0.55)', 0.45, 0.05, 0.96);
  }
  if (F.weep){
    const wPos = padPt(0.55, -Math.PI*0.72, rOut);
    const rW = Math.max(F.t_pad * 0.4, 5);
    for (let k=0; k<8; k++){
      const ka0=(k/8)*2*Math.PI, ka1=((k+1)/8)*2*Math.PI;
      pushLitQuad(
        {x:wPos.x+rW*Math.cos(ka0), y:wPos.y-1, z:wPos.z+rW*Math.sin(ka0)},
        {x:wPos.x+rW*Math.cos(ka0), y:wPos.y+4, z:wPos.z+rW*Math.sin(ka0)},
        {x:wPos.x+rW*Math.cos(ka1), y:wPos.y+4, z:wPos.z+rW*Math.sin(ka1)},
        {x:wPos.x+rW*Math.cos(ka1), y:wPos.y-1, z:wPos.z+rW*Math.sin(ka1)},
        [30, 41, 59], 0.3, 12, '#0f172a', 0.5, 0.08, 0.98);
    }
  }
}

// --- Volumetric 3D Fillet Weld Beads (tilted saddle-cut collars) ---
function addWeldRings(){
  const n = 52;
  const offY = expPadOff();
  const baseY = (F.has_pad && F.t_pad > 0) ? F.t_pad : 0;

  // Inner branch-to-header/pad 3D fillet following exact tilted saddle
  const iPts = [];
  for (let it=0; it<=n; it++){
    const a = (it/n)*2*Math.PI;
    const xp = Rb*Math.cos(a), z = Rb*Math.sin(a);
    const sRoot = branchSBot(xp, z) + baseY / safeSinB;
    const xpOut = (Rb + weldIn)*Math.cos(a), zOut = (Rb + weldIn)*Math.sin(a);
    const sToeH = branchSBot(xpOut, zOut) + baseY / safeSinB;
    iPts.push({
      toeH: branchCoord(sToeH, xpOut, zOut, offY),
      toeB: branchCoord(sRoot + weldIn, xp, z, offY),
    });
  }
  for (let it=0; it<n; it++){
    const p0 = iPts[it], p1 = iPts[it+1];
    const zMid = (p0.toeH.z + p1.toeH.z + p0.toeB.z)/3;
    if (cutaway && zMid > 0) continue;
    pushLitQuad(p0.toeH, p1.toeH, p1.toeB, p0.toeB, MAT_WELD, 0.58, 28, 'rgba(180,83,9,0.55)', 0.45, 0.06, 0.96);
  }

  // Outer pad fillet (if pad present — sleeves/saddles render their own welds)
  const isSleeveOrSaddle = (F.kind === 'sleeve' || F.kind === 'split_tee' || F.kind === 'saddle');
  if (!isSleeveOrSaddle && F.has_pad && F.t_pad > 0){
    const rxOuter = Math.max(F.r_pad, Rb / safeSinB + 18);
    const rzOuter = Math.max(F.r_pad, Rb + 18);
    const oPts = [];
    for (let it=0; it<=n; it++){
      const a = (it/n)*2*Math.PI;
      const xB = rxOuter*Math.cos(a), zB = rzOuter*Math.sin(a);
      const yB = Math.sqrt(Math.max(R*R - Math.min(zB*zB, R*R*0.92), 1e-6)) + offY;
      const xOut = (rxOuter + weldOut)*Math.cos(a), zOut = (rzOuter + weldOut)*Math.sin(a);
      const yOut = Math.sqrt(Math.max(R*R - Math.min(zOut*zOut, R*R*0.92), 1e-6)) + offY;
      oPts.push({
        toeH: {x:xOut, y:yOut, z:zOut},
        toeB: {x:xB,   y:yB + Math.min(F.t_pad, weldOut), z:zB},
      });
    }
    for (let it=0; it<n; it++){
      const p0 = oPts[it], p1 = oPts[it+1];
      const zMid = (p0.toeH.z + p1.toeH.z + p0.toeB.z)/3;
      if (cutaway && zMid > 0) continue;
      pushLitQuad(p0.toeH, p1.toeH, p1.toeB, p0.toeB, MAT_WELD, 0.58, 28, 'rgba(180,83,9,0.55)', 0.45, 0.06, 0.96);
    }
  }
  if (F.kind === 'sleeve' || F.kind === 'split_tee'){
    for (const xEnd of [-F.l_sleeve/2, F.l_sleeve/2]){
      for (let it=0; it<44; it++){
        const a0=(it/44)*2*Math.PI, a1=((it+1)/44)*2*Math.PI, aMid=(a0+a1)/2;
        if (cutaway && Math.cos(aMid) > 0) continue;
        const sgn = xEnd < 0 ? -1 : 1;
        const rSl = R + F.t_sleeve;
        pushLitQuad(
          {x:xEnd, y:rSl*Math.sin(a0), z:rSl*Math.cos(a0)},
          {x:xEnd + sgn*weldOut, y:R*Math.sin(a0), z:R*Math.cos(a0)},
          {x:xEnd + sgn*weldOut, y:R*Math.sin(a1), z:R*Math.cos(a1)},
          {x:xEnd, y:rSl*Math.sin(a1), z:rSl*Math.cos(a1)},
          MAT_WELD, 0.55, 26, 'rgba(180,83,9,0.5)', 0.45, 0.06, 0.96);
      }
    }
  }
}

// --- Reinforcement zone wireframe (ASME B31.8) ---
function addZoneBox(){
  if (!showZone) return;
  const xSpanZ = Math.max(dHole, Rb / safeSinB);
  const zTop = R + LEff * safeSinB;
  const c = '#059669';
  const corners = [
    {x:-xSpanZ, y:R, z:-dHole}, {x:xSpanZ, y:R, z:-dHole},
    {x:xSpanZ, y:zTop, z:-dHole}, {x:-xSpanZ, y:zTop, z:-dHole},
  ];
  lines.push({pts:[corners[0],corners[1],corners[2],corners[3],corners[0]], color:c, lw:1.6, dash:[5,4]});
}

// --- 2D section profile (z=0 plane) with CAD cross-hatching ---
function addSection(){
  const xSpan = Math.max(R*0.7, rHole*2.2, F.r_pad*1.2, halfLen*0.9);
  const steel = 'rgba(71,85,105,0.68)';
  const steelStroke = '#1e293b';
  const cotB = cosB / safeSinB;
  function sWallSec(xLoc){ return xLoc * cotB; }
  function poly(pts, fill, stroke, lw, hatch){
    sections.push({pts:pts.map(p=>project({x:p.x,y:p.y,z:0})), fill, stroke, lw:lw||1.3, hatch:!!hatch});
  }
  function rect(x0,x1,y0,y1, fill, stroke, hatch){
    poly([{x:x0,y:y0},{x:x1,y:y0},{x:x1,y:y1},{x:x0,y:y1}], fill, stroke, 1.3, hatch);
  }

  rect(-xSpan, -rHole, Ri, R, steel, steelStroke, true);
  rect(rHole, xSpan, Ri, R, steel, steelStroke, true);
  rect(-xSpan, xSpan, -R, -Ri, steel, steelStroke, true);

  for (const s of [-1, 1]){
    const xOut = s * Rb, xIn = s * Rbi;
    poly([
      wallPoint(sWallSec(xOut), s, Rb),
      wallPoint(sTopBranch, s, Rb),
      wallPoint(sTopBranch, s, Rbi),
      wallPoint(sWallSec(xIn), s, Rbi)
    ], 'rgba(100,116,139,0.68)', steelStroke, 1.3, true);
  }

  if (C.hot_tap && C.hot_tap.d_pen_mm > 0){
    const pen = Math.min(C.hot_tap.d_pen_mm, P.run.WT_net * 0.85);
    rect(-xSpan, -rHole, R - pen, R, 'rgba(220,38,38,0.60)', '#dc2626', false);
    rect(rHole, xSpan, R - pen, R, 'rgba(220,38,38,0.60)', '#dc2626', false);
  }

  const excH = Math.max(P.run.WT_net - P.t_h_req, 0);
  const a1Lim = Math.min(xSpan, Math.max(dHole, rHole + 30));
  if (excH > 0.2 && P.areas.A1 > 0){
    rect(-a1Lim, -rHole, R - excH, R, 'rgba(37,99,235,0.78)', '#1d4ed8', false);
    rect(rHole, a1Lim, R - excH, R, 'rgba(37,99,235,0.78)', '#1d4ed8', false);
    rect(-a1Lim, a1Lim, -R, -R + excH, 'rgba(37,99,235,0.78)', '#1d4ed8', false);
  }
  const excB = Math.max(P.branch.WT_net - P.t_b_req, 0);
  const effH = Math.min(LEff, branchH*0.9);
  if (excB > 0.2 && P.areas.A2 > 0){
    for (const s of [-1, 1]){
      const s0 = sWallSec(s * Rbi);
      poly([wallPoint(s0,s,Rbi), wallPoint(s0+effH,s,Rbi), wallPoint(s0+effH,s,Rbi+excB), wallPoint(s0,s,Rbi+excB)],
           'rgba(22,163,74,0.78)', '#15803d', 1.2, false);
    }
  }
  if (P.areas.A3 > 0){
    const dySurf = (F.kind === 'sleeve' || F.kind === 'split_tee' || F.kind === 'saddle') ? (F.t_sleeve || F.t_pad || 0) : ((F.has_pad && F.t_pad > 0) ? F.t_pad : 0);
    for (const s of [-1, 1]){
      const sRoot = (s * Rb * cosB + dySurf) / safeSinB;
      const pRoot = wallPoint(sRoot, s, Rb);
      const pToeH = {x: pRoot.x + s*weldIn, y: R + dySurf, z: 0};
      const pToeB = wallPoint(sRoot + weldIn, s, Rb);
      poly([pRoot, pToeH, pToeB], 'rgba(234,88,12,0.88)', '#c2410c', 1.2, false);
    }
  }
  const tSectionA4 = (F.kind === 'sleeve' || F.kind === 'split_tee' || F.kind === 'saddle') ? (F.t_sleeve || F.t_pad || 0) : F.t_pad;
  if (P.areas.A4 > 0 && tSectionA4 > 0){
    const offY = expPadOff();
    const w = (F.kind === 'sleeve' || F.kind === 'split_tee' || F.kind === 'saddle') ? F.l_sleeve/2 : Math.max(F.r_pad, Rb / safeSinB + 18);
    rect(-w, -rHole, R+offY, R + offY + tSectionA4, 'rgba(126,34,206,0.72)', '#7e22ce', true);
    rect(rHole, w, R+offY, R + offY + tSectionA4, 'rgba(126,34,206,0.72)', '#7e22ce', true);
    if (F.kind === 'sleeve' || F.kind === 'split_tee'){
      rect(-w, w, -R - tSectionA4, -R, 'rgba(126,34,206,0.72)', '#7e22ce', true);
    }
  }
}

// --- HUD & Labels ---
function fmt(v, d){
  if (v === null || v === undefined || isNaN(v)) return '-';
  const f = Math.pow(10, d === undefined ? 1 : d);
  return (Math.round(v*f)/f).toString();
}
function escapeHtml(s){ return String(s).replace(/[&<>]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }
function legendHTML(){
  const t = P.fitting_type || 'Fabricated Branch';
  return '<b>' + escapeHtml(t) + '</b><br>' +
    '<span class="f">Ana</span> OD ' + fmt(P.run.OD) + ' · WT ' + fmt(P.run.WT_net) + ' mm<br>' +
    '<span class="f">Branş</span> OD ' + fmt(P.branch.OD) + ' · WT ' + fmt(P.branch.WT_net) + ' mm<br>' +
    'β = ' + fmt(beta, 0) + '° · d = ' + fmt(dHole) + ' mm';
}

function updateCalcHud(){
  const el = document.getElementById('calcHud');
  if (!el) return;
  el.classList.toggle('dark', darkBg);
  if (isCompact || !showCalc){
    el.style.display = 'none';
    return;
  }
  el.style.display = 'block';
  const a = P.areas || {};
  const isExempt = !!P.is_exempt;
  const opPass = C.overall_pass;
  let pillCls = 'ok', pillTxt = 'UYGUN';
  if (isExempt && (opPass === null || opPass === undefined || opPass === true)){
    pillCls = 'exempt'; pillTxt = 'MUAF / STANDART';
  } else if (opPass === false || ((opPass === null || opPass === undefined) && C.need_reinf)){
    pillCls = 'fail'; pillTxt = 'YETERSİZ';
  } else if (C.branch_angle_warning === 'INDIVIDUAL_STUDY_REQUIRED'){
    pillCls = 'exempt'; pillTxt = 'KOŞULLU (β<85°)';
  }

  let html = '<div class="hud-top"><b>' + escapeHtml(P.fitting_type) + '</b>' +
             '<span class="pill ' + pillCls + '">' + pillTxt + '</span></div>';

  const srPct = C.stress_ratio ? fmt(C.stress_ratio * 100, 1) + '%' : '-';
  const sifTxt = (C.sif && (C.sif.ii || C.sif.io)) ? (fmt(C.sif.ii, 2) + '/' + fmt(C.sif.io, 2)) : '-';
  html += '<div>P=' + fmt(C.P_MPa, 2) + ' MPa · SR=' + srPct +
          ' · d/D=' + fmt(C.d_ratio, 3) + ' · SIF=' + sifTxt + '</div>';
  html += '<div>t_h=' + fmt(P.t_h_req, 2) + ' mm · t_b=' + fmt(P.t_b_req, 2) +
          ' mm · L_eff=' + fmt(LEff, 1) + ' mm</div>';

  if (isExempt){
    html += '<div style="margin-top:3px;color:#1d4ed8;"><b>Para 831.4.2 / MSS SP-97 Muafiyeti</b> — üretici tip testi geçerli</div>';
  } else {
    const req = a.A_req || 0, avail = a.A_avail || 0;
    const pct = req > 0 ? Math.min(100, Math.round(avail / req * 100)) : 100;
    const barCol = avail >= req ? '#16a34a' : '#dc2626';
    html += '<div style="margin-top:3px;"><b>A_req=' + fmt(req, 0) + '</b> vs <b>A_avail=' + fmt(avail, 0) + ' mm²</b> (' + pct + '%)</div>';
    if (req > 0){
      html += '<div class="bar-bg"><div class="bar-fg" style="width:' + pct + '%;background:' + barCol + '"></div></div>';
    }
    html += '<div>A1=' + fmt(a.A1,0) + ' · A2=' + fmt(a.A2,0) + ' · A3=' + fmt(a.A3,0) + ' · A4=' + fmt(a.A4,0) + ' mm²</div>';
    if (C.split_tee){
      html += '<div>Appendix F: T_s=' + fmt(C.split_tee.T_sleeve_mm,1) + ' mm · L_s=' + fmt(C.split_tee.sleeve_length_mm,0) + ' mm</div>';
    } else if (C.W_p > 0 || (C.min_welds && C.min_welds.w_inner_min > 0)){
      html += '<div>W_p=' + fmt(C.W_p,1) + ' mm · Min W1=' + fmt(C.min_welds ? C.min_welds.w_inner_min : 0, 1) + ' mm</div>';
    }
  }

  if (C.hot_tap){
    const htPass = C.hot_tap.pass === true ? 'PASS' : (C.hot_tap.pass === false ? 'FAIL' : 'N/A');
    const htCls = C.hot_tap.pass === true ? 'ht-ok' : (C.hot_tap.pass === false ? 'ht-fail' : '');
    html += '<div class="ht-box ' + htCls + '">' +
            'Hot Tap P_safe=' + fmt(C.hot_tap.P_safe_MPa, 2) + ' MPa · t_eff=' + fmt(C.hot_tap.t_eff_mm, 2) +
            ' mm · d_pen=' + fmt(C.hot_tap.d_pen_mm, 1) + ' mm (' + htPass + ')</div>';
  }
  el.innerHTML = html;
}

function drawAxisTriad(){
  const ox = W - 38, oy = H - 38, L = 20;
  function dirProj(vx, vy, vz){
    const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
    const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
    const x1 = vx * cosY + vz * sinY;
    const z1 = -vx * sinY + vz * cosY;
    const y2 = vy * cosP - z1 * sinP;
    return {x: ox + x1 * L, y: oy - y2 * L};
  }
  const axes = [
    ['X', dirProj(1,0,0), '#ef4444'],
    ['Y', dirProj(0,1,0), '#16a34a'],
    ['Z', dirProj(0,0,1), '#2563eb'],
  ];
  ctx.font = '700 9.5px system-ui,sans-serif';
  for (const ax of axes){
    ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(ax[1].x, ax[1].y);
    ctx.strokeStyle = ax[2]; ctx.lineWidth = 1.8; ctx.stroke();
    ctx.fillStyle = ax[2]; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(ax[0], ax[1].x + (ax[1].x - ox)*0.32, ax[1].y + (ax[1].y - oy)*0.32);
  }
}

function drawLabels(){
  ctx.font = '600 10.5px system-ui,sans-serif';
  ctx.textBaseline = 'middle';
  const cRun = darkBg ? '#60a5fa' : '#1d4ed8';
  const cBr = darkBg ? '#4ade80' : '#15803d';
  const cDh = darkBg ? '#38bdf8' : '#0284c7';
  const cLe = darkBg ? '#34d399' : '#059669';

  // Exclusion rectangles for toolbar, legend, HUD, and axis triad
  const wrapRect = document.getElementById('wrap').getBoundingClientRect();
  const excluded = [{x: W - 78, y: H - 78, w: 78, h: 78}];
  for (const id of ['bar', 'legend', 'calcHud']){
    const el = document.getElementById(id);
    if (!el || el.style.display === 'none') continue;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0){
      excluded.push({x: r.left - wrapRect.left, y: r.top - wrapRect.top, w: r.width, h: r.height});
    }
  }

  function overlaps(r1, r2, pad){
    return !(r1.x + r1.w + pad <= r2.x || r2.x + r2.w + pad <= r1.x ||
             r1.y + r1.h + pad <= r2.y || r2.y + r2.h + pad <= r1.y);
  }

  const sRootL = (-Rb * cosB) / safeSinB;
  const specs = [
    {
      anchor: project({x: -halfLen * 0.65, y: R, z: 0}),
      t: 'Ana: OD ' + fmt(P.run.OD) + ' / WT ' + fmt(P.run.WT_net),
      c: cRun, pref: [-10, -26]
    },
    {
      anchor: project(branchCoord(sTopBranch * 0.72, Rb, 0)),
      t: 'Branş: OD ' + fmt(P.branch.OD) + ' / WT ' + fmt(P.branch.WT_net) + (beta < 89.5 ? ' (β=' + fmt(beta,0) + '°)' : ''),
      c: cBr, pref: [54, -20]
    },
    {
      anchor: project(branchCoord(sRootL + LEff, -Rb, 0)),
      t: 'L_eff = ' + fmt(LEff) + ' mm',
      c: cLe, pref: [-58, -22]
    },
    {
      anchor: project({x: 0, y: R + expPadOff(), z: 0}),
      t: 'd = ' + fmt(dHole) + ' mm' + (P.d_hole_basis ? ' (' + P.d_hole_basis + ')' : ''),
      c: cDh, pref: [0, 32]
    }
  ];

  const placed = [];
  const boxH = 20;
  const offsets = [
    [0,0], [0,-26], [0,26], [42,-22], [-42,-22], [48,22], [-48,22],
    [0,-52], [0,52], [75,0], [-75,0], [82,-40], [-82,-40], [82,40], [-82,40],
    [0,-78], [0,78], [115,-26], [-115,-26], [115,26], [-115,26]
  ];

  for (const sp of specs){
    const ax = sp.anchor.x, ay = sp.anchor.y;
    const tw = ctx.measureText(sp.t).width + 14;
    let chosen = null;
    for (const d of offsets){
      const cx = Math.max(8 + tw/2, Math.min(W - 8 - tw/2, ax + sp.pref[0] + d[0]));
      const cy = Math.max(14, Math.min(H - 14, ay + sp.pref[1] + d[1]));
      const box = {x: cx - tw/2, y: cy - boxH/2, w: tw, h: boxH, cx, cy};
      let hit = false;
      for (const ex of excluded){ if (overlaps(box, ex, 4)){ hit = true; break; } }
      if (!hit){ for (const pl of placed){ if (overlaps(box, pl, 6)){ hit = true; break; } } }
      if (!hit){ chosen = box; break; }
    }
    if (!chosen){
      // deterministic sweep if screen is crowded
      outer: for (let sy = 44; sy <= H - 24; sy += 26){
        for (let sx = 12 + tw/2; sx <= W - 12 - tw/2; sx += 44){
          const box = {x: sx - tw/2, y: sy - boxH/2, w: tw, h: boxH, cx: sx, cy: sy};
          let hit = false;
          for (const ex of excluded){ if (overlaps(box, ex, 3)){ hit = true; break; } }
          if (!hit){ for (const pl of placed){ if (overlaps(box, pl, 5)){ hit = true; break; } } }
          if (!hit){ chosen = box; break outer; }
        }
      }
    }
    if (!chosen) continue;
    placed.push(chosen);

    // Leader line + dot + pill background
    if (ax >= 4 && ax <= W - 4 && ay >= 4 && ay <= H - 4){
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(chosen.cx, chosen.cy);
      ctx.strokeStyle = sp.c;
      ctx.lineWidth = 1.1;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(ax, ay, 2.5, 0, Math.PI*2);
      ctx.fillStyle = sp.c;
      ctx.fill();
    }

    ctx.fillStyle = darkBg ? 'rgba(15,23,42,0.90)' : 'rgba(255,255,255,0.92)';
    ctx.strokeStyle = sp.c;
    ctx.lineWidth = 1.0;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(chosen.x, chosen.y, chosen.w, chosen.h, 5);
    else ctx.rect(chosen.x, chosen.y, chosen.w, chosen.h);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = sp.c;
    ctx.textAlign = 'center';
    ctx.fillText(sp.t, chosen.cx, chosen.cy + 0.5);
  }
}

// --- Render ---
let rafPending = false;
function scheduleRender(){
  if (rafPending) return;
  rafPending = true;
  requestAnimationFrame(function(){ rafPending = false; render(); });
}
function render(){
  pipeOp = cutaway ? 0.96 : 0.42;
  quads.length = 0; lines.length = 0; sections.length = 0;
  ctx.save();
  ctx.scale(dpr, dpr);

  const g = ctx.createLinearGradient(0,0,0,H);
  if (darkBg){
    g.addColorStop(0, '#0b1120'); g.addColorStop(1, '#1e293b');
  } else {
    g.addColorStop(0, '#f8fafc'); g.addColorStop(1, '#e2e8f0');
  }
  ctx.fillStyle = g; ctx.fillRect(0,0,W,H);

  // Blueprint floor grid + soft ground shadow under pipe assembly
  const floorY = -R - 14;
  ctx.strokeStyle = darkBg ? 'rgba(148,163,184,0.12)' : 'rgba(15,23,42,0.06)';
  ctx.lineWidth = 1;
  for (let i=-6;i<=6;i++){
    const pos = (i/6)*maxExtent*0.75;
    const a1=project({x:-maxExtent*0.75,y:floorY,z:pos}), a2=project({x:maxExtent*0.75,y:floorY,z:pos});
    ctx.beginPath(); ctx.moveTo(a1.x,a1.y); ctx.lineTo(a2.x,a2.y); ctx.stroke();
    const b1=project({x:pos,y:floorY,z:-maxExtent*0.75}), b2=project({x:pos,y:floorY,z:maxExtent*0.75});
    ctx.beginPath(); ctx.moveTo(b1.x,b1.y); ctx.lineTo(b2.x,b2.y); ctx.stroke();
  }
  const shC = project({x:0, y:floorY, z:0});
  const shR = project({x:halfLen*0.85, y:floorY, z:R*0.65});
  const rx = Math.max(40, Math.abs(shR.x - shC.x)), ry = Math.max(12, Math.abs(shR.y - shC.y)*0.75 + 14);
  const sg = ctx.createRadialGradient(shC.x, shC.y, rx*0.15, shC.x, shC.y, rx);
  sg.addColorStop(0, darkBg ? 'rgba(0,0,0,0.45)' : 'rgba(15,23,42,0.16)');
  sg.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.save(); ctx.translate(shC.x, shC.y); ctx.scale(1, ry/rx);
  ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(0, 0, rx, 0, Math.PI*2); ctx.fill();
  ctx.restore();

  addRunCylinder();
  if (F.kind === 'pad') addPad();
  if (F.kind === 'sleeve' || F.kind === 'split_tee' || F.kind === 'saddle') addSleeve();
  if (F.kind === 'weldolet' || F.kind === 'sockolet' || F.kind === 'olet' || F.kind === 'welding_tee') addFrustum();
  addBranch();
  addWeldRings();
  addZoneBox();

  const proj = quads.map(function(q){
    const pts = q.pts.map(project);
    let d = 0; for (let i=0;i<pts.length;i++) d += pts[i].depth;
    return {pts:pts, depth:d/pts.length + q.bias, fill:q.fill, stroke:q.stroke, lw:q.lw};
  });
  proj.sort(function(a,b){ return a.depth - b.depth; });
  for (const q of proj){
    ctx.beginPath();
    ctx.moveTo(q.pts[0].x, q.pts[0].y);
    for (let i=1;i<q.pts.length;i++) ctx.lineTo(q.pts[i].x, q.pts[i].y);
    ctx.closePath();
    ctx.fillStyle = q.fill; ctx.fill();
    if (q.stroke){ ctx.strokeStyle = q.stroke; ctx.lineWidth = q.lw; ctx.stroke(); }
  }

  for (const ln of lines){
    ctx.save();
    if (ln.dash) ctx.setLineDash(ln.dash);
    ctx.beginPath();
    for (let i=0;i<ln.pts.length;i++){
      const p=project(ln.pts[i]);
      if (i===0) ctx.moveTo(p.x,p.y); else ctx.lineTo(p.x,p.y);
    }
    ctx.strokeStyle = ln.color; ctx.lineWidth = ln.lw; ctx.stroke();
    ctx.restore();
  }

  if (cutaway && !exploded){
    addSection();
    for (const s of sections){
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(s.pts[0].x, s.pts[0].y);
      for (let i=1;i<s.pts.length;i++) ctx.lineTo(s.pts[i].x, s.pts[i].y);
      ctx.closePath();
      ctx.fillStyle = s.fill; ctx.fill();
      if (s.hatch){
        ctx.clip();
        let mnx=1e9, mny=1e9, mxx=-1e9, mxy=-1e9;
        for (const p of s.pts){
          if (p.x<mnx) mnx=p.x; if (p.y<mny) mny=p.y;
          if (p.x>mxx) mxx=p.x; if (p.y>mxy) mxy=p.y;
        }
        ctx.strokeStyle = 'rgba(255,255,255,0.22)';
        ctx.lineWidth = 0.8;
        const hStep = 6, diag = mxy - mny;
        ctx.beginPath();
        for (let hx = mnx - diag; hx <= mxx + diag; hx += hStep){
          ctx.moveTo(hx, mny); ctx.lineTo(hx + diag, mxy);
        }
        ctx.stroke();
      }
      ctx.restore();
      ctx.beginPath();
      ctx.moveTo(s.pts[0].x, s.pts[0].y);
      for (let i=1;i<s.pts.length;i++) ctx.lineTo(s.pts[i].x, s.pts[i].y);
      ctx.closePath();
      ctx.strokeStyle = s.stroke; ctx.lineWidth = s.lw; ctx.stroke();
    }
  }

  updateCalcHud();
  if (showLabels) drawLabels();
  drawAxisTriad();

  ctx.restore();
}

// --- Controls ---
const bCut=document.getElementById('bCut'), bFull=document.getElementById('bFull'),
      bExplode=document.getElementById('bExplode'), bFlange=document.getElementById('bFlange'),
      bLabel=document.getElementById('bLabel'), bCalc=document.getElementById('bCalc'),
      bZone=document.getElementById('bZone'), bTheme=document.getElementById('bTheme'),
      bReset=document.getElementById('bReset');
if (isCompact) bCalc.classList.remove('on');
bFlange.classList.toggle('on', showFlange);

bCut.addEventListener('click', function(){ cutaway=!cutaway; bCut.classList.toggle('on', cutaway); bFull.classList.toggle('on', !cutaway); render(); });
bFull.addEventListener('click', function(){ cutaway=false; bCut.classList.remove('on'); bFull.classList.add('on');
  yaw=PRESETS.iso.yaw; pitch=PRESETS.iso.pitch; zoom=PRESETS.iso.zoom; render(); });
bExplode.addEventListener('click', function(){ exploded=!exploded; bExplode.classList.toggle('on', exploded); render(); });
bFlange.addEventListener('click', function(){ showFlange=!showFlange; bFlange.classList.toggle('on', showFlange); render(); });
bLabel.addEventListener('click', function(){ showLabels=!showLabels; bLabel.classList.toggle('on', showLabels); render(); });
bCalc.addEventListener('click', function(){ showCalc=!showCalc; bCalc.classList.toggle('on', showCalc); render(); });
bZone.addEventListener('click', function(){ showZone=!showZone; bZone.classList.toggle('on', showZone); render(); });
bTheme.addEventListener('click', function(){ darkBg=!darkBg; bTheme.classList.toggle('on', darkBg); render(); });
bReset.addEventListener('click', function(){ yaw=PRESETS.iso.yaw; pitch=PRESETS.iso.pitch; zoom=PRESETS.iso.zoom;
  cutaway=true; exploded=false; showLabels=true; showCalc=!isCompact; showZone=false; showFlange=isHotTap || F.kind==='split_tee';
  bCut.classList.add('on'); bFull.classList.remove('on'); bExplode.classList.remove('on');
  bFlange.classList.toggle('on', showFlange); bLabel.classList.add('on');
  bCalc.classList.toggle('on', showCalc); bZone.classList.remove('on'); render(); });
function preset(id, name){
  document.getElementById(id).addEventListener('click', function(){
    const p=PRESETS[name]; yaw=p.yaw; pitch=p.pitch; zoom=p.zoom; render();
  });
}
preset('bIso','iso'); preset('bCross','cross'); preset('bSide','side'); preset('bTop','top');

cv.addEventListener('mousedown', function(e){ drag={x:e.clientX, y:e.clientY, yaw:yaw, pitch:pitch}; cv.classList.add('drag'); });
window.addEventListener('mousemove', function(e){
  if (!drag) return;
  yaw = drag.yaw + (e.clientX - drag.x)*0.008;
  pitch = Math.max(-1.45, Math.min(1.45, drag.pitch + (e.clientY - drag.y)*0.008));
  scheduleRender();
});
window.addEventListener('mouseup', function(){ drag=null; cv.classList.remove('drag'); });
cv.addEventListener('wheel', function(e){
  e.preventDefault();
  zoom = Math.max(0.4, Math.min(4.0, zoom * (e.deltaY < 0 ? 1.1 : 0.9)));
  render();
}, {passive:false});
cv.addEventListener('touchstart', function(e){
  if (e.touches.length===1){ const t=e.touches[0]; drag={x:t.clientX,y:t.clientY,yaw:yaw,pitch:pitch}; }
}, {passive:true});
cv.addEventListener('touchmove', function(e){
  if (!drag || e.touches.length!==1) return;
  const t=e.touches[0];
  yaw = drag.yaw + (t.clientX - drag.x)*0.008;
  pitch = Math.max(-1.45, Math.min(1.45, drag.pitch + (t.clientY - drag.y)*0.008));
  scheduleRender();
}, {passive:true});
cv.addEventListener('touchend', function(){ drag=null; });

document.getElementById('legend').innerHTML = legendHTML();
render();
})();
</script>
</body>
</html>
"""


def _embed_payload(payload):
    """JSON payload'ı HTML şablonuna güvenle gömer (script breakout koruması)."""
    json_str = json.dumps(payload, ensure_ascii=True).replace("</", "<\\/")
    return _HTML_TEMPLATE.replace("__PAYLOAD__", json_str)


def render_branch_3d(run, branch, ar, fitting_type, pad_props, weld_legs,
                     branch_angle_deg=90.0, height=620, compact=False):
    """3D kesit görüntüleyiciyi Streamlit bileşeni olarak çizer.

    height   : bileşen yüksekliği (px).
    compact  : True -> Aşama 2 formundaki küçük önizleme (daha az etiket).
    """
    payload = build_geometry_payload(
        run, branch, ar, fitting_type, pad_props, weld_legs,
        branch_angle_deg=branch_angle_deg, compact=compact,
    )
    html = _embed_payload(payload)
    st.components.v1.html(html, height=int(height or 620), scrolling=False)
    return html
