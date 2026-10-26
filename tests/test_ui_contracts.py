"""
UI cagri-imza kontrat testleri.

Regresyon amaci: app.py icindeki UI cagrilarinin gonderdigi keyword argumanlar,
ilgili UI fonksiyonunun imzasi ile uyusmali. Bu test, "render_step2_recommendations()
got an unexpected keyword argument 'hot_tap_flow_ms'" seklindeki TypeError sinifini
derleme/CI asamasinda yakalar.
"""

import ast
import inspect
import os
import re

import pytest

import ui.ui_analysis as ui_ana
import ui.ui_recommendations as ui_rec
from engine import propose_fitting_dimensions

_APP_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py"
)

_UI_REC_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "ui_recommendations.py"
)

_WATCHED = {
    "render_step1_recommendations": ui_rec.render_step1_recommendations,
    "render_step2_recommendations": ui_rec.render_step2_recommendations,
    "render_fitting_analysis": ui_ana.render_fitting_analysis,
    "render_analysis_results": ui_ana.render_analysis_results,
}


def _collect_call_kwargs():
    """app.py'yi import etmeden (Streamlit calistirmadan) AST ile cagri kwargs'larini toplar."""
    with open(_APP_PATH, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=_APP_PATH)

    calls = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _WATCHED
        ):
            names = {kw.arg for kw in node.keywords if kw.arg is not None}
            calls.setdefault(node.func.id, set()).update(names)
    return calls


def test_app_ui_calls_do_not_pass_unknown_kwargs():
    calls = _collect_call_kwargs()
    assert calls, "app.py icinde izlenen UI cagrilari bulunamadi"

    problems = []
    for func_name, kwarg_names in calls.items():
        sig = inspect.signature(_WATCHED[func_name])
        accepts_var_kw = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
        if accepts_var_kw:
            continue
        unknown = kwarg_names - set(sig.parameters)
        if unknown:
            problems.append(f"{func_name} -> {sorted(unknown)}")

    assert not problems, (
        "app.py UI cagrilarinda gecersiz kwargs (imza uyusmazligi): "
        + "; ".join(problems)
    )


def test_render_step2_accepts_hot_tap_contract():
    sig = inspect.signature(ui_rec.render_step2_recommendations)
    for name in (
        "hot_tap_flow_ms",
        "hot_tap_fluid",
        "hot_tap_d_pen_mm",
        "sleeve_pressure_containing",
        "d_hole_type",
    ):
        assert name in sig.parameters, (
            f"render_step2_recommendations '{name}' parametresini kabul etmiyor"
        )


def test_render_step1_accepts_d_hole_type():
    sig = inspect.signature(ui_rec.render_step1_recommendations)
    assert "d_hole_type" in sig.parameters, (
        "render_step1_recommendations 'd_hole_type' parametresini kabul etmiyor"
    )


def _function_ast(path, func_name):
    with open(path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            return node
    return None


def _has_session_dm_results_read(fn):
    for node in ast.walk(fn):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "session_state"
            and isinstance(node.func.value.value, ast.Name)
            and node.func.value.value.id == "st"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "dm_results"
        ):
            return True
    return False


def _evaluate_calls_guard_status(fn):
    """Step-2 'evaluate_decision_matrix' çağrılarının dm_res yokluk koruması altında olup olmadığı."""
    parents = {}
    for node in ast.walk(fn):
        for child in ast.iter_child_nodes(node):
            parents[child] = node

    statuses = []
    for node in ast.walk(fn):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "evaluate_decision_matrix"
        ):
            guarded = False
            anc = parents.get(node)
            while anc is not None:
                if isinstance(anc, ast.If) and "dm_res" in ast.dump(anc.test):
                    guarded = True
                    break
                anc = parents.get(anc)
            statuses.append(guarded)
    return statuses


