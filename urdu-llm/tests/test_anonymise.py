"""Tests for scripts/anonymise.py: Roman-Urdu and Urdu-script PII, format preserved, prices and business facts untouched.
Run: python -m pytest urdu-llm/tests -q"""
import pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
from anonymise import Redactor  # noqa: E402

R = Redactor("test")


def red(t):
    return R.redact(t)[0]


def shape(s):
    return re.sub(r"\d", "9", s)


def test_mobile_number_keeps_shape_and_prefix():
    out = red("mera number 0321-4567890 hai")
    m = re.search(r"03\d\d-\d{7}", out)
    assert m and m.group(0) != "0321-4567890"


def test_plus92_and_spaced_number():
    for n in ("+92 321 4567890", "0300 1234567", "03001234567"):
        out = red(f"call karein {n} par")
        assert n not in out and shape(n) in shape(out)


def test_spoken_digits_roman_and_urdu():
    out = red("number hai zero teen do ek chaar paanch chhe saat aath nau zero")
    assert "chaar paanch chhe saat aath nau zero" not in out and out.startswith("number hai zero teen")
    out = red("نمبر صفر تین دو ایک چار پانچ چھ سات آٹھ نو صفر ہے")
    assert "چار پانچ چھ سات آٹھ نو صفر" not in out


def test_short_spoken_numbers_untouched():
    assert red("do teen din lagenge") == "do teen din lagenge"


def test_cnic_card_iban_email():
    t = "CNIC 35202-1234567-1, card 4111 1111 1111 1111, IBAN PK36SCBL0000001123456702, email ali.khan@gmail.com"
    out = red(t)
    for s in ("35202-1234567-1", "4111 1111 1111 1111", "PK36SCBL0000001123456702", "ali.khan@gmail.com"):
        assert s not in out
    assert re.search(r"\d{5}-\d{7}-\d", out) and "@example.com" in out


def test_names_after_cues():
    for t, name in (("mera naam Faraz Ahmed hai", "Faraz"), ("Kamran sahab ka order", "Kamran"),
                    ("Dr Saima se baat karni hai", "Saima"), ("naam Shamim hai", "Shamim")):
        assert name not in red(t), t
    assert "عمران" not in red("میرا نام عمران ہے")


def test_address_numbers_and_sector():
    out = red("Johar Town block F, ghar 77, gali 4, aur doosra F-10 markaz")
    assert "ghar 77" not in out and "gali 4" not in out and "F-10" not in out
    assert "Johar Town" in out and "block F" in out


def test_prices_and_business_facts_untouched():
    t = "Ji, half karahi 1400 aur do naan 80, total 1480 rupay. Dr Imran ki fee 1500 hai, 1122 par call karein."
    out = red(t)
    for s in ("1400", "1480", "1500", "1122", "karahi"):
        assert s in out


def test_same_value_same_replacement():
    a = red("number 0321-4567890 hai")
    b = red("dobara: 0321-4567890")
    assert re.search(r"03\d\d-\d{7}", a).group(0) == re.search(r"03\d\d-\d{7}", b).group(0)
