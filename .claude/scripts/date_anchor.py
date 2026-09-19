#!/usr/bin/env python3
"""
Date anchor script - prints key dates for Claude to reference.
Eliminates weekday arithmetic errors by giving Claude the facts up front.
"""

from datetime import date, timedelta
import calendar

def main():
    today = date.today()
    yesterday = today - timedelta(days=1)

    # This week's bounds
    weekday = today.weekday()  # 0=Mon, 6=Sun
    this_monday = today - timedelta(days=weekday)
    this_friday = this_monday + timedelta(days=4)

    # Next week
    next_monday = this_monday + timedelta(days=7)
    next_tuesday = next_monday + timedelta(days=1)

    # First Friday after month end
    year, month = today.year, today.month
    next_month = month + 1 if month < 12 else 1
    next_year = year if month < 12 else year + 1
    first_of_next = date(next_year, next_month, 1)

    # Find first Friday
    days_until_friday = (4 - first_of_next.weekday()) % 7
    first_friday = first_of_next + timedelta(days=days_until_friday)

    print("📅 DATE ANCHOR")
    print(f"Today: {today.strftime('%A %d %B %Y')} ({today.isoformat()})")
    print(f"Yesterday: {yesterday.strftime('%A %d %B %Y')} ({yesterday.isoformat()})")
    print(f"This week: {this_monday.strftime('%A %d %b')} to {this_friday.strftime('%A %d %b %Y')}")
    print(f"Next Monday: {next_monday.strftime('%A %d %B %Y')}")
    print(f"Next Tuesday: {next_tuesday.strftime('%A %d %B %Y')}")
    print(f"First Friday after month end: {first_friday.strftime('%A %d %B %Y')}")

if __name__ == "__main__":
    main()
