import re

QUICK_PATTERN = re.compile(
    r"^\s*([+-]?)\s*(\d+(?:[.,]\d+)?)\s*(rb|ribu|k|jt|juta)?\s*(.*)$",
    re.IGNORECASE,
)


def rupiah(value) -> str:
    value = int(round(value))
    sign = "-" if value < 0 else ""
    value = abs(value)
    s = f"{value:,}".replace(",", ".")
    return f"{sign}Rp{s}"


def parse_quick_entry(text: str):
    """Parse teks satset seperti '-15rb kopi', '+2jt gaji', '50000 makan'.
    Return (type, amount, description) atau None kalau bukan format transaksi cepat.
    """
    text = text.strip()
    if not text or not re.match(r"^[+\-\d]", text):
        return None
    m = QUICK_PATTERN.match(text)
    if not m:
        return None
    sign, number, suffix, desc = m.groups()
    number = number.replace(",", ".")
    try:
        amount = float(number)
    except ValueError:
        return None
    suffix = (suffix or "").lower()
    if suffix in ("rb", "ribu", "k"):
        amount *= 1_000
    elif suffix in ("jt", "juta"):
        amount *= 1_000_000
    trx_type = "income" if sign == "+" else "expense"
    desc = desc.strip() or "-"
    return trx_type, amount, desc