def test_step2_reuses_session_dm_results():
    """Slice A sınırı: Step 2, st.session_state.dm_results'i yeniden kullanmalı ve
    yalnızca yoksa karar matrisini yeniden hesaplamalı (Streamlit runtime'sız AST doğrulaması)."""
    fn = _function_ast(_UI_REC_PATH, "render_step2_recommendations")
    assert fn is not None, "render_step2_recommendations bulunamadi"

    assert _has_session_dm_results_read(fn), (
        "render_step2_recommendations st.session_state.get('dm_results') okumali (reuse yolu)"
    )

    guards = _evaluate_calls_guard_status(fn)
    assert guards, "render_step2_recommendations içinde evaluate_decision_matrix çağrısı bulunamadi"
    assert all(guards), (
        "Step-2 evaluate_decision_matrix yalnızca dm_results yokken çağrılmalı (korumasız çağrı tespit edildi)"
    )


class TestCachedHtmlReportParity:
    """`_cached_html_report` @st.cache_data sarmalayıcısı her girdiyi motora birebir
    iletmeli: alt fonksiyonun ürettiği HTML, doğrudan kurulan bir
    PipelineExpertEngine.generate_html_report(...) çağrısıyla aynı olmalı (Streamlit
    runtime'sız, __wrapped__ üzerinden doğrulama)."""

    _RUN = {"OD_mm": 323.9, "WT_mm": 9.5, "SMYS_MPa": 241.0, "Standard": "API 5L", "Grade": "B", "NPS": "12"}
    _BRANCH = {"OD_mm": 168.3, "WT_mm": 7.1, "SMYS_MPa": 241.0, "Standard": "API 5L", "Grade": "B", "NPS": "6"}
    _KW = dict(
        P_val=1.0, P_unit="MPa", F=0.72, E=0.85, T=1.0, CA_mm=3.0, op_type="New Construction",
        weld_legs={"inner": 5.0, "outer": 5.0}, pad_props={"has_pad": True, "T_pad": 8.0, "D_pad": 250.0},
        design_temp=20.0, fitting_smys=241.0, mill_tol_percent=12.5, thickness_basis="nominal",
        branch_angle_deg=90.0, location_class=None, facility_type=None, seam_type=None,
        hot_tap_flow_ms=None, hot_tap_fluid="gas", hot_tap_d_pen_mm=2.0, sleeve_pressure_containing=True,
    )
    _META = dict(project_name="Test", doc_no="CALC-TEST-001", revision="0",
                 prepared_by="QA", checked_by="Lead", approved_by="Mgr")

    @staticmethod
    def _normalize(html: str) -> str:
        # Rapor üretim tarihini gömer (datetime.now()[:10]); gece yarısı sınırında
        # karşılaştırma flake olmasın diye tarihi maskeleriz.
        return re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", html)

    def test_wrapped_matches_direct_generate_html_report(self):
        from engine import PipelineExpertEngine

        k = self._KW
        eng = PipelineExpertEngine(
            P_val=k["P_val"], P_unit=k["P_unit"], F=k["F"], E=k["E"], T=k["T"], CA_mm=k["CA_mm"],
            op_type=k["op_type"], weld_legs=k["weld_legs"], pad_props=k["pad_props"],
            design_temp=k["design_temp"], fitting_smys=k["fitting_smys"],
            mill_tol_percent=k["mill_tol_percent"], thickness_basis=k["thickness_basis"],
            branch_angle_deg=k["branch_angle_deg"], location_class=k["location_class"],
            facility_type=k["facility_type"], seam_type=k["seam_type"],
            hot_tap_flow_ms=k["hot_tap_flow_ms"], hot_tap_fluid=k["hot_tap_fluid"],
            hot_tap_d_pen_mm=k["hot_tap_d_pen_mm"], sleeve_pressure_containing=k["sleeve_pressure_containing"],
        )
        ar = eng.analyze(self._RUN, self._BRANCH, selected_fitting_type="REINFORCING PAD")

        direct = eng.generate_html_report(self._RUN, self._BRANCH, ar, **self._META)

        wrapped_fn = ui_ana._cached_html_report.__wrapped__
        wrapped = wrapped_fn(
            P_val=k["P_val"], P_unit=k["P_unit"], F=k["F"], E=k["E"], T_factor=k["T"], CA_mm=k["CA_mm"],
            op_type=k["op_type"], design_temp=k["design_temp"], mill_tol_percent=k["mill_tol_percent"],
            thickness_basis=k["thickness_basis"], branch_angle_deg=k["branch_angle_deg"],
            location_class=k["location_class"], facility_type=k["facility_type"], seam_type=k["seam_type"],
            fitting_smys=k["fitting_smys"], hot_tap_flow_ms=k["hot_tap_flow_ms"], hot_tap_fluid=k["hot_tap_fluid"],
            hot_tap_d_pen_mm=k["hot_tap_d_pen_mm"], sleeve_pressure_containing=k["sleeve_pressure_containing"],
            weld_legs=k["weld_legs"], pad_props=k["pad_props"],
            run_data=self._RUN, branch_data=self._BRANCH, ar=ar,
            project_name=self._META["project_name"], doc_no=self._META["doc_no"], revision=self._META["revision"],
            prepared_by=self._META["prepared_by"], checked_by=self._META["checked_by"], approved_by=self._META["approved_by"],
        )

        assert direct, "doğrudan HTML raporu boş olmamalı"
        assert wrapped, "sarmalanmış HTML raporu boş olmamalı"
        assert self._normalize(wrapped) == self._normalize(direct), (
            "_cached_html_report.__wrapped__ çıktısı doğrudan generate_html_report ile eşleşmiyor"
        )


