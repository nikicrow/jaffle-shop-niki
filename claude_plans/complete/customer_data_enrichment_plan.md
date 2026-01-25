# Customer Data Enrichment Plan

## Objective
Create realistic, messy customer data across two data sources (Jaffle Shop and Sandwich Shop) with partial overlap to enable testing of entity resolution/customer matching algorithms.

---

## Part 1: Enrich raw_customers.csv

### Current State
- **File**: `seeds/raw_customers.csv`
- **Records**: 935 customers
- **Schema**: `id` (UUID), `name` (FirstName LastName format)

### New Schema
| Column | Type | Description |
|--------|------|-------------|
| id | UUID | Existing - unchanged |
| name | string | Existing - unchanged |
| email | string | New - generated email addresses |
| dob | date | New - date of birth (YYYY-MM-DD format) |

### Email Generation Rules
1. **Personal emails (~70%)**:
   - Patterns: `firstname.lastname@domain.com`, `firstnamelastname@domain.com`, `flastname@domain.com`, `firstname123@domain.com`
   - Domains: gmail.com, hotmail.com, yahoo.com, outlook.com, icloud.com, aol.com

2. **Work/business emails (~20%)**:
   - Pattern: `firstname@companyname.com` or `people@businessname.com`
   - Made-up company names related to food/retail, or random things like unicorns.

3. **Missing emails (~10%)**:
   - Leave blank/empty for ~10% of customers

### Date of Birth Rules
- Age range: 18-80 years old (born between 1946-2008 approximately)
- Distribution: Weighted toward 25-55 age range (more realistic customer base)
- Format: YYYY-MM-DD

---

## Part 2: Create raw_sandwich_customers.csv

### New Schema
| Column | Type | Description |
|--------|------|-------------|
| id | integer | Numeric ID (different from UUID in raw_customers) |
| full_name | string | LASTNAME, FIRSTNAME format (caps) |
| email | string | Email address |
| date_of_birth | date | YYYY-MM-DD format |

### Customer Composition
1. **Overlapping customers (30-40% of raw_customers = ~280-375 customers)**:
   - Sampled randomly from raw_customers
   - Names converted to "LASTNAME, FIRSTNAME" format with variations:
     - Some exact matches
     - Some with spelling mistakes (typos, phonetic errors)
     - Some with missing first or last name
   - Emails:
     - ~60% same as raw_customers
     - ~25% different email (same person, different account)
     - ~15% misspelled versions of original email
   - DOB:
     - ~85% exact match
     - ~15% different (family member registered, typo in birth year)

2. **New unique customers (~500 records)**:
   - Completely new customers not in raw_customers
   - Follow same naming convention (LASTNAME, FIRSTNAME)
   - Generate fresh emails and DOBs

### Data Quality Issues to Introduce (Realistic Messiness)
- **Name variations**: "SMITH, JOHN" vs "SMTIH, JOHN" vs "SMITH, JON"
- **Missing data**: ~5% missing names, ~15% missing emails
- **Typos in emails**: `gmail.com` → `gmial.com`, `hotmail.com` → `hotmal.com`
- **Multiple emails**: Same person registered with personal and work email
- **DOB mismatches**: Wrong year, transposed digits

---

## Part 3: Ensure Realistic Data Overlap Challenges

### Matching Challenges to Create
1. **Easy matches**: Same email, similar name
2. **Medium matches**: Same name (with case difference), different email, same DOB
3. **Hard matches**: Misspelled name, different email, close but not exact DOB
4. **False positives bait**: Different people with same common name (e.g., "John Smith")
5. **Partial matches**: One field matches exactly, others don't

### Distribution of Overlap Quality
For the ~280-375 overlapping customers:
- **~40% Clean overlap**: Name, email, and DOB all match (with format differences)
- **~30% Partial overlap**: 2 of 3 fields match
- **~20% Fuzzy overlap**: Only 1 field matches exactly, others are close
- **~10% Very messy**: All fields have variations/errors but same person

---

## Implementation Approach

### Step 1: Read and parse raw_customers.csv
- Load all 935 existing customers
- Parse names into first/last components

### Step 2: Generate emails and DOBs for raw_customers.csv
- Apply email generation rules
- Generate DOBs within age range
- Store mapping for overlap creation

### Step 3: Select overlap candidates
- Randomly select 30-40% of raw_customers for overlap
- Assign variation types to each

### Step 4: Create sandwich customer records
- Transform overlapping customers with appropriate variations
- Generate 500 new unique customers
- Assign sequential numeric IDs

### Step 5: Introduce realistic messiness
- Apply typos, missing values, format variations
- Ensure distribution matches specifications

### Step 6: Write output files
- Update `seeds/raw_customers.csv` with new columns
- Create `seeds/raw_sandwich_customers.csv`

---

## Files to Create/Modify

| File | Action |
|------|--------|
| `seeds/raw_customers.csv` | Modify - add email and dob columns |
| `seeds/raw_sandwich_customers.csv` | Create - new file |

---

## Validation Checklist
- [ ] raw_customers.csv has ~935 records with id, name, email, dob
- [ ] ~10% of raw_customers have missing emails
- [ ] All DOBs result in ages 18-80
- [ ] raw_sandwich_customers.csv has ~780-875 records (280-375 overlap + 500 new)
- [ ] IDs in sandwich file are numeric, not UUIDs
- [ ] Names in sandwich file are "LASTNAME, FIRSTNAME" format
- [ ] 30-40% of sandwich customers can be traced back to raw_customers
- [ ] Data contains realistic messiness (typos, missing values, format variations)

---

## Notes for Matching Phase
Once data is ready, the user will provide instructions for:
- Entity resolution algorithms to test
- Matching confidence scoring
- Deduplication strategies
