#!/usr/bin/env python3
"""
Detect the adopter's working region from the Mac's timezone, for the setup
wizard's confirm step. Prints JSON; never writes anything.

Detection reads /etc/localtime (the symlink the Mac's timezone setting writes)
and maps the zone onto a region key from holiday_sync.py's registry. The
wizard shows the result and the adopter confirms or overrides, because the
laptop is a guess, not a fact: someone can be based in Brisbane and working
Sydney hours, or be travelling. The confirmed region then drives the holiday
list, and it never follows travel afterwards.

Usage
-----
    python3 detect_region.py
"""

import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from holiday_sync import REGIONS  # noqa: E402

# Mac timezone -> region key. The keys are the ones holiday_sync.py knows how
# to match against COMET; add both sides together or detection will report a
# region the sync cannot use.
TIMEZONE_TO_REGION = {
    "Australia/Sydney": "NSW",
    "Australia/ACT": "NSW",
    "Australia/Canberra": "NSW",
    "Australia/Melbourne": "VIC",
    "Australia/Brisbane": "QLD",
    "Australia/Perth": "WA",
    "Australia/Adelaide": "SA",
    "Australia/Hobart": "TAS",
    "Australia/Darwin": "NT",
    "Australia/LHI": "NSW",
    "Australia/Lord_Howe": "NSW",
    "Pacific/Auckland": "NZ",
    "Asia/Manila": "Philippines",
    "Asia/Singapore": "Singapore",
    "Asia/Jakarta": "Indonesia",
    "Asia/Kuala_Lumpur": "Malaysia",
    "Asia/Bangkok": "Thailand",
    "Asia/Ho_Chi_Minh": "Vietnam",
    "Asia/Taipei": "Taiwan",
    "Asia/Tokyo": "Japan",
    "Asia/Seoul": "South Korea",
    "Asia/Kolkata": "India",
    "America/New_York": "United States",
    "America/Chicago": "United States",
    "America/Denver": "United States",
    "America/Phoenix": "United States",
    "America/Los_Angeles": "United States",
    "America/Toronto": "Canada",
    "America/Vancouver": "Canada",
    "America/Mexico_City": "Mexico",
    "America/Sao_Paulo": "Brazil",
    "America/Argentina/Buenos_Aires": "Argentina",
    "America/Bogota": "Colombia",
    "America/Santiago": "Chile",
    "Europe/London": "United Kingdom",
    "Europe/Dublin": "Ireland",
    "Europe/Paris": "France",
    "Europe/Berlin": "Germany",
    "Europe/Amsterdam": "Netherlands",
    "Europe/Madrid": "Spain",
    "Europe/Lisbon": "Portugal",
    "Europe/Rome": "Italy",
    "Europe/Warsaw": "Poland",
    "Europe/Stockholm": "Sweden",
    "Europe/Copenhagen": "Denmark",
    "Europe/Oslo": "Norway",
    "Europe/Helsinki": "Finland",
    "Europe/Belgrade": "Serbia",
    "Asia/Jerusalem": "Israel",
    "Europe/Istanbul": "Turkey",
    "Africa/Johannesburg": "South Africa",
    "Asia/Dubai": "UAE",
}


def current_timezone():
    try:
        link = os.path.realpath("/etc/localtime")
        m = re.search(r"zoneinfo/(.+)$", link)
        if m:
            return m.group(1)
    except OSError:
        pass
    try:
        out = subprocess.run(
            ["/usr/sbin/systemsetup", "-gettimezone"],
            capture_output=True, text=True,
        ).stdout
        m = re.search(r":\s*(\S+)", out)
        if m:
            return m.group(1)
    except OSError:
        pass
    return None


def main():
    tz = current_timezone()
    region = TIMEZONE_TO_REGION.get(tz) if tz else None
    if region and region not in REGIONS:
        region = None
    print(json.dumps({
        "timezone": tz,
        "region": region,
        "known_regions": sorted(REGIONS),
        "detected": region is not None,
    }, indent=2))


if __name__ == "__main__":
    main()
