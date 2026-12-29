from docengine.domain.money import (
    amount_to_words,
    convert,
    format_money,
    integer_to_words,
    usd_to_ves,
    ves_to_usd,
)


def test_venezuelan_money_formatting():
    assert format_money(59.68, "USD") == "$59,68"
    assert format_money(56145.15, "VES") == "Bs.56.145,15"
    assert format_money(1000, "USD") == "$1.000,00"


def test_usd_ves_conversion_round_trip():
    ves = usd_to_ves(59.68, 940.77)
    assert ves == 56145.15
    assert ves_to_usd(ves, 940.77) == 59.68
    assert convert(59.68, "USD", "USD", 940.77) == 59.68


def test_spanish_amount_in_words():
    assert amount_to_words(59.68, "USD") == "CINCUENTA Y NUEVE DÓLARES CON 68/100"
    assert amount_to_words(25, "USD") == "VEINTICINCO DÓLARES CON 00/100"
    assert integer_to_words(1000) == "mil"
    assert integer_to_words(1001) == "mil uno"
