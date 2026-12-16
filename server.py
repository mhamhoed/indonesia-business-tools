#!/usr/bin/env python3
"""Indonesia Business Tools — MCP server (stdio, JSON-RPC 2.0).

Zero dependencies (Python 3.10+ stdlib only), zero external API calls,
zero data storage. Every tool is a deterministic local computation:

  - terbilang            number -> Indonesian words (for invoices/receipts)
  - format_rupiah        1234567.5 -> "Rp1.234.568" / "Rp1.234.567,50"
  - parse_rupiah         "Rp1.234.567,50" -> 1234567.5
  - ppn_calculate        add/remove Indonesian VAT (PPN), rate configurable
  - normalize_phone_id   08xx / 628xx / +62 8xx -> +628xx (E.164-ish)
  - validate_nik         STRUCTURAL check of a 16-digit NIK only.
                         Never looks anyone up; decodes the birth-date
                         segment that is printed inside the number itself.
  - validate_npwp_format 15/16-digit NPWP format check (structure only)
  - working_days         count / add Indonesian working days (Mon-Fri,
                         caller may pass extra holiday dates)

Privacy note: inputs are processed in memory and never logged or stored.
Do not send real personal identifiers to any third-party tool unless you
have a lawful basis; the validators work on format, not identity.
"""
import json
import re
import sys
from datetime import date, timedelta

SERVER_NAME = "indonesia-business-tools"
SERVER_VERSION = "1.0.0"
PROTOCOL_VERSION = "2024-11-05"

# ---------------------------------------------------------------- terbilang
_UNITS = ["", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh",
          "delapan", "sembilan", "sepuluh", "sebelas"]
_SCALES = ["", "ribu", "juta", "miliar", "triliun", "kuadriliun"]


def _below_1000(n: int) -> str:
    parts = []
    hundreds, rest = divmod(n, 100)
    if hundreds == 1:
        parts.append("seratus")
    elif hundreds:
        parts.append(f"{_UNITS[hundreds]} ratus")
    if rest:
        if rest < 12:
            parts.append(_UNITS[rest])
        elif rest < 20:
            parts.append(f"{_UNITS[rest - 10]} belas")
        else:
            tens, unit = divmod(rest, 10)
            word = f"{_UNITS[tens]} puluh"
            if unit:
                word += f" {_UNITS[unit]}"
            parts.append(word)
    return " ".join(parts)


def terbilang(number) -> str:
    """Indonesian words for an integer (or a decimal with ,-sen part)."""
    if isinstance(number, bool) or not isinstance(number, (int, float)):
        raise ValueError("number must be a number")
    if abs(number) >= 10 ** 18:
        raise ValueError("number too large (max < 10^18)")
    negative = number < 0
    number = abs(number)
    whole = int(number)
    cents = round((number - whole) * 100)
    if cents == 100:
        whole += 1
        cents = 0
    if whole == 0:
        words = "nol"
    else:
        groups = []
        n, scale = whole, 0
        while n:
            n, group = divmod(n, 1000)
            if group:
                if group == 1 and scale == 1:
                    groups.append("seribu")
                else:
                    chunk = _below_1000(group)
                    if _SCALES[scale]:
                        chunk += f" {_SCALES[scale]}"
                    groups.append(chunk)
            scale += 1
        words = " ".join(reversed(groups))
    if cents:
        words += f" koma {_below_1000(cents)}"
    return ("minus " if negative else "") + words


# ------------------------------------------------------------------- rupiah
def format_rupiah(amount, decimals: int = 0) -> str:
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("amount must be a number")
    if decimals not in (0, 2):
        raise ValueError("decimals must be 0 or 2")
    negative = amount < 0
    text = f"{abs(amount):,.{decimals}f}"          # 1,234,567.50 (en-US)
    int_part, _, frac = text.partition(".")
    int_part = int_part.replace(",", ".")           # -> 1.234.567
    out = f"Rp{int_part}"
    if decimals:
        out += f",{frac}"
    return ("-" if negative else "") + out


