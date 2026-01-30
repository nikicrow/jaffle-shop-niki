"""
Validate generated customer data against plan specifications.
"""

import csv
from datetime import date
from pathlib import Path
from collections import Counter

SEEDS_DIR = Path(__file__).parent.parent / "seeds"
RAW_CUSTOMERS_PATH = SEEDS_DIR / "raw_customers.csv"
SANDWICH_CUSTOMERS_PATH = SEEDS_DIR / "raw_sandwich_customers.csv"

REFERENCE_DATE = date(2024, 1, 1)

def validate_raw_customers():
    print("=" * 60)
    print("VALIDATING raw_customers.csv")
    print("=" * 60)

    issues = []

    with open(RAW_CUSTOMERS_PATH, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # Check record count
    print(f"\n[1] Record count: {len(rows)}")
    if len(rows) != 935:
        issues.append(f"Expected 935 records, got {len(rows)}")

    # Check schema
    expected_cols = {"id", "name", "email", "dob"}
    actual_cols = set(rows[0].keys()) if rows else set()
    print(f"[2] Schema: {actual_cols}")
    if actual_cols != expected_cols:
        issues.append(f"Schema mismatch: expected {expected_cols}, got {actual_cols}")

    # Check missing emails
    missing_emails = sum(1 for r in rows if not r.get("email", "").strip())
    missing_pct = missing_emails / len(rows) * 100
    print(f"[3] Missing emails: {missing_emails} ({missing_pct:.1f}%)")
    if not (8 <= missing_pct <= 12):
        issues.append(f"Missing emails should be ~10%, got {missing_pct:.1f}%")

    # Check DOB ages
    age_issues = []
    ages = []
    for r in rows:
        try:
            dob = date.fromisoformat(r["dob"])
            age = (REFERENCE_DATE - dob).days // 365
            ages.append(age)
            if age < 18 or age > 80:
                age_issues.append(f"Row {r['id']}: age {age} out of range")
        except:
            age_issues.append(f"Row {r['id']}: invalid DOB format")

    print(f"[4] DOB age range: min={min(ages)}, max={max(ages)}")
    if age_issues:
        issues.extend(age_issues[:5])
        if len(age_issues) > 5:
            issues.append(f"  ... and {len(age_issues) - 5} more age issues")

    # Check for UUID format
    uuid_count = sum(1 for r in rows if "-" in r["id"] and len(r["id"]) == 36)
    print(f"[5] UUID format IDs: {uuid_count}/{len(rows)}")
    if uuid_count != len(rows):
        issues.append(f"Not all IDs are UUIDs: {uuid_count}/{len(rows)}")

    # Sample some data
    print("\n[Sample records]")
    for r in rows[:5]:
        print(f"  {r['name'][:25]:<25} | {r['email'][:30]:<30} | {r['dob']}")

    return issues


def validate_sandwich_customers():
    print("\n" + "=" * 60)
    print("VALIDATING raw_sandwich_customers.csv")
    print("=" * 60)

    issues = []

    with open(SANDWICH_CUSTOMERS_PATH, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # Check record count (should be 780-875)
    print(f"\n[1] Record count: {len(rows)}")
    if not (780 <= len(rows) <= 875):
        issues.append(f"Expected 780-875 records, got {len(rows)}")

    # Check schema
    expected_cols = {"id", "full_name", "email", "date_of_birth"}
    actual_cols = set(rows[0].keys()) if rows else set()
    print(f"[2] Schema: {actual_cols}")
    if actual_cols != expected_cols:
        issues.append(f"Schema mismatch: expected {expected_cols}, got {actual_cols}")

    # Check IDs are numeric
    non_numeric = [r["id"] for r in rows if not r["id"].isdigit()]
    print(f"[3] Non-numeric IDs: {len(non_numeric)}")
    if non_numeric:
        issues.append(f"Found {len(non_numeric)} non-numeric IDs")

    # Check name format (LASTNAME, FIRSTNAME or empty)
    name_format_issues = []
    empty_names = 0
    for r in rows:
        name = r.get("full_name", "").strip()
        if not name:
            empty_names += 1
            continue
        # Should be uppercase and contain comma
        if "," not in name:
            name_format_issues.append(f"ID {r['id']}: no comma in '{name}'")
        elif name != name.upper():
            name_format_issues.append(f"ID {r['id']}: not uppercase '{name}'")

    missing_name_pct = empty_names / len(rows) * 100
    print(f"[4] Missing names: {empty_names} ({missing_name_pct:.1f}%)")
    print(f"[5] Name format issues: {len(name_format_issues)}")
    if name_format_issues:
        issues.extend(name_format_issues[:5])

    # Check missing emails
    missing_emails = sum(1 for r in rows if not r.get("email", "").strip())
    missing_email_pct = missing_emails / len(rows) * 100
    print(f"[6] Missing emails: {missing_emails} ({missing_email_pct:.1f}%)")

    # Check DOB format
    dob_issues = []
    for r in rows:
        try:
            date.fromisoformat(r["date_of_birth"])
        except:
            dob_issues.append(f"ID {r['id']}: invalid date '{r['date_of_birth']}'")

    print(f"[7] DOB format issues: {len(dob_issues)}")
    if dob_issues:
        issues.extend(dob_issues[:5])

    # Sample some data
    print("\n[Sample records]")
    for r in rows[:10]:
        name_display = r['full_name'][:25] if r['full_name'] else "(empty)"
        email_display = r['email'][:30] if r['email'] else "(empty)"
        print(f"  {r['id']:<5} | {name_display:<25} | {email_display:<30} | {r['date_of_birth']}")

    # Look for potential oddities
    print("\n[Checking for oddities...]")

    # Names with weird characters or patterns
    weird_names = []
    for r in rows:
        name = r.get("full_name", "")
        if name:
            # Check for double commas, leading/trailing spaces (not internal space after comma)
            if ",," in name:
                weird_names.append(f"ID {r['id']}: double comma '{name}'")
            parts = name.split(", ")  # Expect "LASTNAME, FIRSTNAME" format with space
            if len(parts) != 2 and "," in name:
                # Try splitting on just comma
                alt_parts = name.split(",")
                if len(alt_parts) == 2:
                    last, first = alt_parts
                    # Leading/trailing whitespace is an issue, but single space after comma is fine
                    if last != last.strip():
                        weird_names.append(f"ID {r['id']}: leading/trailing whitespace in lastname '{name}'")

    if weird_names:
        print(f"  Found {len(weird_names)} names with formatting oddities:")
        for w in weird_names[:10]:
            print(f"    {w}")
        issues.extend(weird_names[:5])
    else:
        print("  No obvious formatting oddities found")

    return issues


def main():
    all_issues = []

    issues1 = validate_raw_customers()
    all_issues.extend(issues1)

    issues2 = validate_sandwich_customers()
    all_issues.extend(issues2)

    print("\n" + "=" * 60)
    print("VALIDATION SUMMARY")
    print("=" * 60)

    if all_issues:
        print(f"\nFound {len(all_issues)} issues:")
        for issue in all_issues:
            print(f"  - {issue}")
    else:
        print("\nAll validations passed!")

    return len(all_issues)


if __name__ == "__main__":
    exit(main())
