"""
clean_markdown.py — Huawei slide deck markdown cleaner

Converts raw PDF-extracted Huawei training slide markdown into
clean, properly structured markdown with ## headings per topic.

HOW TO RUN (from inside the netmind folder):
  python scripts/clean_markdown.py

OUTPUT:
  docs/markdown/huawei/converted_document_clean.md
"""

import re
from pathlib import Path


INPUT_FILE  = Path("docs/markdown/huawei/converted_document.md")
OUTPUT_FILE = Path("docs/markdown/huawei/converted_document_clean.md")


# ── Noise removal patterns ────────────────────────────────────

PAGE_FOOTER = re.compile(r"^\d{1,3}\s+Huawei\s+Confidential\s*$", re.IGNORECASE)
PIPE_TABLE  = re.compile(r"^\s*\|")
DOTS_LINE   = re.compile(r"^[\.…\s]+$")
NUM_ONLY    = re.compile(r"^\d+$")

# Standalone hardware labels that leaked from topology images
HW_LABEL = re.compile(
    r"^(MPU|SFU|LPU|CMU|PFE|NP|ASIC|CPU)[\d\s]*(Standby|Active|MPU|SFU|LPU|CMU)?[\d\s]*$",
    re.IGNORECASE,
)


# ── Heading detection ─────────────────────────────────────────

def has_merged_words(text: str) -> bool:
    """
    Check for merged words — but exclude uppercase acronyms like OSPF, BGP.
    Merged words look like: 3+ lowercase letters concatenated with no space.
    e.g. "thearchitecture" is merged, but "OSPF Basics" is not.
    """
    # Remove all uppercase sequences (acronyms) before checking
    without_acronyms = re.sub(r"[A-Z]{2,}", "", text)
    # Now check if remaining lowercase runs are suspiciously long
    return bool(re.search(r"[a-z]{6,}", without_acronyms.replace(" ", "")))


def is_slide_title(line: str, prev_blank: bool) -> bool:
    s = line.strip()

    if not prev_blank:            return False
    if not s:                     return False
    if len(s) < 3 or len(s) > 80: return False
    if not s[0].isupper() and not re.match(r"^[A-Z]{2,}", s): return False
    if HW_LABEL.match(s):         return False
    if DOTS_LINE.match(s):        return False
    if NUM_ONLY.match(s):         return False

    # Not a bullet or special char line
    if re.match(r"^[\⚫•◆▪\|\-\*\[\(>]", s):
        return False

    # Not a sentence (sentences have comma/semicolon mid-way and periods at end)
    if re.search(r"[,;]\s+\w", s):  return False
    if s.endswith((".", ",", ";")):  return False

    # Not body text with merged words
    if has_merged_words(s):          return False

    # Must have meaningful letter content
    letters = re.findall(r"[A-Za-z]", s)
    if len(letters) / max(len(s), 1) < 0.55:
        return False

    # Word count limit (titles are short)
    words = s.split()
    if len(words) > 10:              return False

    # At least one word must be substantive (not just acronyms)
    substantive = [
        w for w in words
        if len(w) > 3 and not w.isupper() and not re.match(r"^[A-Z\d/\-]+$", w)
    ]

    # Special case: "OSPF Basics", "BGP Basics" — acronym + one real word is fine
    real_words = [w for w in words if len(w) >= 3]
    if not substantive and len(real_words) < 1:
        return False

    return True


# ── Merged word fixer ─────────────────────────────────────────