_RUPIAH_RE = re.compile(
    r"^\s*(-)?\s*(?:rp\.?|idr)?\s*([0-9][0-9.\s]*?)(?:,([0-9]{1,2}))?\s*$",
    re.IGNORECASE)


def parse_rupiah(text: str) -> float:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    m = _RUPIAH_RE.match(text)
    if not m:
        raise ValueError(f"cannot parse rupiah amount: {text!r}")
    sign, int_part, frac = m.groups()
    digits = re.sub(r"[.\s]", "", int_part)
    value = int(digits) + (int(frac.ljust(2, "0")) / 100 if frac else 0)
    return -value if sign else float(value)


# ---------------------------------------------------------------------- ppn
def ppn_calculate(amount, mode: str = "add", rate_percent: float = 11.0) -> dict:
    """Add PPN to a base price, or extract it from a tax-inclusive price.

    Default rate 11% is the effective rate most Indonesian goods/services
    are invoiced at; pass rate_percent=12 (or any rate) if your transaction
    uses a different statutory rate. This tool does arithmetic, not tax advice.
    """
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("amount must be a number")
    if not (0 <= rate_percent <= 100):
        raise ValueError("rate_percent must be between 0 and 100")
    rate = rate_percent / 100
    if mode == "add":
        base, tax = float(amount), amount * rate
        total = base + tax
    elif mode == "extract":
        total = float(amount)
        base = total / (1 + rate)
        tax = total - base
    else:
        raise ValueError("mode must be 'add' or 'extract'")
    return {
        "base_amount": round(base, 2),
        "ppn_amount": round(tax, 2),
        "total_amount": round(total, 2),
        "rate_percent": rate_percent,
        "mode": mode,
        "total_formatted": format_rupiah(round(total)),
        "total_terbilang": terbilang(round(total)) + " rupiah",
    }


# -------------------------------------------------------------------- phone
def normalize_phone_id(phone: str) -> dict:
    if not isinstance(phone, str):
        raise ValueError("phone must be a string")
    digits = re.sub(r"[^0-9+]", "", phone.strip())
    if digits.startswith("+62"):
        national = digits[3:]
    elif digits.startswith("62"):
        national = digits[2:]
    elif digits.startswith("0"):
        national = digits[1:]
    else:
        raise ValueError("not an Indonesian number (expected 08…, 628… or +628…)")
    if not re.fullmatch(r"8[0-9]{7,11}", national):
        raise ValueError("not a valid Indonesian mobile number length/prefix")
    return {
        "e164": f"+62{national}",
        "national": f"0{national}",
        "whatsapp_link": f"https://wa.me/62{national}",
        "is_mobile": True,
    }


# ---------------------------------------------------------------------- nik
# First two NIK digits = province code (Kemendagri). Structure check only.
_PROVINCE_CODES = {
    "11", "12", "13", "14", "15", "16", "17", "18", "19", "21", "31", "32",
    "33", "34", "35", "36", "51", "52", "53", "61", "62", "63", "64", "65",
    "71", "72", "73", "74", "75", "76", "81", "82", "91", "92", "93", "94",
    "95", "96",
}


def validate_nik(nik: str) -> dict:
    """Structural validation only — this does NOT verify that a person
    exists or that the NIK was issued. No database is consulted."""
    if not isinstance(nik, str):
        raise ValueError("nik must be a string")
    digits = re.sub(r"[\s-]", "", nik.strip())
    problems = []
    if not re.fullmatch(r"[0-9]{16}", digits):
        return {"valid_structure": False,
                "problems": ["NIK must be exactly 16 digits"],
                "note": "Structure check only; not an identity lookup."}
    province, regency, district = digits[0:2], digits[2:4], digits[4:6]
    day, month, year2 = int(digits[6:8]), int(digits[8:10]), int(digits[10:12])
    serial = digits[12:16]
    if province not in _PROVINCE_CODES:
        problems.append(f"unknown province code {province}")
    if regency == "00" or district == "00":
        problems.append("regency/district code cannot be 00")
    gender = "female" if day > 40 else "male"
    real_day = day - 40 if day > 40 else day
    if not (1 <= real_day <= 31):
        problems.append("birth day segment out of range")
    if not (1 <= month <= 12):
        problems.append("birth month segment out of range")
    if serial == "0000":
        problems.append("serial segment cannot be 0000")
    # Century is ambiguous in a NIK; report both readings, guess neither.
    birth = None
    if not problems:
        birth = {"day": real_day, "month": month,
                 "year_two_digits": year2,
                 "possible_years": [1900 + year2, 2000 + year2]}
    return {
        "valid_structure": not problems,
        "problems": problems,
        "province_code": province,
        "gender_from_number": gender if not problems else None,
        "birth_date_segment": birth,
        "note": "Structure check only; not an identity lookup. "
                "Century cannot be determined from a NIK alone.",
    }


