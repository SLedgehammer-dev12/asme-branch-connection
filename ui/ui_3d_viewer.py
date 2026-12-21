"""
ASME B31.8 Pipeline Designer
Gerçekçi 3D Kesit Görüntüleyici (Branch Connection Cutaway Viewer)

Engine mantığı İÇERMEZ: yalnızca `run`/`branch` sözlüklerinden ve `ar`
(analysis_results) çıktısından geometri okur, JSON payload üretir ve
Streamlit `components.v1.html` üzerinden satır-içi (inline) vanilla-canvas
HTML/JS görüntüleyiciyi çalıştırır. Harici CDN/bağımlılık YOKTUR; PyInstaller
ile sorunsuz paketlenir (ayrı dosya yok, tamamı bu modül içindedir).

Referans projeksiyon / painter's algorithm / cutaway açısı / opaklık ve kamera
presetleri için:
  - Radiography/web/src/components/WeldSetup3D.tsx
  - WPS/static/js/pipe_3d.js  (saddle / sleeve / pad geometrisi)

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
    """Fitting tipini 3D gövde sınıfına çevirir (ui_diagram_3d ile aynı mantık)."""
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
    geometri spec üretir. Streamlit'e dokunmaz; hiçbir mühendislik hesabı yapmaz —
    yalnızca `ar` içindeki hazır değerleri okur ve görsel ölçeklere çevirir.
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

    # Fitting gövdesi sınıflandırması + boyutları (ui_diagram_3d.py ile parite)
    cf = _classify_fit(fitting_type)
    st_info = ar.get("split_tee") or {}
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

    # Olet / tee gövde boyları
    if cf["is_weldolet"]:
        h_body = max(r_b * 1.3, 65.0)
        r_base, r_top = r_b * 1.3, r_b * 0.9
    elif cf["is_sockolet"]:
        h_body = max(r_b * 0.55, 32.0)
        r_base, r_top = r_b * 1.5, r_b * 1.05
    elif cf["is_olet"]:
        h_body = max(r_b * 1.1, 40.0)
        r_base, r_top = r_b * 1.3, r_b * 0.95
    elif cf["is_welding_tee"]:
        h_body = max(r_b * 0.9, 55.0)
        r_base, r_top = r_b * 1.5, r_b
    else:
        h_body = 0.0
        r_base = r_b
        r_top = r_b

    half_len = max(run_od * 0.9, d_hole * 1.6, (l_sleeve / 2.0 + run_od * 0.3) if l_sleeve else 0.0, 300.0)
    branch_h = max(branch_od * 1.5, l_eff * 1.6, 250.0)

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
        "half_len": half_len,
        "branch_h": branch_h,
        "is_exempt": bool(ar.get("is_exempt", False)),
        "op_type": str(ar.get("op_type", "")),
    }


# ---------------------------------------------------------------------------
# Satır-içi HTML/JS görüntüleyici (harici CDN yok, tek dosya, PyInstaller dostu)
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
  #bar{position:absolute;top:6px;left:6px;display:flex;flex-wrap:wrap;gap:4px;z-index:5;}
  #bar button{font:600 11px/1 system-ui,sans-serif;color:#0f172a;background:#ffffff;
    border:1px solid #cbd5e1;border-radius:6px;padding:4px 9px;cursor:pointer;
    box-shadow:0 1px 2px rgba(15,23,42,.08);}
  #bar button.on{background:#1d4ed8;color:#fff;border-color:#1d4ed8;}
  #bar button.preset{color:#334155;}
  #legend{position:absolute;top:6px;right:6px;z-index:5;font:600 10.5px/1.4 system-ui,sans-serif;
    color:#1e293b;background:rgba(255,255,255,.9);border:1px solid #cbd5e1;
    border-radius:6px;padding:5px 8px;max-width:46%;pointer-events:none;}
  #legend .f{color:#0f766e;}
</style>
</head>
<body>
<div id="wrap">
  <canvas id="cv"></canvas>
  <div id="bar">
    <button id="bCut" class="on">Kesit</button>
    <button id="bFull">Tam model</button>
    <button id="bLabel" class="on">Etiketler</button>
    <button id="bReset">Görünümü sıfırla</button>
    <button id="bIso" class="preset">İzometrik</button>
    <button id="bCross" class="preset">Ön kesit</button>
    <button id="bTop" class="preset">Üst</button>
  </div>
  <div id="legend"></div>
</div>
<script>
(function(){
"use strict";
const P = __PAYLOAD__;

// --- State ---
let yaw = 0.62, pitch = 0.42, zoom = 1.0;
let cutaway = true, showLabels = true;
let drag = null;
const PRESETS = {
  iso:   {yaw: 0.62, pitch: 0.42, zoom: 1.0},
  cross: {yaw: 0.0,  pitch: 0.02, zoom: 1.05},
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
const F = P.fit;
const weldIn = P.weld.inner;
const isCompact = !!P.compact;
const alpha = betaRad - Math.PI / 2;   // branch tilt about Z

const maxExtent = Math.max(R * 2.4, halfLen * 1.1, R + branchH + Rb, (F.l_sleeve || 0) / 2 + R);
const camDist = maxExtent * 3.6;
let pipeOp = cutaway ? 0.92 : 0.38;

function project(pt){
  const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
  const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
  const x1 = pt.x * cosY + pt.z * sinY;
  const z1 = -pt.x * sinY + pt.z * cosY;
  const y2 = pt.y * cosP - z1 * sinP;
  const z2 = pt.y * sinP + z1 * cosP;
  const baseScale = (Math.min(W, H) * 0.62 * zoom) / maxExtent;
  const persp = camDist / Math.max(camDist - z2, maxExtent * 0.4);
  const s = baseScale * persp;
  return {x: W/2 + x1*s, y: H/2 - y2*s, depth: z2, scale: s};
}

function rotZ(v, a){
  const c = Math.cos(a), s = Math.sin(a);
  return {x: v.x*c - v.y*s, y: v.x*s + v.y*c, z: v.z};
}

// Branch axis: root at (0, R, 0) directed by b=(cosB, sinB, 0); s=-1 left, +1 right
function wallPoint(t, s, r){
  return {x: t*cosB - s*r*sinB, y: R + t*sinB + s*r*cosB, z: 0};
}

// --- Draw lists ---
const quads = [];      // 3D surface quads (raw pts, painter's algorithm)
const lines = [];      // 3D weld / ring strokes
const sections = [];   // 2D section polygons on z=0 plane

function pushQuad(p00,p10,p11,p01, fill, stroke, lw, depthBias){
  quads.push({pts:[p00,p10,p11,p01], fill, stroke, lw:lw||0.5, bias:depthBias||0});
}

function shadeSteel(aMid){
  const l = 0.55 + 0.45 * Math.sin(aMid + 0.5);
  const r = Math.round(128 + 72*l), g = Math.round(150 + 70*l), b = Math.round(185 + 62*l);
  return `rgba(${r},${g},${b},${pipeOp})`;
}

// --- Run pipe cylinder (axis X) ---
function addRunCylinder(){
  const nZ = 22, nT = 44;
  for (let iz=0; iz<nZ; iz++){
    const x0 = -halfLen + (iz/nZ)*(2*halfLen);
    const x1 = -halfLen + ((iz+1)/nZ)*(2*halfLen);
    for (let it=0; it<nT; it++){
      const a0 = (it/nT)*2*Math.PI, a1 = ((it+1)/nT)*2*Math.PI;
      const aMid = (a0+a1)/2;
      if (cutaway && Math.cos(aMid) > 0) continue;
      pushQuad(
        {x:x0,y:R*Math.sin(a0),z:R*Math.cos(a0)},
        {x:x1,y:R*Math.sin(a0),z:R*Math.cos(a0)},
        {x:x1,y:R*Math.sin(a1),z:R*Math.cos(a1)},
        {x:x0,y:R*Math.sin(a1),z:R*Math.cos(a1)},
        shadeSteel(aMid), `rgba(51,85,130,${0.35*pipeOp})`, 0.5, 0);
      pushQuad(
        {x:x0,y:Ri*Math.sin(a0),z:Ri*Math.cos(a0)},
        {x:x1,y:Ri*Math.sin(a0),z:Ri*Math.cos(a0)},
        {x:x1,y:Ri*Math.sin(a1),z:Ri*Math.cos(a1)},
        {x:x0,y:Ri*Math.sin(a1),z:Ri*Math.cos(a1)},
        `rgba(30,41,59,${Math.min(0.95, pipeOp*1.1)})`, 'rgba(30,41,59,0.2)', 0.5, -0.1);
    }
  }
  const nTE = 40;
  for (const xEnd of [-halfLen, halfLen]){
    for (let it=0; it<nTE; it++){
      const a0=(it/nTE)*2*Math.PI, a1=((it+1)/nTE)*2*Math.PI, aMid=(a0+a1)/2;
      if (cutaway && Math.cos(aMid) > 0) continue;
      pushQuad(
        {x:xEnd,y:R*Math.sin(a0),z:R*Math.cos(a0)},
        {x:xEnd,y:R*Math.sin(a1),z:R*Math.cos(a1)},
        {x:xEnd,y:Ri*Math.sin(a1),z:Ri*Math.cos(a1)},
        {x:xEnd,y:Ri*Math.sin(a0),z:Ri*Math.cos(a0)},
        'rgba(30,41,59,0.92)', 'rgba(15,23,42,0.65)', 0.6, 0.05);
    }
  }
}

// --- Branch pipe (saddle-cut, tilted) ---
function branchRings(radius){
  const nSeg = 44;
  const rings = [];
  for (let j=0; j<=nSeg; j++){
    const a = (j/nSeg)*2*Math.PI;
    const z = radius*Math.sin(a);
    const x = radius*Math.cos(a);
    const ySurf = Math.sqrt(Math.max(R*R - z*z, 1e-6));
    const bot = rotZ({x:x, y:ySurf - R, z:z}, alpha);
    const top = rotZ({x:x, y:ySurf - R + branchH, z:z}, alpha);
    rings.push({bot:{x:bot.x, y:bot.y + R, z:bot.z}, top:{x:top.x, y:top.y + R, z:top.z}});
  }
  return rings;
}

function addBranch(){
  const outer = branchRings(Rb);
  for (let j=0; j<outer.length-1; j++){
    const r0 = outer[j], r1 = outer[j+1];
    const zMid = (r0.bot.z + r0.top.z + r1.bot.z + r1.top.z)/4;
    if (cutaway && zMid > 0) continue;
    const aMid = Math.atan2(r0.top.y - R, r0.top.x);
    pushQuad(r0.bot, r1.bot, r1.top, r0.top, shadeSteel(aMid), 'rgba(71,85,105,0.5)', 0.5, 0.02);
  }
  const inner = branchRings(Rbi);
  for (let j=0; j<inner.length-1; j++){
    const r0 = inner[j], r1 = inner[j+1];
    const zMid = (r0.bot.z + r0.top.z + r1.bot.z + r1.top.z)/4;
    if (cutaway && zMid > 0) continue;
    pushQuad(r0.bot, r1.bot, r1.top, r0.top, 'rgba(30,41,59,0.92)', 'rgba(30,41,59,0.2)', 0.5, -0.08);
  }
}

// --- Fitting: olet / welding tee (tapered cylinder) ---
function addFrustum(){
  const nSeg = 40, nT = 12;
  for (let it=0; it<nT; it++){
    const t0 = F.h_body*(it/nT), t1 = F.h_body*((it+1)/nT);
    const r0 = F.r_base + (F.r_top - F.r_base)*(t0/F.h_body);
    const r1 = F.r_base + (F.r_top - F.r_base)*(t1/F.h_body);
    for (let j=0; j<nSeg; j++){
      const a0=(j/nSeg)*2*Math.PI, a1=((j+1)/nSeg)*2*Math.PI, aMid=(a0+a1)/2;
      if (cutaway && Math.cos(aMid) > 0) continue;
      pushQuad(
        {x:R + t0, y: r0*Math.sin(a0), z: r0*Math.cos(a0)},
        {x:R + t1, y: r1*Math.sin(a0), z: r1*Math.cos(a0)},
        {x:R + t1, y: r1*Math.sin(a1), z: r1*Math.cos(a1)},
        {x:R + t0, y: r0*Math.sin(a1), z: r0*Math.cos(a1)},
        'rgba(180,83,9,0.92)', 'rgba(146,64,14,0.7)', 0.5, 0.03);
    }
  }
}

// --- Fitting: sleeve / saddle (larger cylinder shell) ---
function addSleeve(){
  const nZ = 16, nT = 48;
  const rOut = R + F.t_sleeve;
  const len = F.l_sleeve;
  const isSaddle = F.kind === 'saddle';
  const col = F.pressure ? 'rgba(8,145,178,0.6)' : 'rgba(6,182,212,0.6)';
  for (let iz=0; iz<nZ; iz++){
    const x0=-len/2 + (iz/nZ)*len, x1=-len/2 + ((iz+1)/nZ)*len;
    for (let it=0; it<nT; it++){
      const a0=(it/nT)*2*Math.PI, a1=((it+1)/nT)*2*Math.PI, aMid=(a0+a1)/2;
      if (isSaddle && Math.cos(aMid) < -0.2) continue;
      if (cutaway && Math.cos(aMid) > 0) continue;
      pushQuad(
        {x:x0,y:rOut*Math.sin(a0),z:rOut*Math.cos(a0)},
        {x:x1,y:rOut*Math.sin(a0),z:rOut*Math.cos(a0)},
        {x:x1,y:rOut*Math.sin(a1),z:rOut*Math.cos(a1)},
        {x:x0,y:rOut*Math.sin(a1),z:rOut*Math.cos(a1)},
        col, 'rgba(14,116,144,0.5)', 0.5, 0.04);
    }
  }
  for (const xEnd of [-len/2, len/2]){
    const ring=[];
    for (let it=0; it<=48; it++){
      const a=(it/48)*2*Math.PI;
      ring.push({x:xEnd, y:rOut*Math.sin(a), z:rOut*Math.cos(a)});
    }
    lines.push({pts:ring, color:'#f59e0b', lw:2});
  }
}

// --- Fitting: reinforcing pad (curved patch) ---
function addPad(){
  const nX = 12, nT = 16;
  const rOut = R + F.t_pad;
  const aSpan = Math.min(Math.asin(Math.min(1, F.r_pad / R)), 1.25);
  const bands = [[-F.r_pad, -rHole], [rHole, F.r_pad]];
  for (const band of bands){
    const x0b = band[0], x1b = band[1];
    if (x1b - x0b < 1e-3) continue;
    for (let ix=0; ix<nX; ix++){
      const x0 = x0b + (ix/nX)*(x1b-x0b);
      const x1 = x0b + ((ix+1)/nX)*(x1b-x0b);
      for (let it=0; it<nT; it++){
        const a0 = -aSpan + (it/nT)*2*aSpan, a1 = -aSpan + ((it+1)/nT)*2*aSpan, aMid=(a0+a1)/2;
        if (cutaway && Math.cos(aMid) > 0) continue;
        pushQuad(
          {x:x0,y:R*Math.sin(a0),z:R*Math.cos(a0)},
          {x:x1,y:R*Math.sin(a0),z:R*Math.cos(a0)},
          {x:x1,y:rOut*Math.sin(a1),z:rOut*Math.cos(a1)},
          {x:x0,y:rOut*Math.sin(a1),z:rOut*Math.cos(a1)},
          'rgba(217,119,6,0.9)', 'rgba(146,64,14,0.6)', 0.5, 0.04);
      }
    }
  }
}

// --- Weld rings (branch-to-header + pad outer) ---
function addWeldRings(){
  const n = 48;
  const ringR = Math.min(Rb + weldIn, F.r_pad > 0 ? F.r_pad : Rb + weldIn);
  const r1=[];
  for (let it=0; it<=n; it++){
    const a=(it/n)*2*Math.PI;
    const x = ringR*Math.cos(a), z = ringR*Math.sin(a);
    const y = Math.sqrt(Math.max(R*R - z*z, 1e-6)) + 1.5;
    r1.push({x:x, y:y, z:z});
  }
  lines.push({pts:r1, color:'#a855f7', lw:3});
  if (F.has_pad && F.t_pad > 0){
    const r2=[];
    for (let it=0; it<=n; it++){
      const a=(it/n)*2*Math.PI;
      const x=F.r_pad*Math.cos(a), z=F.r_pad*Math.sin(a);
      const y=Math.sqrt(Math.max(R*R - z*z, 1e-6)) + F.t_pad*0.5;
      r2.push({x:x, y:y, z:z});
    }
    lines.push({pts:r2, color:'#9333ea', lw:3});
  }
}

// --- 2D section profile (z=0 plane), world coords (run center y=0) ---
function addSection(){
  const xSpan = Math.max(R*0.7, rHole*2.2, F.r_pad*1.2, halfLen*0.9);
  const steel = 'rgba(71,85,105,0.55)';
  const steelStroke = '#334155';
  function poly(pts, fill, stroke, lw){
    sections.push({pts:pts.map(p=>project({x:p.x,y:p.y,z:0})), fill, stroke, lw:lw||1.2});
  }
  function rect(x0,x1,y0,y1, fill, stroke){ poly([{x:x0,y:y0},{x:x1,y:y0},{x:x1,y:y1},{x:x0,y:y1}], fill, stroke); }

  // header walls (interrupted by opening) + bottom wall
  rect(-xSpan, -rHole, Ri, R, steel, steelStroke);
  rect(rHole, xSpan, Ri, R, steel, steelStroke);
  rect(-xSpan, xSpan, -R, -Ri, steel, steelStroke);

  // branch walls (tilted)
  for (const s of [-1, 1]){
    poly([wallPoint(0,s,Rb), wallPoint(branchH,s,Rb), wallPoint(branchH,s,Rbi), wallPoint(0,s,Rbi)],
         'rgba(148,163,184,0.55)', steelStroke);
  }

  // A1: header excess band (blue)
  const excH = Math.max(P.run.WT_net - P.t_h_req, 0);
  if (excH > 0.5 && P.areas.A1 > 0){
    rect(-rHole, rHole, Ri, Ri + excH, 'rgba(37,99,235,0.75)', '#1d4ed8');
  }
  // A2: branch excess (green)
  const excB = Math.max(P.branch.WT_net - P.t_b_req, 0);
  const effH = Math.min(LEff, branchH*0.9);
  if (excB > 0.5 && P.areas.A2 > 0){
    for (const s of [-1, 1]){
      poly([wallPoint(0,s,Rbi), wallPoint(effH,s,Rbi), wallPoint(effH,s,Rbi+excB), wallPoint(0,s,Rbi+excB)],
           'rgba(22,163,74,0.75)', '#15803d');
    }
  }
  // A3: weld fillet triangles (orange)
  if (P.areas.A3 > 0){
    for (const s of [-1, 1]){
      const bx = wallPoint(0,s,Rb).x;
      poly([{x:bx,y:R},{x:bx + s*weldIn,y:R},{x:bx,y:R + weldIn}], 'rgba(234,88,12,0.85)', '#c2410c');
    }
  }
  // A4: pad/sleeve band (purple)
  if (P.areas.A4 > 0 && F.t_pad > 0){
    const w = (F.kind === 'sleeve' || F.kind === 'split_tee' || F.kind === 'saddle') ? F.l_sleeve/2 : F.r_pad;
    rect(-w, -rHole, R, R + F.t_pad, 'rgba(126,34,206,0.7)', '#7e22ce');
    rect(rHole, w, R, R + F.t_pad, 'rgba(126,34,206,0.7)', '#7e22ce');
  }
}

// --- Labels ---
function fmt(v){ return (Math.round(v*10)/10).toString(); }
function escapeHtml(s){ return String(s).replace(/[&<>]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }
function legendHTML(){
  const t = P.fitting_type || 'Fabricated Branch';
  return '<b>' + escapeHtml(t) + '</b><br>' +
    '<span class="f">Ana</span> OD ' + fmt(P.run.OD) + ' · WT ' + fmt(P.run.WT_net) + ' mm<br>' +
    '<span class="f">Branş</span> OD ' + fmt(P.branch.OD) + ' · WT ' + fmt(P.branch.WT_net) + ' mm<br>' +
    'β = ' + fmt(beta) + '° · d = ' + fmt(dHole) + ' mm';
}

function drawLabels(){
  ctx.font = '600 11px system-ui,sans-serif';
  ctx.textBaseline = 'middle';
  const labels = [];
  labels.push({p:project({x:halfLen*0.8, y:R+26, z:0}), t:'OD ' + fmt(P.run.OD) + ' / WT ' + fmt(P.run.WT_net), c:'#1d4ed8'});
  const bt = project(wallPoint(branchH*0.85, 1, Rb));
  labels.push({p:{x:bt.x+10, y:bt.y-6, depth:bt.depth}, t:'OD ' + fmt(P.branch.OD) + ' / WT ' + fmt(P.branch.WT_net), c:'#15803d'});
  labels.push({p:project({x:0, y:R+14, z:0}), t:'d = ' + fmt(dHole) + ' mm' + (P.d_hole_basis ? ' (' + P.d_hole_basis + ')' : ''), c:'#0284c7'});
  labels.push({p:project({x:0, y:R+LEff+8, z:0}), t:'L_eff = ' + fmt(LEff) + ' mm', c:'#10b981'});
  for (const lb of labels){
    if (lb.p.x < 10 || lb.p.x > W-10 || lb.p.y < 12 || lb.p.y > H-12) continue;
    ctx.fillStyle = lb.c;
    ctx.textAlign = 'center';
    ctx.fillText(lb.t, lb.p.x, lb.p.y);
  }
  const a = P.areas;
  if (!isCompact && (a.A1 + a.A2 + a.A3 + a.A4 > 0)){
    ctx.textAlign = 'left';
    ctx.font = '600 10.5px system-ui,sans-serif';
    const rows = [['A1 (Ana Hat)', a.A1, '#2563eb'], ['A2 (Branşman)', a.A2, '#16a34a'],
                  ['A3 (Kaynak)', a.A3, '#ea580c'], ['A4 (Pad/Manşon)', a.A4, '#7e22ce']];
    let yy = H - 72;
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    ctx.strokeStyle = '#cbd5e1';
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(6, yy-12, 196, rows.length*16+8, 6); else ctx.rect(6, yy-12, 196, rows.length*16+8);
    ctx.fill(); ctx.stroke();
    for (const row of rows){
      ctx.fillStyle = row[2];
      ctx.fillText(row[0], 12, yy);
      ctx.fillStyle = '#334155';
      ctx.fillText(fmt(row[1]) + ' mm²', 116, yy);
      yy += 16;
    }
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
  pipeOp = cutaway ? 0.92 : 0.38;
  quads.length = 0; lines.length = 0; sections.length = 0;
  ctx.save();
  ctx.scale(dpr, dpr);

  const g = ctx.createLinearGradient(0,0,0,H);
  g.addColorStop(0, '#f4f6fa'); g.addColorStop(1, '#e6ebf2');
  ctx.fillStyle = g; ctx.fillRect(0,0,W,H);

  // floor grid
  ctx.strokeStyle = 'rgba(15,23,42,0.06)';
  ctx.lineWidth = 1;
  for (let i=-6;i<=6;i++){
    const pos = (i/6)*maxExtent*0.7;
    const a1=project({x:-maxExtent*0.7,y:-R,z:pos}), a2=project({x:maxExtent*0.7,y:-R,z:pos});
    ctx.beginPath(); ctx.moveTo(a1.x,a1.y); ctx.lineTo(a2.x,a2.y); ctx.stroke();
    const b1=project({x:pos,y:-R,z:-maxExtent*0.7}), b2=project({x:pos,y:-R,z:maxExtent*0.7});
    ctx.beginPath(); ctx.moveTo(b1.x,b1.y); ctx.lineTo(b2.x,b2.y); ctx.stroke();
  }

  addRunCylinder();
  if (F.kind === 'pad') addPad();
  if (F.kind === 'sleeve' || F.kind === 'split_tee' || F.kind === 'saddle') addSleeve();
  if (F.kind === 'weldolet' || F.kind === 'sockolet' || F.kind === 'olet' || F.kind === 'welding_tee') addFrustum();
  addBranch();
  addWeldRings();

  // painter's algorithm: project once, sort back-to-front, draw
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

  // weld / ring strokes
  for (const ln of lines){
    ctx.beginPath();
    for (let i=0;i<ln.pts.length;i++){
      const p=project(ln.pts[i]);
      if (i===0) ctx.moveTo(p.x,p.y); else ctx.lineTo(p.x,p.y);
    }
    ctx.strokeStyle = ln.color; ctx.lineWidth = ln.lw; ctx.stroke();
  }

  // section profile (cut plane) — drawn last when cutaway
  if (cutaway){
    addSection();
    for (const s of sections){
      ctx.beginPath();
      ctx.moveTo(s.pts[0].x, s.pts[0].y);
      for (let i=1;i<s.pts.length;i++) ctx.lineTo(s.pts[i].x, s.pts[i].y);
      ctx.closePath();
      ctx.fillStyle = s.fill; ctx.fill();
      ctx.strokeStyle = s.stroke; ctx.lineWidth = s.lw; ctx.stroke();
    }
  }

  if (showLabels) drawLabels();

  ctx.restore();
}

// --- Controls ---
const bCut=document.getElementById('bCut'), bFull=document.getElementById('bFull'),
      bLabel=document.getElementById('bLabel'), bReset=document.getElementById('bReset');
bCut.addEventListener('click', function(){ cutaway=!cutaway; bCut.classList.toggle('on', cutaway); render(); });
bFull.addEventListener('click', function(){ cutaway=false; bCut.classList.remove('on');
  yaw=PRESETS.iso.yaw; pitch=PRESETS.iso.pitch; zoom=PRESETS.iso.zoom; render(); });
bLabel.addEventListener('click', function(){ showLabels=!showLabels; bLabel.classList.toggle('on', showLabels); render(); });
bReset.addEventListener('click', function(){ yaw=PRESETS.iso.yaw; pitch=PRESETS.iso.pitch; zoom=PRESETS.iso.zoom;
  cutaway=true; showLabels=true; bCut.classList.add('on'); bLabel.classList.add('on'); render(); });
function preset(id, name){
  document.getElementById(id).addEventListener('click', function(){
    const p=PRESETS[name]; yaw=p.yaw; pitch=p.pitch; zoom=p.zoom; render();
  });
}
preset('bIso','iso'); preset('bCross','cross'); preset('bTop','top');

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
