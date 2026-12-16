# Indonesia Business Tools — MCP Server

**Listing tagline:** Indonesian invoicing & validation utilities for AI agents — terbilang, rupiah, PPN, phone, NIK/NPWP format checks, working days. Deterministic, private, no external APIs.

AI agents working with Indonesian businesses keep getting the local details wrong: amounts in words on invoices (*terbilang*), `Rp1.234.567,50` formatting, PPN (VAT) splits, `08xx` → `+62` phone numbers, and whether an ID number is even well-formed. This MCP server does those eight jobs exactly, every time, with plain arithmetic — no LLM guessing, no third-party API, no data stored.

## Tools

| Tool | What it does | Example |
|---|---|---|
| `terbilang` | Number → Indonesian words | `2500000` → "dua juta lima ratus ribu" |
| `format_rupiah` | Amount → rupiah string | `1234567` → "Rp1.234.567" |
| `parse_rupiah` | Rupiah string → number | "Rp1.234.567,50" → `1234567.5` |
| `ppn_calculate` | Add PPN to a base price, or extract it from a tax-inclusive price (rate configurable, default 11%) | `1000000` add → total `Rp1.110.000` + terbilang |
| `normalize_phone_id` | Indonesian mobile → `+62…` + wa.me link | `0812-3456-7890` → `+6281234567890` |
| `validate_nik_structure` | Structural check of a 16-digit NIK (province code, birth-date segment incl. female +40 day rule, serial) | format verdict + decoded segments |
| `validate_npwp_format` | NPWP format check (legacy 15-digit & current 16-digit) | formatted NPWP |
| `working_days_id` | Count working days between dates or add N working days (Mon–Fri, caller-supplied holidays) | Fri + 1 → Mon |

## Privacy & honesty notes

- **Format checks only.** `validate_nik_structure` and `validate_npwp_format` verify that a number is *well-formed*. They never consult any database and cannot confirm that a person exists or a number was issued. A NIK's century cannot be determined from the number alone, and the tool says so.
- **Nothing is stored or logged.** Inputs are processed in memory. The server makes zero network calls.
- **PPN rate is configurable** because the applicable rate depends on the transaction; the default (11%) is the effective rate most Indonesian invoices use. This tool does arithmetic, not tax advice.
- Working days are Mon–Fri; pass `holidays[]` with Indonesian public-holiday dates for exact results.

## Run locally

```bash
python3 server.py   # MCP over stdio, Python 3.10+, zero dependencies
python3 -m unittest discover -s tests -v
```

## Pricing (marketplace)

- **Free tier** — try all tools with a monthly quota.
- **Pro $5/month** — higher quota for production agents.
- **Pay-per-call (x402)** — $0.01–0.02 USDC per tool call on Base, no signup for agents.

## License

MIT. Built fresh for this listing; no third-party code or data.