# --------------------------------------------------------------------- npwp
def validate_npwp_format(npwp: str) -> dict:
    """Format check for legacy 15-digit and current 16-digit NPWP."""
    if not isinstance(npwp, str):
        raise ValueError("npwp must be a string")
    digits = re.sub(r"[^0-9]", "", npwp)
    if len(digits) == 15:
        formatted = (f"{digits[0:2]}.{digits[2:5]}.{digits[5:8]}."
                     f"{digits[8]}-{digits[9:12]}.{digits[12:15]}")
        return {"valid_format": True, "kind": "legacy_15_digit",
                "formatted": formatted,
                "note": "Format check only; not a tax-office lookup."}
    if len(digits) == 16:
        return {"valid_format": True, "kind": "current_16_digit",
                "formatted": digits,
                "note": "Format check only; not a tax-office lookup."}
    return {"valid_format": False,
            "problems": [f"expected 15 or 16 digits, got {len(digits)}"],
            "note": "Format check only; not a tax-office lookup."}


# --------------------------------------------------------------- working days
def _parse_date(text, field):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)")


def working_days(start: str, end: str = None, add: int = None,
                 holidays: list = None) -> dict:
    """Count working days in [start, end], or add N working days to start.
    Working day = Mon-Fri excluding any dates passed in `holidays`
    (pass Indonesian public holidays for the relevant year)."""
    start_d = _parse_date(start, "start")
    holiday_set = {_parse_date(h, "holidays[]") for h in (holidays or [])}

    def is_working(d):
        return d.weekday() < 5 and d not in holiday_set

    if add is not None:
        if isinstance(add, bool) or not isinstance(add, int):
            raise ValueError("add must be an integer")
        step = 1 if add >= 0 else -1
        remaining, d = abs(add), start_d
        while remaining:
            d += timedelta(days=step)
            if is_working(d):
                remaining -= 1
        return {"start": start_d.isoformat(), "added_working_days": add,
                "result_date": d.isoformat(),
                "result_weekday": d.strftime("%A")}
    if end is None:
        raise ValueError("provide either end (count) or add (shift)")
    end_d = _parse_date(end, "end")
    if end_d < start_d:
        raise ValueError("end must not be before start")
    count, d = 0, start_d
    while d <= end_d:
        if is_working(d):
            count += 1
        d += timedelta(days=1)
    return {"start": start_d.isoformat(), "end": end_d.isoformat(),
            "working_days_inclusive": count}


