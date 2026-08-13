#!/usr/bin/env python3
"""
Extract a structured device registry from the SENECA General Catalog PDF.

Source : docs/cg_2410_en_ps.pdf  (SENECA General Catalog "AUTOMATION INTERFACES")
Output : docs/device_registry.json

The catalog's "ALPHABETICAL INDEX" (near the end of the PDF) lists every product
as a triple:  <MODEL CODE> / <short description> / <catalog page number>.
This script parses that index, drops pure accessories/software, classifies the
remaining products into engine "archetypes", and writes a JSON registry that the
simulator uses as LAYER 1 ("all devices at catalog level").

IMPORTANT: the general catalog only provides headline specs (channels, signal
types, protocols, supply). It does NOT contain per-device Modbus register maps.
Accurate register maps must be filled per device from that device's user manual,
and each profile carries a `verified` flag (see docs/BUILD_SPEC.md, section on
the two-layer strategy).

Dependencies: pymupdf  (pip install pymupdf)
Usage       : python scripts/extract_catalog.py
"""
from __future__ import annotations
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "docs" / "cg_2410_en_ps.pdf"
OUT = ROOT / "docs" / "device_registry.json"

CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-\.\+ /]{1,28}$")
PAGE_RE = re.compile(r"^\d{1,3}(\.\d{1,3})*$")

ACCESSORY_PREFIXES = ("CS-", "CE-", "CU-", "A-", "BATT", "BOX", "ALIM", "ANTENNA", "DR-")
ACCESSORY_WORDS = (
    "cable", "antenna", "battery", "connector", "adapter", "clip", "box",
    "bracket", "power supply", "spare", "software", "kit", "renewal", "app",
    "mounting", "din rail",
)


def extract_index_text() -> list[str]:
    import pymupdf  # imported lazily so the module docstring/usage still works
    doc = pymupdf.open(PDF)
    pages = [doc[i].get_text() for i in range(doc.page_count)]
    full = "\n".join(pages)
    # The index section repeats the header "ALPHABETICAL INDEX"; take everything
    # from the first index page onward.
    idx = full.find("ALPHABETICAL INDEX")
    region = full[idx:] if idx != -1 else full
    out = []
    for line in region.splitlines():
        s = line.strip()
        if not s:
            continue
        if s in ("ALPHABETICAL INDEX", "SENECAI General Catalog"):
            continue
        if s.startswith("====="):
            continue
        if re.fullmatch(r"\d{1,3}", s) and int(s) >= 260:  # bare catalog-page header
            continue
        out.append(s)
    return out


def parse_entries(lines: list[str]) -> list[dict]:
    entries, i = [], 0
    while i < len(lines):
        s = lines[i]
        if len(s) == 1 and s.isalpha():  # single-letter section header (A, B, C ...)
            i += 1
            continue
        if CODE_RE.match(s) and not s[0].islower():
            code = s
            desc = lines[i + 1] if i + 1 < len(lines) else ""
            page = lines[i + 2] if i + 2 < len(lines) else ""
            if PAGE_RE.match(page):
                entries.append({"code": code, "desc": desc, "page": page})
                i += 3
                continue
        i += 1
    return entries


def is_accessory(code: str, d: str) -> bool:
    return code.startswith(ACCESSORY_PREFIXES) or any(w in d for w in ACCESSORY_WORDS)


def classify(code: str, desc: str) -> tuple[str, list[str]]:
    """Return (archetype, protocols) inferred from the catalog description."""
    d = desc.lower()
    protocols = []
    for token, name in (
        ("modbus tcp", "modbus_tcp"), ("modbus rtu", "modbus_rtu"),
        ("modbus", "modbus_rtu"), ("profinet", "profinet"),
        ("ethernet/ip", "ethernet_ip"), ("opc ua", "opcua"),
        ("iec 61850", "iec61850"), ("m-bus", "mbus"),
        ("mqtt", "mqtt"), ("4-20", "analog"), ("0-10", "analog"),
    ):
        if token in d and name not in protocols:
            protocols.append(name)

    def a(name):
        return name, protocols

    if is_accessory(code, d):
        return a("accessory")
    if "rogowski" in d or "transducer" in d or code.startswith(("T201", "RC150", "RC190", "RC-", "TA")):
        return a("current_transducer")
    if "network analy" in d or "energy" in d or "totalizer" in d or code.startswith(("S203", "S204", "S500", "S604", "R203")):
        return a("energy_meter")
    if "isolat" in d or "converter" in d or "conditioner" in d or "divider" in d or "threshold" in d or code.startswith(("K1", "Z109", "T12")):
        return a("converter")
    if "gateway" in d or code.startswith(("Z-KEY", "Z-PASS", "R-KEY", "R-PASS", "Z-LINK")):
        return a("gateway")
    if "datalogger" in d or "logger" in d or "gprs" in d or "alarm unit" in d or "cloud" in d or code.startswith(("Z-LOGGER", "Z-GPRS", "MYALARM", "MY3", "B-ALARM")):
        return a("datalogger_iiot")
    if "radio" in d or code.startswith(("RM169", "Z-AIR", "RTURADIO")):
        return a("radiomodem")
    if "rtu" in d or "controller" in d or "cpu" in d or "iec 61131" in d or code.startswith(("Z-TWS", "S6001")):
        return a("rtu_cpu")
    if "rtd" in d or "pt100" in d or "pt1000" in d or "thermocouple" in d or "tc/" in d or code.startswith(("Z-4TC", "Z-8TC")):
        return a("temperature")
    if "relay" in d or ("digital" in d and "analog" not in d) or code.startswith(("ZC-", "R-16DI", "R-32DI", "Z-8R")):
        return a("digital_io")
    if "analog" in d or "i/o" in d or "input/output" in d or code.startswith(("Z-8AI", "Z-4AI", "ZE-", "R-8AI", "R-4AO", "R-4RTD")):
        return a("analog_io")
    if "display" in d or "indicator" in d or "panel" in d or "batch" in d or code.startswith(("S3", "S7", "TPM")):
        return a("panel_instrument")
    return a("unclassified")


def main() -> None:
    lines = extract_index_text()
    entries = parse_entries(lines)
    devices, counts = [], Counter()
    for e in entries:
        arch, protocols = classify(e["code"], e["desc"])
        counts[arch] += 1
        if arch == "accessory":
            continue
        devices.append({
            "model": e["code"],
            "description": e["desc"],
            "catalog_page": e["page"],
            "archetype": arch,
            "protocols": protocols,
            "verified": False,  # headline specs only; register map pending manual
        })

    by_arch = defaultdict(int)
    for d in devices:
        by_arch[d["archetype"]] += 1

    registry = {
        "source": "docs/cg_2410_en_ps.pdf (SENECA General Catalog)",
        "note": (
            "LAYER 1 registry auto-extracted from the catalog alphabetical index. "
            "Headline specs only; per-device Modbus register maps must be filled "
            "from individual manuals. All entries verified=false until confirmed."
        ),
        "total_index_entries": len(entries),
        "total_devices": len(devices),
        "by_archetype": dict(sorted(by_arch.items(), key=lambda x: -x[1])),
        "devices": sorted(devices, key=lambda x: (x["archetype"], x["model"])),
    }
    OUT.write_text(json.dumps(registry, indent=2, ensure_ascii=False))
    print(f"index entries : {len(entries)}")
    print(f"devices kept  : {len(devices)}  (accessories dropped: {counts['accessory']})")
    print("by archetype  :")
    for k, v in registry["by_archetype"].items():
        print(f"  {v:4d}  {k}")
    print(f"written -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
