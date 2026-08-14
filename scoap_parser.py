#!/usr/bin/env python
# VERSION: 2026-08-14 rev1 -- initial SCOAP parser + CO ranking for report_faults -all -verbose output
"""
Parses TetraMAX `report_faults -all -verbose` output to extract per-pin SCOAP
values and rank candidate nets by combinational observability (CO).

Field layout (per TetraMAX docs, confirmed against sample data):
    SCOAP=A-B-C D-E-F-G
    Combinational (A-B-C): A=CC0, B=CC1, C=CO
    Sequential   (D-E-F-G): D=CC0, E=CC1, F=propagate-to-observe, G=sensitize-to-observe
    '*' means the value exceeds the 254 saturation limit TetraMAX can track.

Usage:
    python2 scoap_parser.py report_faults.txt --threshold 255 --top 20
"""

import re
import sys
import argparse

# Matches lines like:
#   sa1   AN   U101/Y   (INVX4_LVT)   ( 1: 15/1/0, SCOAP=1/1/1 255/0/0/0 )
#   sa0   --   reset   (_PI)   ( 3: 4/0/0, SCOAP=1/1/1 0/255/0/0 )
LINE_RE = re.compile(
    r'^\s*(sa[01])\s+(\S+)\s+(\S+)\s+\(([^)]+)\)\s+'
    r'\(\s*\d+:[^,]+,\s*SCOAP='
    r'(\d+|\*)/(\d+|\*)/(\d+|\*)\s+'
    r'(\d+|\*)/(\d+|\*)/(\d+|\*)/(\d+|\*)\s*\)'
)

SATURATION_VALUE = 255  # per docs: '*' means value exceeds the 254 limit


def _num(token):
    """Convert a SCOAP field token to int, mapping '*' to the saturation value."""
    return SATURATION_VALUE if token == '*' else int(token)


def parse_scoap_report(text):
    """
    Parse report_faults -all -verbose text.

    Returns a dict keyed by pin path, since a pin's SCOAP values are identical
    across its sa0/sa1 fault entries (dedupes automatically via dict keys).
    Each value is a dict with cell_type and the seven SCOAP fields.
    """
    nets = {}
    unmatched = []

    for line in text.splitlines():
        if not line.strip():
            continue
        m = LINE_RE.match(line)
        if not m:
            unmatched.append(line)
            continue

        (fault_type, fault_class, pin_path, cell_type,
         cc0, cc1, co,
         seq_cc0, seq_cc1, seq_prop, seq_sens) = m.groups()

        nets[pin_path] = {
            'pin_path': pin_path,
            'cell_type': cell_type,
            'cc0': _num(cc0),
            'cc1': _num(cc1),
            'co': _num(co),
            'seq_cc0': _num(seq_cc0),
            'seq_cc1': _num(seq_cc1),
            'seq_prop': _num(seq_prop),
            'seq_sens': _num(seq_sens),
        }

    if unmatched:
        sys.stderr.write(
            "Warning: %d line(s) did not match the expected format and were skipped.\n"
            % len(unmatched)
        )
        for line in unmatched[:5]:
            sys.stderr.write("  skipped: %s\n" % line.strip())
        if len(unmatched) > 5:
            sys.stderr.write("  ... and %d more\n" % (len(unmatched) - 5))

    return nets


def rank_by_co(nets, threshold=None, top_n=None):
    """
    Return nets sorted by combinational CO descending.
    If threshold is given, only nets with co >= threshold are returned.
    If top_n is given, only the top_n results are returned (after filtering).
    """
    candidates = list(nets.values())
    if threshold is not None:
        candidates = [n for n in candidates if n['co'] >= threshold]

    candidates.sort(key=lambda n: n['co'], reverse=True)

    if top_n is not None:
        candidates = candidates[:top_n]

    return candidates


def print_ranking(candidates):
    header = "%-40s %-14s %5s %5s %5s" % ("PIN", "CELL", "CC0", "CC1", "CO")
    print(header)
    print("-" * len(header))
    for n in candidates:
        print("%-40s %-14s %5d %5d %5d" % (
            n['pin_path'], n['cell_type'], n['cc0'], n['cc1'], n['co']
        ))


def main():
    parser = argparse.ArgumentParser(
        description="Parse TetraMAX report_faults -all -verbose output and rank nets by SCOAP CO."
    )
    parser.add_argument('input_file', help="Path to a text file containing the report_faults output.")
    parser.add_argument('--threshold', type=int, default=None,
                         help="Only show nets with CO >= this value (e.g. 255 for saturated).")
    parser.add_argument('--top', type=int, default=None,
                         help="Only show the top N results after filtering.")
    args = parser.parse_args()

    with open(args.input_file, 'r') as f:
        text = f.read()

    nets = parse_scoap_report(text)
    sys.stderr.write("Parsed %d unique pin(s) from %s\n" % (len(nets), args.input_file))

    candidates = rank_by_co(nets, threshold=args.threshold, top_n=args.top)
    print_ranking(candidates)


if __name__ == '__main__':
    main()
