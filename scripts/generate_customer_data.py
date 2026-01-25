"""
Generate enriched customer data for entity resolution testing.
- Adds email and dob columns to raw_customers.csv
- Creates raw_sandwich_customers.csv with 30-40% overlap and realistic messiness
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)  # For reproducibility

# Paths
SEEDS_DIR = Path(__file__).parent.parent / "seeds"
RAW_CUSTOMERS_PATH = SEEDS_DIR / "raw_customers.csv"
SANDWICH_CUSTOMERS_PATH = SEEDS_DIR / "raw_sandwich_customers.csv"

# Email domains
PERSONAL_DOMAINS = ["gmail.com", "hotmail.com", "yahoo.com", "outlook.com", "icloud.com", "aol.com"]
TYPO_DOMAINS = {
    "gmail.com": ["gmial.com", "gmal.com", "gmail.co", "gmeil.com"],
    "hotmail.com": ["hotmal.com", "hotmial.com", "hotmail.co", "hotamil.com"],
    "yahoo.com": ["yaho.com", "yahooo.com", "yahoo.co", "yahho.com"],
    "outlook.com": ["outlok.com", "outllook.com", "outlook.co"],
    "icloud.com": ["iclod.com", "icould.com", "icloud.co"],
    "aol.com": ["aol.co", "aoll.com"]
}

# Business/quirky company names for work emails
COMPANY_NAMES = [
    "unicornventures", "potionsrus", "rainbowcafe", "stellarfoods", "cosmicbites",
    "dragondelights", "mysticmunchies", "phoenixpizza", "wizardwaffles", "fairyfoods",
    "thundertacos", "sparklesweets", "enchantedeatery", "moonlightmeals", "starlightsnacks",
    "crystalcuisine", "magicalmorsels", "wonderwings", "fantasyfoods", "dreamydining",
    "pixiepastries", "gnomegrill", "elfexpress", "trolltreats", "maboroshi",
    "whitehillhastings", "greenwoodassoc", "brightfutures", "techtonic", "innovateco"
]

# First names for new customers
FIRST_NAMES = [
    "James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael", "Linda",
    "David", "Elizabeth", "William", "Barbara", "Richard", "Susan", "Joseph", "Jessica",
    "Thomas", "Sarah", "Christopher", "Karen", "Charles", "Lisa", "Daniel", "Nancy",
    "Matthew", "Betty", "Anthony", "Margaret", "Mark", "Sandra", "Donald", "Ashley",
    "Steven", "Kimberly", "Paul", "Emily", "Andrew", "Donna", "Joshua", "Michelle",
    "Kenneth", "Dorothy", "Kevin", "Carol", "Brian", "Amanda", "George", "Melissa",
    "Timothy", "Deborah", "Ronald", "Stephanie", "Edward", "Rebecca", "Jason", "Sharon",
    "Jeffrey", "Laura", "Ryan", "Cynthia", "Jacob", "Kathleen", "Gary", "Amy",
    "Nicholas", "Angela", "Eric", "Shirley", "Jonathan", "Anna", "Stephen", "Brenda",
    "Larry", "Pamela", "Justin", "Emma", "Scott", "Nicole", "Brandon", "Helen",
    "Benjamin", "Samantha", "Samuel", "Katherine", "Raymond", "Christine", "Gregory", "Debra",
    "Frank", "Rachel", "Alexander", "Carolyn", "Patrick", "Janet", "Jack", "Catherine"
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
    "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson", "Thomas",
    "Taylor", "Moore", "Jackson", "Martin", "Lee", "Perez", "Thompson", "White",
    "Harris", "Sanchez", "Clark", "Ramirez", "Lewis", "Robinson", "Walker", "Young",
    "Allen", "King", "Wright", "Scott", "Torres", "Nguyen", "Hill", "Flores",
    "Green", "Adams", "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell",
    "Carter", "Roberts", "Gomez", "Phillips", "Evans", "Turner", "Diaz", "Parker",
    "Cruz", "Edwards", "Collins", "Reyes", "Stewart", "Morris", "Morales", "Murphy",
    "Cook", "Rogers", "Gutierrez", "Ortiz", "Morgan", "Cooper", "Peterson", "Bailey",
    "Reed", "Kelly", "Howard", "Ramos", "Kim", "Cox", "Ward", "Richardson"
]


def parse_name(full_name: str) -> tuple[str, str]:
    """Parse a full name into first and last name."""
    parts = full_name.strip().split()
    if len(parts) == 1:
        return parts[0], ""
    # Handle suffixes like "MD", "DDS", "II", "III", "Jr", "Sr"
    suffixes = {"MD", "DDS", "PhD", "II", "III", "IV", "Jr", "Sr", "Jr.", "Sr."}
    while parts and parts[-1] in suffixes:
        parts.pop()
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def generate_dob(min_age: int = 18, max_age: int = 80) -> date:
    """Generate a random date of birth within age range, weighted toward 25-55."""
    today = date(2024, 1, 1)  # Reference date

    # Weighted age distribution - more customers in 25-55 range
    if random.random() < 0.7:
        age = random.randint(25, 55)
    else:
        age = random.randint(min_age, max_age)

    # Calculate the valid date range for this age
    # Latest birthday: today - age years (they just turned this age)
    # Earliest birthday: today - (age+1) years + 1 day (they're about to turn age+1)
    latest_bday = date(today.year - age, today.month, today.day)
    earliest_bday = date(today.year - age - 1, today.month, today.day) + timedelta(days=1)

    # Random date within this range
    days_range = (latest_bday - earliest_bday).days
    random_days = random.randint(0, days_range)
    return earliest_bday + timedelta(days=random_days)


def generate_email(first_name: str, last_name: str, is_missing: bool = False) -> str:
    """Generate a realistic email address."""
    if is_missing:
        return ""

    first = first_name.lower().replace(" ", "").replace("-", "")
    last = last_name.lower().replace(" ", "").replace("-", "")

    email_type = random.random()

    if email_type < 0.70:  # Personal email
        domain = random.choice(PERSONAL_DOMAINS)
        pattern = random.choice([
            f"{first}.{last}",
            f"{first}{last}",
            f"{first[0]}{last}",
            f"{first}{random.randint(1, 999)}",
            f"{first}.{last}{random.randint(1, 99)}",
            f"{last}.{first}",
            f"{first}_{last}",
        ])
        return f"{pattern}@{domain}"
    else:  # Work/business email
        company = random.choice(COMPANY_NAMES)
        pattern = random.choice([
            first,
            f"{first}.{last}",
            f"{first[0]}{last}",
            "info",
            "hello",
            "people",
            "team",
        ])
        return f"{pattern}@{company}.com"


def introduce_typo(text: str) -> str:
    """Introduce a random typo into text."""
    if len(text) < 2:
        return text

    typo_type = random.choice(["swap", "double", "drop", "wrong_char"])

    if typo_type == "swap" and len(text) >= 2:
        # Swap two adjacent characters
        i = random.randint(0, len(text) - 2)
        return text[:i] + text[i+1] + text[i] + text[i+2:]
    elif typo_type == "double":
        # Double a character
        i = random.randint(0, len(text) - 1)
        return text[:i] + text[i] + text[i:]
    elif typo_type == "drop" and len(text) >= 3:
        # Drop a character
        i = random.randint(1, len(text) - 2)
        return text[:i] + text[i+1:]
    else:
        # Wrong character (adjacent on keyboard)
        keyboard_neighbors = {
            'a': 'sq', 'b': 'vn', 'c': 'xv', 'd': 'sf', 'e': 'wr', 'f': 'dg',
            'g': 'fh', 'h': 'gj', 'i': 'uo', 'j': 'hk', 'k': 'jl', 'l': 'k',
            'm': 'n', 'n': 'bm', 'o': 'ip', 'p': 'o', 'q': 'w', 'r': 'et',
            's': 'ad', 't': 'ry', 'u': 'yi', 'v': 'cb', 'w': 'qe', 'x': 'zc',
            'y': 'tu', 'z': 'x'
        }
        i = random.randint(0, len(text) - 1)
        char = text[i].lower()
        if char in keyboard_neighbors:
            new_char = random.choice(keyboard_neighbors[char])
            if text[i].isupper():
                new_char = new_char.upper()
            return text[:i] + new_char + text[i+1:]
    return text


def typo_email_domain(email: str) -> str:
    """Introduce a typo in the email domain."""
    if not email or "@" not in email:
        return email
    local, domain = email.rsplit("@", 1)
    if domain in TYPO_DOMAINS:
        return f"{local}@{random.choice(TYPO_DOMAINS[domain])}"
    return f"{local}@{introduce_typo(domain)}"


def mutate_dob(dob: date) -> date:
    """Mutate a date of birth slightly (typo or family member)."""
    mutation_type = random.choice(["year_off", "transpose_day", "month_off", "different_person"])

    if mutation_type == "year_off":
        # Off by 1-2 years
        offset = random.choice([-2, -1, 1, 2])
        return date(dob.year + offset, dob.month, dob.day)
    elif mutation_type == "transpose_day":
        # Transpose digits in day if possible
        day_str = f"{dob.day:02d}"
        if day_str[0] != day_str[1] and int(day_str[1] + day_str[0]) <= 28:
            new_day = int(day_str[1] + day_str[0])
            return date(dob.year, dob.month, new_day)
        return dob
    elif mutation_type == "month_off":
        # Off by 1 month
        new_month = max(1, min(12, dob.month + random.choice([-1, 1])))
        new_day = min(dob.day, 28)  # Safe day for all months
        return date(dob.year, new_month, new_day)
    else:
        # Different person (family member) - different year, maybe same month/day
        offset = random.choice([-30, -25, -20, 20, 25, 30])
        new_year = max(1944, min(2006, dob.year + offset))
        return date(new_year, dob.month, dob.day)


def generate_new_customer_name() -> tuple[str, str]:
    """Generate a completely new customer name."""
    return random.choice(FIRST_NAMES), random.choice(LAST_NAMES)


def main():
    # Read existing customers
    customers = []
    with open(RAW_CUSTOMERS_PATH, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            customers.append(row)

    print(f"Loaded {len(customers)} existing customers")

    # Generate emails and DOBs for existing customers
    enriched_customers = []
    customer_data_map = {}  # Map UUID -> (email, dob, first, last) for overlap

    for i, customer in enumerate(customers):
        first_name, last_name = parse_name(customer["name"])

        # ~10% missing emails
        is_missing_email = random.random() < 0.10
        email = generate_email(first_name, last_name, is_missing_email)
        dob = generate_dob()

        enriched_customers.append({
            "id": customer["id"],
            "name": customer["name"],
            "email": email,
            "dob": dob.isoformat()
        })

        customer_data_map[customer["id"]] = {
            "email": email,
            "dob": dob,
            "first_name": first_name,
            "last_name": last_name,
            "original_name": customer["name"]
        }

    # Write enriched raw_customers.csv
    with open(RAW_CUSTOMERS_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "name", "email", "dob"])
        writer.writeheader()
        writer.writerows(enriched_customers)

    print(f"Updated {RAW_CUSTOMERS_PATH} with email and dob columns")

    # Select 30-40% for overlap
    overlap_count = int(len(customers) * random.uniform(0.30, 0.40))
    overlap_ids = random.sample(list(customer_data_map.keys()), overlap_count)
    print(f"Selected {overlap_count} customers for overlap ({overlap_count/len(customers)*100:.1f}%)")

    # Create sandwich customers
    sandwich_customers = []
    sandwich_id = 1000  # Start with numeric IDs

    # Overlap distribution:
    # ~40% clean, ~30% partial, ~20% fuzzy, ~10% very messy
    for uuid in overlap_ids:
        data = customer_data_map[uuid]
        first = data["first_name"]
        last = data["last_name"]
        email = data["email"]
        dob = data["dob"]

        overlap_quality = random.random()

        # Base name in LASTNAME, FIRSTNAME format
        sandwich_name = f"{last.upper()}, {first.upper()}"
        sandwich_email = email
        sandwich_dob = dob

        if overlap_quality < 0.40:
            # Clean overlap - just format differences
            pass
        elif overlap_quality < 0.70:
            # Partial overlap - 2 of 3 fields match
            field_to_change = random.choice(["name", "email", "dob"])
            if field_to_change == "name":
                # Typo in name
                if random.random() < 0.5:
                    sandwich_name = f"{introduce_typo(last).upper()}, {first.upper()}"
                else:
                    sandwich_name = f"{last.upper()}, {introduce_typo(first).upper()}"
            elif field_to_change == "email":
                # Different email entirely
                sandwich_email = generate_email(first, last)
            else:
                # Slightly different DOB
                sandwich_dob = mutate_dob(dob)
        elif overlap_quality < 0.90:
            # Fuzzy overlap - only 1 field matches exactly
            changes = random.sample(["name", "email", "dob"], 2)
            for change in changes:
                if change == "name":
                    sandwich_name = f"{introduce_typo(last).upper()}, {introduce_typo(first).upper()}"
                elif change == "email":
                    if random.random() < 0.5:
                        sandwich_email = typo_email_domain(email)
                    else:
                        sandwich_email = generate_email(first, last)
                else:
                    sandwich_dob = mutate_dob(dob)
        else:
            # Very messy - all fields have variations
            sandwich_name = f"{introduce_typo(last).upper()}, {introduce_typo(first).upper()}"
            if email:
                if random.random() < 0.5:
                    sandwich_email = typo_email_domain(email)
                else:
                    sandwich_email = generate_email(first, last)
            sandwich_dob = mutate_dob(dob)

        # Random missing values (~5% missing names, ~15% missing emails)
        if random.random() < 0.05:
            sandwich_name = ""
        if random.random() < 0.15:
            sandwich_email = ""

        sandwich_customers.append({
            "id": sandwich_id,
            "full_name": sandwich_name,
            "email": sandwich_email,
            "date_of_birth": sandwich_dob.isoformat() if isinstance(sandwich_dob, date) else sandwich_dob
        })
        sandwich_id += 1

    print(f"Created {len(sandwich_customers)} overlapping sandwich customers")

    # Generate 500 new unique customers
    new_customer_count = 500
    for _ in range(new_customer_count):
        first, last = generate_new_customer_name()

        # ~15% missing emails
        is_missing_email = random.random() < 0.15
        email = generate_email(first, last, is_missing_email)
        dob = generate_dob()

        # Format name with occasional messiness
        if random.random() < 0.05:
            # Missing name
            full_name = ""
        elif random.random() < 0.10:
            # Typo in name
            full_name = f"{introduce_typo(last).upper()}, {introduce_typo(first).upper()}"
        else:
            full_name = f"{last.upper()}, {first.upper()}"

        sandwich_customers.append({
            "id": sandwich_id,
            "full_name": full_name,
            "email": email,
            "date_of_birth": dob.isoformat()
        })
        sandwich_id += 1

    print(f"Added {new_customer_count} new unique sandwich customers")

    # Shuffle sandwich customers
    random.shuffle(sandwich_customers)

    # Reassign sequential IDs after shuffle
    for i, customer in enumerate(sandwich_customers):
        customer["id"] = 1000 + i

    # Write sandwich customers
    with open(SANDWICH_CUSTOMERS_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "full_name", "email", "date_of_birth"])
        writer.writeheader()
        writer.writerows(sandwich_customers)

    print(f"Created {SANDWICH_CUSTOMERS_PATH} with {len(sandwich_customers)} customers")

    # Summary statistics
    missing_emails_raw = sum(1 for c in enriched_customers if not c["email"])
    missing_emails_sandwich = sum(1 for c in sandwich_customers if not c["email"])
    missing_names_sandwich = sum(1 for c in sandwich_customers if not c["full_name"])

    print("\n=== Summary ===")
    print(f"raw_customers.csv: {len(enriched_customers)} customers")
    print(f"  - Missing emails: {missing_emails_raw} ({missing_emails_raw/len(enriched_customers)*100:.1f}%)")
    print(f"\nraw_sandwich_customers.csv: {len(sandwich_customers)} customers")
    print(f"  - Overlapping: {overlap_count} ({overlap_count/len(sandwich_customers)*100:.1f}%)")
    print(f"  - New unique: {new_customer_count}")
    print(f"  - Missing emails: {missing_emails_sandwich} ({missing_emails_sandwich/len(sandwich_customers)*100:.1f}%)")
    print(f"  - Missing names: {missing_names_sandwich} ({missing_names_sandwich/len(sandwich_customers)*100:.1f}%)")


if __name__ == "__main__":
    main()