class TestCachedFittingDimensionsParity:
    """`_cached_fitting_dimensions` @st.cache_data sarmalayıcısı her girdiyi motora
    birebir iletmeli: alt fonksiyonun ürettiği boyut önerisi, doğrudan
    propose_fitting_dimensions(...) çağrısıyla aynı olmalı (Streamlit runtime'sız,
    __wrapped__ üzerinden doğrulama)."""

    _RUN = {"OD_mm": 609.6, "WT_mm": 20.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "24"}
    _BRANCH = {"OD_mm": 273.0, "WT_mm": 12.0, "SMYS_MPa": 360.0, "Standard": "API 5L", "Grade": "X52", "NPS": "10"}
    # propose_fitting_dimensions yalnızca bu 4 alanı dm_res'ten okur
    _DM = {"t_h_mm": 12.7, "t_b_mm": 8.0, "wt_h_net": 11.1, "wt_b_net": 7.0}

    @staticmethod
    def _kwargs(**overrides):
        base = dict(
            run=TestCachedFittingDimensionsParity._RUN,
            branch=TestCachedFittingDimensionsParity._BRANCH,
            dm_res=TestCachedFittingDimensionsParity._DM,
            d_hole_type="ID",
            selected_fitting="REINFORCING PAD",
            weld_legs={"inner": 6.0, "outer": 6.0},
            pad_props={"has_pad": True, "T_pad": 10.0, "D_pad": 350.0},
            op_type="New Construction",
            P_mpa=7.1,
            F=0.72,
            E=1.0,
            T=1.0,
            fitting_smys=360.0,
            sleeve_pressure_containing=True,
            branch_angle_deg=90.0,
        )
        base.update(overrides)
        return base

    @pytest.mark.parametrize(
        "overrides",
        [
            {},
            {"selected_fitting": "FULL ENCIRCLEMENT SLEEVE", "op_type": "Hot Tap"},
            {"d_hole_type": "OD"},
            {"selected_fitting": "WELDING TEE (Factory)", "pad_props": {"has_pad": False}},
        ],
    )
    def test_wrapped_matches_direct(self, overrides):
        k = self._kwargs(**overrides)
        direct = propose_fitting_dimensions(**k)
        wrapped = ui_ana._cached_fitting_dimensions.__wrapped__(**k)

        assert direct, "doğrudan boyut önerisi boş olmamalı"
        assert wrapped == direct, (
            "_cached_fitting_dimensions.__wrapped__ çıktısı doğrudan "
            "propose_fitting_dimensions ile eşleşmiyor"
        )
