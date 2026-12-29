"""Seven-standard CO2-based Indoor Air Quality (IAQ) evaluation with 1:1 NaN/None preservation.

Supports all 7 international CO₂ standards from Carbonfly (RWTH Aachen University):
- ``EN``: European Standard CEN/EN 16798-1:2019 (delta CO₂ above outdoor)
- ``LEHB``: Japanese Law for Environmental Health in Buildings (absolute indoor CO₂)
- ``SS``: Singapore Standard SS 554:2016 (delta CO₂)
- ``HK``: Hong Kong Environmental Protection Department Guidance Notes (absolute CO₂)
- ``UBA``: German Umweltbundesamt Gesundheitsschutz 11-2008 (absolute CO₂)
- ``DOSH``: Malaysia DOSH ICOP IAQ 2010 (absolute CO₂)
- ``NBR``: Brazilian ABNT NBR 16401-3:2008 & NBR 17037:2023 (delta CO₂)
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence
import warnings

from .physiology import co2_mass_fraction_to_ppm, co2_volume_fraction_to_ppm
from .properties import IAQ_STANDARDS


CO2_UNITS: tuple[str, ...] = ("mass_fraction", "volume_fraction", "ppm")


IAQ_STANDARD_METADATA: dict[str, dict[str, Any]] = {
    "EN": {
        "name": "European Standard CEN/EN 16798-1:2019",
        "labels": {
            1: "Category I",
            2: "Category II",
            3: "Category III",
            4: "Category IV",
        },
    },
    "LEHB": {
        "name": "Japanese Law for Environmental Health in Buildings (LEHB)",
        "labels": {1: "Acceptable", 2: "Unacceptable"},
    },
    "SS": {
        "name": "Singapore Standard SS 554:2016",
        "labels": {1: "Acceptable", 2: "Unacceptable"},
    },
    "HK": {
        "name": "Hong Kong Environmental Protection Department (HK EPD)",
        "labels": {1: "Excellent Class", 2: "Good Class", 3: "Unacceptable"},
    },
    "UBA": {
        "name": "German Environment Agency (Umweltbundesamt, UBA 2008)",
        "labels": {
            1: "Hygienically safe",
            2: "Hygienically conspicuous",
            3: "Hygienically unacceptable",
        },
    },
    "DOSH": {
        "name": "Department of Occupational Safety and Health (DOSH) Malaysia ICOP 2010",
        "labels": {1: "Acceptable", 2: "Unacceptable"},
    },
    "NBR": {
        "name": "Brazilian Standard ABNT NBR 16401-3:2008 / NBR 17037:2023",
        "labels": {1: "Acceptable", 2: "Unacceptable"},
    },
}


def normalize_co2_unit(
    co2_unit: str | None = None,
    *,
    mass_fraction_input: bool = True,
) -> str:
    """Resolve explicit ``co2_unit`` or fall back to legacy ``mass_fraction_input``.

    Legacy semantics:
    - ``mass_fraction_input=True`` -> ``'mass_fraction'``
    - ``mass_fraction_input=False`` -> ``'ppm'``
    """
    if co2_unit is None:
        return "mass_fraction" if mass_fraction_input else "ppm"
    if not isinstance(co2_unit, str):
        raise ValueError(
            f"Unsupported co2_unit {co2_unit!r}. Expected one of: {', '.join(CO2_UNITS)}"
        )
    text = co2_unit.strip().lower()
    if text not in CO2_UNITS:
        raise ValueError(
            f"Unsupported co2_unit {co2_unit!r}. Expected one of: {', '.join(CO2_UNITS)}"
        )
    return text


def convert_co2_values_to_ppm(
    raw_values: Sequence[Any],
    *,
    co2_unit: str | None = None,
    mass_fraction_input: bool = True,
    warn: bool = True,
) -> tuple[list[float | None], list[str]]:
    """Convert raw CO₂ probe values to ppmv while preserving 1:1 indices.

    Missing (``None`` / ``NaN``), non-finite (``±inf``), and out-of-range values
    are mapped to ``None`` at their exact indices without silent clamping.
    Non-finite and out-of-range entries always produce explicit warning messages.
    """
    unit = normalize_co2_unit(co2_unit, mass_fraction_input=mass_fraction_input)
    ppm_vals: list[float | None] = []
    n_non_finite = 0
    out_of_range: list[float] = []

    for raw in raw_values:
        if raw is None or isinstance(raw, bool):
            ppm_vals.append(None)
            continue
        try:
            fval = float(raw)
        except (TypeError, ValueError):
            ppm_vals.append(None)
            continue
        if math.isnan(fval):
            ppm_vals.append(None)
            continue
        if math.isinf(fval):
            ppm_vals.append(None)
            n_non_finite += 1
            continue

        if unit == "mass_fraction":
            if fval < 0.0 or fval > 1.0:
                ppm_vals.append(None)
                out_of_range.append(fval)
                continue
            ppm_vals.append(co2_mass_fraction_to_ppm(fval))
        elif unit == "volume_fraction":
            if fval < 0.0 or fval > 1.0:
                ppm_vals.append(None)
                out_of_range.append(fval)
                continue
            ppm_vals.append(co2_volume_fraction_to_ppm(fval))
        else:
            if fval < 0.0 or fval > 1.0e6:
                ppm_vals.append(None)
                out_of_range.append(fval)
                continue
            ppm_vals.append(fval)

    warning_msgs: list[str] = []
    if n_non_finite > 0:
        warning_msgs.append(
            f"{n_non_finite} CO2 probe value(s) were non-finite (+/-inf) for "
            f"co2_unit={unit!r} and were set to None without clamping."
        )
    if out_of_range:
        bounds = "[0, 1]" if unit in ("mass_fraction", "volume_fraction") else "[0, 1e6]"
        lo_val = min(out_of_range)
        hi_val = max(out_of_range)
        hint = ""
        if unit in ("mass_fraction", "volume_fraction") and hi_val > 1.0:
            hint = " If the field is already in ppm, specify co2_unit='ppm'."
        warning_msgs.append(
            f"{len(out_of_range)} CO2 probe value(s) out of valid range {bounds} for "
            f"co2_unit={unit!r} (min={lo_val:g}, max={hi_val:g}) were set to None "
            f"without clamping.{hint}"
        )

    if warn:
        for msg in warning_msgs:
            warnings.warn(msg, UserWarning, stacklevel=2)

    return ppm_vals, warning_msgs


def _is_missing_scalar(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return True
    try:
        num = float(val)
    except (TypeError, ValueError):
        return True
    return math.isnan(num) or math.isinf(num)


def _percentile(sorted_vals: Sequence[float], pct: float) -> float | None:
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    pos = (float(pct) / 100.0) * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo]) + frac * (float(sorted_vals[hi]) - float(sorted_vals[lo]))


def _classify_single(co2_indoor: float, co2_outdoor: float, standard: str) -> int:
    delta = co2_indoor - co2_outdoor
    if standard == "EN":
        if delta <= 550.0:
            return 1
        if delta <= 800.0:
            return 2
        if delta <= 1350.0:
            return 3
        return 4
    if standard in ("LEHB", "DOSH"):
        return 1 if co2_indoor <= 1000.0 else 2
    if standard in ("SS", "NBR"):
        return 1 if delta <= 700.0 else 2
    if standard == "HK":
        if co2_indoor <= 800.0:
            return 1
        if co2_indoor <= 1000.0:
            return 2
        return 3
    if standard == "UBA":
        if co2_indoor < 1000.0:
            return 1
        if co2_indoor <= 2000.0:
            return 2
        return 3
    raise ValueError(f"Unsupported IAQ standard {standard!r}. Supported: {', '.join(IAQ_STANDARDS)}")


class CarbonflyIAQResult:
    """Serializable 7-standard spatial CO₂ IAQ result preserving 1:1 ``None`` indices."""

    __slots__ = (
        "identifier",
        "standard",
        "standard_name",
        "outdoor_co2_ppm",
        "co2_ppm_values",
        "category_codes",
        "category_labels",
        "category_fractions",
        "mean_ppm",
        "p95_ppm",
        "max_ppm",
        "n_valid",
        "n_missing",
        "warnings",
    )

    def __init__(
        self,
        *,
        identifier: str,
        standard: str,
        standard_name: str,
        outdoor_co2_ppm: float,
        co2_ppm_values: Sequence[float | None],
        category_codes: Sequence[int | None],
        category_labels: Sequence[str | None],
        category_fractions: Mapping[str, float],
        mean_ppm: float | None = None,
        p95_ppm: float | None = None,
        max_ppm: float | None = None,
        n_valid: int | None = None,
        n_missing: int | None = None,
        warnings: Sequence[str] = (),
    ) -> None:
        if standard not in IAQ_STANDARDS:
            raise ValueError(
                f"Invalid standard {standard!r}. Expected one of: {', '.join(IAQ_STANDARDS)}"
            )
        cleaned_vals = [None if _is_missing_scalar(v) else float(v) for v in co2_ppm_values]
        cleaned_codes = [None if c is None else int(c) for c in category_codes]
        cleaned_labels = [None if lbl is None else str(lbl) for lbl in category_labels]
        if not (len(cleaned_vals) == len(cleaned_codes) == len(cleaned_labels)):
            raise ValueError(
                "co2_ppm_values, category_codes, and category_labels must have identical lengths."
            )
        self.identifier = str(identifier)
        self.standard = str(standard)
        self.standard_name = str(standard_name)
        self.outdoor_co2_ppm = float(outdoor_co2_ppm)
        self.co2_ppm_values = cleaned_vals
        self.category_codes = cleaned_codes
        self.category_labels = cleaned_labels
        self.category_fractions = {str(k): float(v) for k, v in category_fractions.items()}
        self.mean_ppm = None if _is_missing_scalar(mean_ppm) else float(mean_ppm)
        self.p95_ppm = None if _is_missing_scalar(p95_ppm) else float(p95_ppm)
        self.max_ppm = None if _is_missing_scalar(max_ppm) else float(max_ppm)
        self.n_valid = (
            int(n_valid)
            if n_valid is not None
            else sum(1 for v in cleaned_vals if v is not None)
        )
        self.n_missing = (
            int(n_missing)
            if n_missing is not None
            else sum(1 for v in cleaned_vals if v is None)
        )
        self.warnings = [str(w) for w in warnings]

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "CarbonflyIAQResult",
            "identifier": self.identifier,
            "standard": self.standard,
            "standard_name": self.standard_name,
            "outdoor_co2_ppm": self.outdoor_co2_ppm,
            "co2_ppm_values": list(self.co2_ppm_values),
            "category_codes": list(self.category_codes),
            "category_labels": list(self.category_labels),
            "category_fractions": dict(self.category_fractions),
            "mean_ppm": self.mean_ppm,
            "p95_ppm": self.p95_ppm,
            "max_ppm": self.max_ppm,
            "n_valid": self.n_valid,
            "n_missing": self.n_missing,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CarbonflyIAQResult":
        if data.get("type") not in (None, "CarbonflyIAQResult"):
            raise ValueError(f"Expected CarbonflyIAQResult dict, got {data.get('type')!r}.")
        std = str(data["standard"])
        return cls(
            identifier=str(data["identifier"]),
            standard=std,
            standard_name=str(
                data.get("standard_name", IAQ_STANDARD_METADATA[std]["name"])
            ),
            outdoor_co2_ppm=float(data.get("outdoor_co2_ppm", 400.0)),
            co2_ppm_values=data.get("co2_ppm_values", []),
            category_codes=data.get("category_codes", []),
            category_labels=data.get("category_labels", []),
            category_fractions=data.get("category_fractions", {}),
            mean_ppm=data.get("mean_ppm"),
            p95_ppm=data.get("p95_ppm"),
            max_ppm=data.get("max_ppm"),
            n_valid=data.get("n_valid"),
            n_missing=data.get("n_missing"),
            warnings=data.get("warnings", ()),
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, CarbonflyIAQResult) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"CarbonflyIAQResult({self.identifier!r}, standard={self.standard!r}, "
            f"valid={self.n_valid}/{self.n_valid + self.n_missing}, mean={self.mean_ppm})"
        )


def evaluate_co2_iaq(
    co2_ppm_values: Sequence[float | None] | float,
    standard: str = "EN",
    outdoor_co2_ppm: float = 400.0,
    identifier: str = "carbonfly_iaq",
) -> CarbonflyIAQResult:
    """Evaluate CO₂-based IAQ under any of the 7 Carbonfly standards.

    Missing / ``None`` / ``NaN`` entries are preserved as ``None`` at their exact indices.
    """
    std = str(standard).strip().upper()
    if std not in IAQ_STANDARDS:
        raise ValueError(
            f"Unsupported IAQ standard {standard!r}. Supported: {', '.join(IAQ_STANDARDS)}"
        )
    out_ppm = float(outdoor_co2_ppm)
    if not math.isfinite(out_ppm) or out_ppm < 0.0 or out_ppm > 1.0e6:
        raise ValueError(
            f"outdoor_co2_ppm must be finite and in [0, 1e6], got {out_ppm}."
        )

    if isinstance(co2_ppm_values, (int, float)) and not isinstance(co2_ppm_values, bool):
        raw_seq: list[Any] = [co2_ppm_values]
    else:
        raw_seq = list(co2_ppm_values)

    validated_ppm, warning_msgs = convert_co2_values_to_ppm(
        raw_seq, co2_unit="ppm", warn=True
    )

    meta = IAQ_STANDARD_METADATA[std]
    label_map: dict[int, str] = meta["labels"]

    cleaned_vals: list[float | None] = []
    codes: list[int | None] = []
    labels: list[str | None] = []
    counts: dict[str, int] = {lbl: 0 for lbl in label_map.values()}
    valid_vals: list[float] = []

    for val in validated_ppm:
        if val is None:
            cleaned_vals.append(None)
            codes.append(None)
            labels.append(None)
            continue
        code = _classify_single(val, out_ppm, std)
        lbl = label_map[code]
        cleaned_vals.append(val)
        valid_vals.append(val)
        codes.append(code)
        labels.append(lbl)
        counts[lbl] += 1

    n_valid = len(valid_vals)
    n_missing = len(cleaned_vals) - n_valid
    if n_valid > 0:
        fractions = {
            lbl: round(100.0 * counts[lbl] / float(n_valid), 4)
            for lbl in label_map.values()
        }
        sorted_vals = sorted(valid_vals)
        mean_ppm = sum(sorted_vals) / float(n_valid)
        p95_ppm = _percentile(sorted_vals, 95.0)
        max_ppm = sorted_vals[-1]
    else:
        fractions = {lbl: 0.0 for lbl in label_map.values()}
        mean_ppm = None
        p95_ppm = None
        max_ppm = None

    return CarbonflyIAQResult(
        identifier=identifier,
        standard=std,
        standard_name=meta["name"],
        outdoor_co2_ppm=out_ppm,
        co2_ppm_values=cleaned_vals,
        category_codes=codes,
        category_labels=labels,
        category_fractions=fractions,
        mean_ppm=mean_ppm,
        p95_ppm=p95_ppm,
        max_ppm=max_ppm,
        n_valid=n_valid,
        n_missing=n_missing,
        warnings=warning_msgs,
    )


def evaluate_probe_result_iaq(
    probe_result: Any,
    standard: str = "EN",
    outdoor_co2_ppm: float = 400.0,
    field: str = "CO2",
    mass_fraction_input: bool = True,
    identifier: str | None = None,
    co2_unit: str | None = None,
) -> CarbonflyIAQResult:
    """Evaluate CO₂ IAQ directly from a Butterfly ``ProbeResult`` (or mapping).

    Supports explicit ``co2_unit`` in ``('mass_fraction', 'volume_fraction', 'ppm')``.
    When ``co2_unit`` is omitted, preserves legacy ``mass_fraction_input`` semantics:
    ``True`` -> ``'mass_fraction'`` (``Y_CO2`` in ``[0, 1]``), ``False`` -> ``'ppm'``.
    Missing, non-finite, and out-of-range values are preserved as ``None`` at their
    exact indices with explicit warnings instead of silent clamping.
    """
    unit = normalize_co2_unit(co2_unit, mass_fraction_input=mass_fraction_input)
    if isinstance(probe_result, Mapping):
        fields = probe_result.get("fields", {})
        ident = identifier or str(probe_result.get("identifier", "probe_iaq"))
    else:
        fields = getattr(probe_result, "fields", {})
        ident = identifier or str(getattr(probe_result, "identifier", "probe_iaq"))

    if field not in fields:
        raise KeyError(
            f"Field {field!r} not found in ProbeResult fields: {list(fields.keys())}"
        )

    ppm_vals, warning_msgs = convert_co2_values_to_ppm(
        fields[field],
        co2_unit=unit,
        warn=True,
    )

    res = evaluate_co2_iaq(
        ppm_vals,
        standard=standard,
        outdoor_co2_ppm=outdoor_co2_ppm,
        identifier=ident,
    )
    if warning_msgs:
        res.warnings = list(warning_msgs) + list(res.warnings)
    return res


__all__ = [
    "CO2_UNITS",
    "IAQ_STANDARDS",
    "IAQ_STANDARD_METADATA",
    "CarbonflyIAQResult",
    "normalize_co2_unit",
    "convert_co2_values_to_ppm",
    "evaluate_co2_iaq",
    "evaluate_probe_result_iaq",
]