WORD_FIXES = [
    # Control/data/management planes
    (r"\b(the|a)\s*(control|data|management|monitoring|forwarding)\s*plane\b", None),  # already correct
    (r"thecontrolplane",      "the control plane"),
    (r"thedataplane",         "the data plane"),
    (r"themanagementplane",   "the management plane"),
    (r"themonitoringplane",   "the monitoring plane"),
    (r"theforwardingplane",   "the forwarding plane"),
    (r"theentiresystem",      "the entire system"),
    (r"thecontroland",        "the control and"),
    # Routing/forwarding
    (r"routingtable",         "routing table"),
    (r"forwardingentries?",   "forwarding entries"),
    (r"forwardingentry",      "forwarding entry"),
    (r"forwardinginformation","forwarding information"),
    (r"packetforwarding",     "packet forwarding"),
    (r"routecalculation",     "route calculation"),
    (r"routeimport",          "route import"),
    (r"routeselection",       "route selection"),
    # Processing
    (r"serviceprocessing",    "service processing"),
    (r"protocolprocessing",   "protocol processing"),
    (r"servicepackets?",      "service packets"),
    (r"protocolpackets?",     "protocol packets"),
    # Devices/interfaces
    (r"networkdevices?",      "network device"),
    (r"accessinterface",      "access interface"),
    (r"switchingmodule",      "switching module"),
    (r"internalconnections?", "internal connections"),
    # System
    (r"systemsecurity",       "system security"),
    (r"trafficstatistics",    "traffic statistics"),
    (r"servicemodules?",      "service module"),
    (r"communicationdata",    "communication data"),
    # Common words
    (r"eachother",            "each other"),
    (r"witheachother",        "with each other"),
    (r"withthe",              "with the"),
    (r"bythe",                "by the"),
    (r"ofthe",                "of the"),
    (r"tothe",                "to the"),
    (r"andthe",               "and the"),
    (r"inthe",                "in the"),
    (r"onthe",                "on the"),
    (r"forthe",               "for the"),
    (r"fromthe",              "from the"),
    (r"iscalled",             "is called"),
    (r"isresponsible",        "is responsible"),
    (r"isprovided",           "is provided"),
    (r"isused",               "is used"),
    (r"areused",              "are used"),
    (r"areconnected",         "are connected"),
]

COMPILED_FIXES = [
    (re.compile(p, re.IGNORECASE), r)
    for p, r in WORD_FIXES
    if r is not None
]

CAMEL_FIX = re.compile(r"([a-z])([A-Z][a-z])")


def fix_merged(text: str) -> str:
    for pattern, replacement in COMPILED_FIXES:
        text = pattern.sub(replacement, text)
    text = CAMEL_FIX.sub(r"\1 \2", text)
    text = re.sub(r"  +", " ", text)
    return text


# ── Main processing ───────────────────────────────────────────

BULLET_RE = re.compile(r"^[⚫•◆▪]\s*")


def process():
    if not INPUT_FILE.exists():
        print(f"Error: {INPUT_FILE} not found.")
        print("Put converted_document.md in docs/markdown/huawei/")
        return

    lines  = INPUT_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    output = []
    prev_blank = True
    table_buf  = []
    headings   = 0
    removed    = 0

    for line in lines:
        stripped = line.strip()

        # Remove page footers
        if PAGE_FOOTER.match(stripped):
            output.append("")
            prev_blank = True
            removed += 1
            continue

        # Collect pipe table content
        if PIPE_TABLE.match(line):
            cells = [
                c.strip() for c in stripped.split("|")
                if c.strip() and c.strip() != "---"
                and not re.match(r"^[\-\s]+$", c.strip())
                and len(c.strip()) > 1
            ]
            table_buf.extend(cells)
            continue
        else:
            if table_buf:
                unique   = list(dict.fromkeys(table_buf))
                readable = "  |  ".join(c for c in unique if c)
                if readable:
                    output.append(f"_{readable}_")
                    output.append("")
                table_buf = []

        # Remove noise
        if HW_LABEL.match(stripped) or DOTS_LINE.match(stripped) or NUM_ONLY.match(stripped):
            removed += 1
            continue

        # Empty lines
        if not stripped:
            output.append("")
            prev_blank = True
            continue

        # Detect slide title
        if is_slide_title(stripped, prev_blank):
            if output and output[-1].strip():
                output.append("")
            output.append(f"## {stripped}")
            output.append("")
            headings  += 1
            prev_blank = True
            continue

        # Regular content
        cleaned = BULLET_RE.sub("- ", line.lstrip()) if BULLET_RE.match(line.lstrip()) else line
        cleaned = fix_merged(cleaned)
        output.append(cleaned)
        prev_blank = False

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text("\n".join(output), encoding="utf-8")

    print(f"Input : {INPUT_FILE} ({len(lines):,} lines)")
    print(f"Output: {OUTPUT_FILE} ({len(output):,} lines)")
    print(f"Headings detected  : {headings}")
    print(f"Noise lines removed: {removed}")
    print(f"\nNext steps:")
    print(f"1. Copy converted_document_clean.md → converted_document.md")
    print(f"   (backup the old one first)")
    print(f"2. python scripts/rebuild_db.py")
    print(f"3. python main.py ui")


if __name__ == "__main__":
    process()
