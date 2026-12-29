"""Money domain service.

Centralises *every* currency rule so it lives in one place (Clean layering):
  * Venezuelan number formatting  -> "$59,68" / "Bs.56.145,15"
  * USD <-> VES conversion (rate is VES per 1 USD)
  * Spanish amount-in-words for non-fiscal receipts ("CON 68/100")

Pure functions, framework-free, fully unit-tested.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

CURRENCY_SIGNS = {"USD": "$", "VES": "Bs."}


def _quantize(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _group_thousands(integer_part: str) -> str:
    out: list[str] = []
    while integer_part:
        out.insert(0, integer_part[-3:])
        integer_part = integer_part[:-3]
    return ".".join(out)


def format_money(amount: float, currency: str) -> str:
    """Format a monetary amount in Venezuelan style.

    Thousands separated by '.' and decimals by ','. USD is prefixed with '$',
    VES with 'Bs.'  e.g. 59145.15 -> 'Bs.59.145,15', 59.68 -> '$59,68'.
    """
    neg = amount < 0
    amount = abs(amount)
    ent = int(amount)
    cents = int(round((amount - ent) * 100))
    if cents == 100:  # rounding carry
        ent += 1
        cents = 0
    sign = CURRENCY_SIGNS.get(currency, "")
    text = f"{sign}{_group_thousands(str(ent))},{cents:02d}"
    return f"-{text}" if neg else text


def usd_to_ves(amount_usd: float, rate: float) -> float:
    if not rate:
        return 0.0
    return float(_quantize(amount_usd * rate))


def ves_to_usd(amount_ves: float, rate: float) -> float:
    if not rate:
        return 0.0
    return float(_quantize(amount_ves / rate))


def convert(amount: float, from_ccy: str, to_ccy: str, rate: float) -> float:
    """Convert ``amount`` expressed in ``from_ccy`` into ``to_ccy``.

    ``rate`` is always VES per 1 USD. Same-currency is a no-op.
    """
    if from_ccy == to_ccy:
        return float(_quantize(amount))
    if from_ccy == "USD" and to_ccy == "VES":
        return usd_to_ves(amount, rate)
    if from_ccy == "VES" and to_ccy == "USD":
        return ves_to_usd(amount, rate)
    raise ValueError(f"Unsupported conversion {from_ccy} -> {to_ccy}")


# ---------------------------------------------------------------------------
# Spanish amount-in-words (masculine: DÓLARES / BOLÍVARES)
# ---------------------------------------------------------------------------
_UNITS = ["", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"]
_TEN_TO_FIFTEEN = ["diez", "once", "doce", "trece", "catorce", "quince"]
_SIXTEEN_TO_NINETEEN = [
    "dieciséis", "diecisiete", "dieciocho", "diecinueve",
]
_TWENTY_TO_TWENTYNINE = [
    "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro",
    "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve",
]
_DECENAS = [(30, "treinta"), (40, "cuarenta"), (50, "cincuenta"), (60, "sesenta"),
            (70, "setenta"), (80, "ochenta"), (90, "noventa")]
_HUNDREDS = ["", "", "doscientos", "trescientos", "cuatrocientos", "quinientos",
             "seiscientos", "setecientos", "ochocientos", "novecientos"]


def _under_1000(n: int) -> str:
    if n == 0:
        return ""
    if n < 10:
        return _UNITS[n]
    if n <= 15:
        return _TEN_TO_FIFTEEN[n - 10]
    if n < 20:
        return _SIXTEEN_TO_NINETEEN[n - 16]
    if n < 30:
        return _TWENTY_TO_TWENTYNINE[n - 20]
    for value, name in _DECENAS:
        if n < value + 10:
            rest = n - value
            return name + (" y " + _UNITS[rest] if rest else "")
    return ""


def _hundreds(n: int) -> str:
    if n == 0:
        return ""
    if n < 100:
        return _under_1000(n)
    if n == 100:
        return "cien"
    c = n // 100
    rest = n % 100
    prefix = "ciento" if c == 1 else _HUNDREDS[c]
    return prefix + (" " + _under_1000(rest) if rest else "")


def _apocopate(word: str) -> str:
    """Apocopation before 'mil'/'millones': uno->un, veintiuno->veintiún."""
    return word.replace("veintiuno", "veintiún").replace("uno", "un")


def integer_to_words(n: int) -> str:
    """Spanish integer to words (masculine). Supports up to ~10^12."""
    if n == 0:
        return "cero"
    if n < 0:
        return "menos " + integer_to_words(-n)

    millions = n // 1_000_000
    thousands = (n % 1_000_000) // 1000
    units = n % 1000

    parts: list[str] = []
    if millions:
        parts.append("un millón" if millions == 1
                     else _apocopate(integer_to_words(millions)) + " millones")
    if thousands:
        parts.append("mil" if thousands == 1
                     else _apocopate(_hundreds(thousands)) + " mil")
    if units:
        parts.append(_hundreds(units))
    return " ".join(p for p in parts if p)


def amount_to_words(amount: float, currency: str) -> str:
    """Amount in Spanish words with 'CON xx/100' suffix.

    e.g. amount_to_words(59.68, 'USD') -> 'CINCUENTA Y NUEVE DÓLARES CON 68/100'
    """
    ent = int(amount)
    cents = int(round((amount - ent) * 100))
    if cents == 100:
        ent += 1
        cents = 0
    noun = "DÓLAR" if currency == "USD" else "BOLÍVAR"
    if ent == 1:
        nombre = f"UN {noun}"
    else:
        nombre = f"{integer_to_words(ent).upper()} {noun}ES"
    return f"{nombre} CON {cents:02d}/100"
