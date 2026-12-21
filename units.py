"""
units: Birim sistemleri ve donusumleri (Metric SI / Imperial US Customary).

Faz 3: Arayuzde Metric (mm, MPa, °C, bar) ve Imperial (in, psi, °F) gecisi icin
saf donusum fonksiyonlari.
"""

from typing import Any, Dict, Optional

# Donusum sabitleri
MM_PER_IN = 25.4
MPA_PER_PSI = 0.00689476
MPA_PER_BAR = 0.1
KPA_PER_PSIA = 6.89476


def pressure_to_mpa(value: float, unit: str, gauge: bool = False) -> float:
    """Basinc degerini MPa'ya cevirir. Desteklenen birimler: MPa, Barg, Bara, PSI, PSIG, PSIA, kPa.

    gauge=True iken mutlak birimler (Bara, PSIA) atmosfer basinci (0.101325 MPa) dusulerek
    gauge MPa'ya donusturulur ve 0.0 altina inmez.
    """
    unit = (unit or "MPa").strip().upper()
    if unit in ("MPA",):
        return value
    if unit in ("BARG", "BAR"):
        return value * MPA_PER_BAR
    if unit == "BARA":
        mpa = value * MPA_PER_BAR
        return max(0.0, mpa - 0.101325) if gauge else mpa
    if unit in ("PSI", "PSIG"):
        return value * MPA_PER_PSI
    if unit == "PSIA":
        mpa = value * MPA_PER_PSI
        return max(0.0, mpa - 0.101325) if gauge else mpa
    if unit == "KPA":
        return value / 1000.0
    return value


def pressure_from_mpa(mpa: float, unit: str) -> float:
    """MPa degerini hedef birime cevirir."""
    unit = (unit or "MPa").strip().upper()
    if unit in ("MPA",):
        return mpa
    if unit in ("BARG", "BARA", "BAR"):
        return mpa / MPA_PER_BAR
    if unit in ("PSI", "PSIG", "PSIA"):
        return mpa / MPA_PER_PSI
    if unit == "KPA":
        return mpa * 1000.0
    return mpa


def length_mm_to_in(mm: float) -> float:
    return mm / MM_PER_IN


def length_in_to_mm(inch: float) -> float:
    return inch * MM_PER_IN


def area_mm2_to_in2(mm2: float) -> float:
    return mm2 / (MM_PER_IN ** 2)


def area_in2_to_mm2(in2: float) -> float:
    return in2 * (MM_PER_IN ** 2)


def temp_c_to_f(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def temp_f_to_c(f: float) -> float:
    return (f - 32.0) * 5.0 / 9.0


class UnitSystem:
    """Seçili birim sistemine göre değer gösterimi/dönüşümü sağlar."""
    METRIC = "metric"
    IMPERIAL = "imperial"

    LENGTH_UNIT = {METRIC: "mm", IMPERIAL: "in"}
    PRESSURE_UNIT = {METRIC: "MPa", IMPERIAL: "psi"}
    TEMP_UNIT = {METRIC: "°C", IMPERIAL: "°F"}
    AREA_UNIT = {METRIC: "mm²", IMPERIAL: "in²"}

    def __init__(self, system: str = "metric"):
        self.system = system if system in (self.METRIC, self.IMPERIAL) else self.METRIC

    @property
    def is_metric(self) -> bool:
        return self.system == self.METRIC

    def length(self, mm: float) -> float:
        return mm if self.is_metric else length_mm_to_in(mm)

    def area(self, mm2: float) -> float:
        return mm2 if self.is_metric else area_mm2_to_in2(mm2)

    def pressure(self, mpa: float) -> float:
        return mpa if self.is_metric else pressure_from_mpa(mpa, "PSI")

    def temp(self, c: float) -> float:
        return c if self.is_metric else temp_c_to_f(c)

    def length_label(self, value: float, mm: bool = True) -> str:
        return f"{self.length(value):.2f} {self.LENGTH_UNIT[self.system]}"

    def area_label(self, mm2: float, digits: int = 2) -> str:
        return f"{self.area(mm2):.{digits}f} {self.AREA_UNIT[self.system]}"

    def pressure_label(self, mpa: float, digits: int = 3) -> str:
        return f"{self.pressure(mpa):.{digits}f} {self.PRESSURE_UNIT[self.system]}"

    def temp_label(self, c: float, digits: int = 1) -> str:
        return f"{self.temp(c):.{digits}f} {self.TEMP_UNIT[self.system]}"

    def fmt_length(self, mm: float, digits: Optional[int] = None) -> str:
        d = (2 if not self.is_metric else 1) if digits is None else digits
        return f"{self.length(mm):.{d}f} {self.LENGTH_UNIT[self.system]}"

    def fmt_area(self, mm2: float, digits: Optional[int] = None) -> str:
        d = (2 if not self.is_metric else 0) if digits is None else digits
        return f"{self.area(mm2):.{d}f} {self.AREA_UNIT[self.system]}"

    def fmt_pressure(self, mpa: float, digits: Optional[int] = None) -> str:
        d = (1 if not self.is_metric else 2) if digits is None else digits
        return f"{self.pressure(mpa):.{d}f} {self.PRESSURE_UNIT[self.system]}"

    def fmt_stress(self, mpa: float, digits: Optional[int] = None) -> str:
        d = (0 if not self.is_metric else 1) if digits is None else digits
        return f"{self.pressure(mpa):.{d}f} {self.PRESSURE_UNIT[self.system]}"

    def fmt_pressure_bar(self, bar: float, digits: Optional[int] = None) -> str:
        if self.is_metric:
            d = 1 if digits is None else digits
            return f"{bar:.{d}f} bar"
        psi = bar * 14.50377
        d = 1 if digits is None else digits
        return f"{psi:.{d}f} psi"

    def describe(self) -> Dict[str, str]:
        return {
            "system": self.system,
            "length_unit": self.LENGTH_UNIT[self.system],
            "pressure_unit": self.PRESSURE_UNIT[self.system],
            "temp_unit": self.TEMP_UNIT[self.system],
            "area_unit": self.AREA_UNIT[self.system],
        }
