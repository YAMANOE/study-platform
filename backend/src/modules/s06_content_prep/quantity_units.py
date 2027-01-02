"""Printed units as sizes and dimensions, with the substance that chemistry writes after them (``g P_4O_{10}``).

The sizes come from ``pint`` (BSD-3-Clause), which only the environment of the tools has. What a book prints is not what pint
reads: ``J/kg.K`` is J/(kg K), ``C`` after a degree sign is Celsius, ``M`` is mol/L. So every printed name is looked up in
``_NAMES`` first, and a name that is not there is not a unit.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

Dimension = tuple[tuple[tuple[str, str], float], ...]
"""((base, substance), exponent), sorted; the substance is empty when none is printed."""

_NAMES = {
    "kg": "kilogram", "g": "gram", "mg": "milligram", "ton": "metric_ton", "km": "kilometer", "m": "meter", "dm": "decimeter",
    "cm": "centimeter", "mm": "millimeter", "nm": "nanometer", "pm": "picometer", "in": "inch", "ft": "foot",
    "s": "second", "ms": "millisecond", "min": "minute", "h": "hour", "N": "newton", "kN": "kilonewton", "J": "joule",
    "kJ": "kilojoule", "MJ": "megajoule", "cal": "calorie", "kcal": "kilocalorie", "eV": "electron_volt", "W": "watt",
    "kW": "kilowatt", "MW": "megawatt", "GW": "gigawatt", "hp": "horsepower", "K": "kelvin", "°C": "delta_degree_Celsius",
    "mol": "mole", "L": "liter", "mL": "milliliter", "M": "molar", "Pa": "pascal", "kPa": "kilopascal", "atm": "atmosphere",
    "A": "ampere", "mA": "milliampere", "V": "volt", "C": "coulomb", "F": "farad", "T": "tesla", "Hz": "hertz", "rad": "radian",
}  # fmt: skip
_FACTOR = re.compile(r"(°C|[A-Za-z]+)(?:\^?\{?(-?\d)\}?)?")
_FORMULA = r"(?:[A-Z][a-z]?|\(|\)|_?\{?\d+\}?|[·.](?=\d|[A-Z]))+"
_SUBSTANCE = re.compile(rf"(\S+)\s+(\({_FORMULA}\)|{_FORMULA})")


@dataclass(frozen=True)
class Unit:
    size: float
    """How many kg, m, s, K, mol, A it is."""
    dimension: Dimension
    scale: str = ""
    """``C`` or ``K`` for a bare temperature unit: 20 °C is not 20 K, although a difference of 20 is the same."""


@lru_cache(maxsize=1)
def _registry() -> Any:
    import pint  # noqa: PLC0415

    return pint.UnitRegistry()


@lru_cache(maxsize=512)
def read_unit(text: str) -> Unit | None:
    """``J/kg.K``, ``m/s^2``, ``g P_4O_{10}``, ``g/mol (KOH)``; None when a part of it is not a known unit."""
    text = " ".join(text.replace("\\ ", " ").split())
    substance = ""
    if named := _SUBSTANCE.fullmatch(text):
        text, substance = named[1], re.sub(r"[_{}]", "", named[2])
        if substance[0] == "(" and substance.count("(") == 1 and substance[-1] == ")":
            substance = substance[1:-1]
    over, *under = text.replace(" ", "").split("/")
    if len(under) > 1:
        return None
    size = 1.0
    dimension: dict[tuple[str, str], float] = {}
    for side, sign in ((over, 1), (under[0] if under else "", -1)):
        for part in side.split(".") if side else []:
            match = _FACTOR.fullmatch(part)
            if not match or match[1] not in _NAMES:
                return None
            power = sign * int(match[2] or 1)
            one = _registry().Quantity(1.0, _NAMES[match[1]]).to_base_units()
            size *= float(one.magnitude) ** power
            for base, exponent in one.dimensionality.items():
                if base == "[mass]" and match[1] not in ("g", "kg", "mg", "ton"):
                    key = (base, "")
                elif base in ("[mass]", "[substance]") or match[1] in ("L", "mL", "M"):
                    key = (base, substance)
                else:
                    key = (base, "")
                dimension[key] = dimension.get(key, 0) + float(exponent) * power
    scale = {"°C": "C", "K": "K"}.get(text, "")
    return Unit(size, dimension_of(dimension), scale)


def dimension_of(powers: dict[tuple[str, str], float]) -> Dimension:
    return tuple(sorted((key, round(power, 9)) for key, power in powers.items() if abs(power) > 1e-9))


def plain(dimension: Dimension) -> dict[str, float]:
    """The dimension without the names of substances."""
    total: dict[str, float] = {}
    for (base, _), power in dimension:
        total[base] = round(total.get(base, 0) + power, 9)
    return {base: power for base, power in total.items() if power}


def _named(dimension: Dimension) -> dict[str, dict[str, float]]:
    """What is left of every substance: ``g`` without a name cancels against ``g`` of any one substance."""
    found: dict[str, dict[str, float]] = {}
    for base in {b for (b, _), _ in dimension}:
        powers = {name: power for (b, name), power in dimension if b == base}
        loose = powers.pop("", 0.0)
        for name, power in list(powers.items()):
            if loose and power * loose < 0 and abs(power) <= abs(loose):
                loose += power
                del powers[name]
        found[base] = powers
    return found


def agree(one: Dimension, two: Dimension) -> str:
    """``same``, ``substance`` when only the names of substances differ, or ``differ``."""
    if plain(one) != plain(two):
        return "differ"
    left, right = _named(one), _named(two)
    for powers in (*left.values(), *right.values()):
        if len(powers) > 1 and min(powers.values()) < 0 < max(powers.values()):
            return "substance"
    for base in left.keys() & right.keys():
        if left[base] and right[base] and set(left[base]) != set(right[base]):
            return "substance"
    return "same"


def shown(dimension: Dimension) -> str:
    """For a reason that a person reads."""
    symbols = {"[mass]": "kg", "[length]": "m", "[time]": "s", "[temperature]": "K", "[substance]": "mol", "[current]": "A"}
    parts = [
        f"{symbols.get(base, base)}{'' if power == 1 else f'^{power:g}'}{f' of {name}' if name else ''}"
        for (base, name), power in dimension
    ]
    return " ".join(parts) or "no unit"
