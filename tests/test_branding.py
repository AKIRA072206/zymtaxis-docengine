from docengine.infrastructure.branding import brand_parts


def test_brand_header_does_not_repeat_tech_solutions():
    assert brand_parts("Zymtaxis Tech Solutions") == ("ZYMTAXIS", "TECH SOLUTIONS")
    assert brand_parts("Tech Solutions") == ("TECH SOLUTIONS", "")
    assert brand_parts("Zymtaxis") == ("ZYMTAXIS", "TECH SOLUTIONS")