# ------------------------------------------------------------------ MCP glue
TOOLS = [
    {
        "name": "terbilang",
        "description": "Convert a number to Indonesian words (terbilang), "
                       "e.g. 1500000 -> 'satu juta lima ratus ribu'. "
                       "Useful for invoices, receipts and contracts.",
        "inputSchema": {"type": "object", "properties": {
            "number": {"type": "number"}}, "required": ["number"]},
        "fn": lambda a: {"number": a["number"], "terbilang": terbilang(a["number"])},
    },
    {
        "name": "format_rupiah",
        "description": "Format an amount as Indonesian rupiah, "
                       "e.g. 1234567 -> 'Rp1.234.567'.",
        "inputSchema": {"type": "object", "properties": {
            "amount": {"type": "number"},
            "decimals": {"type": "integer", "enum": [0, 2], "default": 0}},
            "required": ["amount"]},
        "fn": lambda a: {"formatted": format_rupiah(a["amount"], a.get("decimals", 0))},
    },
    {
        "name": "parse_rupiah",
        "description": "Parse an Indonesian rupiah string like "
                       "'Rp1.234.567,50' into a number.",
        "inputSchema": {"type": "object", "properties": {
            "text": {"type": "string"}}, "required": ["text"]},
        "fn": lambda a: {"value": parse_rupiah(a["text"])},
    },
    {
        "name": "ppn_calculate",
        "description": "Indonesian VAT (PPN) calculator: mode 'add' adds tax "
                       "to a base price, mode 'extract' splits a "
                       "tax-inclusive price. Rate configurable (default 11%).",
        "inputSchema": {"type": "object", "properties": {
            "amount": {"type": "number"},
            "mode": {"type": "string", "enum": ["add", "extract"], "default": "add"},
            "rate_percent": {"type": "number", "default": 11}},
            "required": ["amount"]},
        "fn": lambda a: ppn_calculate(a["amount"], a.get("mode", "add"),
                                      a.get("rate_percent", 11.0)),
    },
    {
        "name": "normalize_phone_id",
        "description": "Normalize an Indonesian mobile number to +62 format "
                       "and build its wa.me link.",
        "inputSchema": {"type": "object", "properties": {
            "phone": {"type": "string"}}, "required": ["phone"]},
        "fn": lambda a: normalize_phone_id(a["phone"]),
    },
    {
        "name": "validate_nik_structure",
        "description": "Structural check of a 16-digit Indonesian NIK "
                       "(province code, birth-date segment, serial). "
                       "Format only — never an identity lookup.",
        "inputSchema": {"type": "object", "properties": {
            "nik": {"type": "string"}}, "required": ["nik"]},
        "fn": lambda a: validate_nik(a["nik"]),
    },
    {
        "name": "validate_npwp_format",
        "description": "Format check for Indonesian NPWP tax numbers "
                       "(legacy 15-digit and current 16-digit). Format only.",
        "inputSchema": {"type": "object", "properties": {
            "npwp": {"type": "string"}}, "required": ["npwp"]},
        "fn": lambda a: validate_npwp_format(a["npwp"]),
    },
    {
        "name": "working_days_id",
        "description": "Count Indonesian working days between two dates, or "
                       "add N working days to a date. Mon-Fri; pass "
                       "holidays[] (YYYY-MM-DD) for public holidays.",
        "inputSchema": {"type": "object", "properties": {
            "start": {"type": "string", "format": "date"},
            "end": {"type": "string", "format": "date"},
            "add": {"type": "integer"},
            "holidays": {"type": "array", "items": {"type": "string"}}},
            "required": ["start"]},
        "fn": lambda a: working_days(a["start"], a.get("end"), a.get("add"),
                                     a.get("holidays")),
    },
]
_TOOLS_BY_NAME = {t["name"]: t for t in TOOLS}


def handle(request: dict):
    method = request.get("method", "")
    req_id = request.get("id")
    params = request.get("params") or {}
    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [{k: t[k] for k in ("name", "description", "inputSchema")}
                            for t in TOOLS]}
    elif method == "tools/call":
        tool = _TOOLS_BY_NAME.get(params.get("name"))
        if tool is None:
            return {"jsonrpc": "2.0", "id": req_id,
                    "error": {"code": -32602,
                              "message": f"unknown tool: {params.get('name')}"}}
        try:
            output = tool["fn"](params.get("arguments") or {})
            result = {"content": [{"type": "text",
                                   "text": json.dumps(output, ensure_ascii=False)}],
                      "structuredContent": output, "isError": False}
        except (ValueError, KeyError, TypeError) as exc:
            result = {"content": [{"type": "text", "text": f"Error: {exc}"}],
                      "isError": True}
    elif method.startswith("notifications/"):
        return None
    else:
        if req_id is None:
            return None
        return {"jsonrpc": "2.0", "id": req_id,
                "error": {"code": -32601, "message": f"method not found: {method}"}}
    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
