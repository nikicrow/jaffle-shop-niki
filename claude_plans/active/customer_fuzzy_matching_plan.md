# Customer Fuzzy Matching Plan: Splink Integration with dbt

## Overview

This plan outlines the approach for identifying common customers between the **Jaffle Shop** customer base and the **Sandwich Shop** customer base using probabilistic record linkage via **Splink**. The goal is to enable cross-selling opportunities by identifying customers who exist in both systems.

---

## 1. Current Data Assessment

### 1.1 Source Data Analysis

#### Jaffle Shop Customers (`stg_customers`)
- **Source**: `raw_customers` seed data
- **Fields Available**:
  - `customer_id` - Unique identifier (integer, starts at 1)
  - `customer_name` - Full name in **"LASTNAME, FIRSTNAME"** format (uppercase)
  - `customer_email` - Email address
  - `customer_dob` - Date of birth (YYYY-MM-DD format)
- **Record Count**: ~785 customers
- **Data Quality Issues Observed**:
  - Typos in names (e.g., "HENSERSON, MARTINN", "FOSTRR, JJEFFREY", "TOHMAS, HAMES")
  - Missing names (null values)
  - Double letters in typos (e.g., "WWRIGHT, NAATASHA")
  - Some names include titles (e.g., "DENISE ALLWN, MRS.", "RYAN DVM, ELIZABETH")
  - Mix of personal emails (gmail, yahoo, hotmail) and business emails
  - Email domain typos (e.g., "aoll.com", "hotamil.com", "yaho.com")
  - Missing emails (null values)

#### Sandwich Shop Customers (`stg_sandwich_customers`)
- **Source**: `raw_sandwich_customers` seed data
- **Fields Available**:
  - `customer_id` - Unique identifier (integer, starts at 1000)
  - `customer_name` - Full name in **"LASTNAME, FIRSTNAME"** format (uppercase)
  - `customer_email` - Email address
  - `customer_dob` - Date of birth (YYYY-MM-DD format)
- **Data Quality Issues**: Similar pattern to Jaffle customers (typos, missing values, etc.)

### 1.2 Key Observations for Matching Strategy

1. **Name Format Consistency**: Both datasets use the same "LASTNAME, FIRSTNAME" format - this is good for comparison
2. **ID Ranges Don't Overlap**: Jaffle IDs start at 1, Sandwich IDs start at 1000 - no collision risk
3. **Date Format**: Both use ISO date format (YYYY-MM-DD) - no conversion needed
4. **Email Variations**: Business vs personal emails may indicate same person using different contexts

---

## 2. Data Cleaning Strategy (dbt SQL Models)

We will create **two intermediate models** to clean and standardize data BEFORE it reaches Splink. All preprocessing happens in SQL, not in custom Splink rules.

### 2.1 Model: `int_customers_cleaned`

**Location**: `models/intermediate/int_customers_cleaned.sql`

**Transformations**:

| Field | Transformation | Rationale |
|-------|---------------|-----------|
| `source_system` | Literal 'jaffle' | Identify record origin |
| `source_customer_id` | Original `customer_id` | Preserve link back |
| `first_name` | Extract from comma split, LOWER, TRIM, remove titles | Standardize for comparison |
| `last_name` | Extract from comma split, LOWER, TRIM | Standardize for comparison |
| ~~`first_name_soundex`~~ | ~~SOUNDEX(`first_name`)~~ | ~~Removed - PostgreSQL requires fuzzystrmatch extension~~ |
| ~~`last_name_soundex`~~ | ~~SOUNDEX(`last_name`)~~ | ~~Removed - Splink handles phonetic matching internally~~ |
| `email_local_part` | Extract part before '@', LOWER | Match on username portion |
| `email_domain` | Extract part after '@', LOWER | Identify domain patterns |
| `email_full` | LOWER, TRIM original email | Full email for exact match |
| `dob` | Original date (already clean) | Exact date matching |
| `dob_year` | EXTRACT(YEAR) | Year-only matching |
| `dob_month` | EXTRACT(MONTH) | Month matching |
| `dob_day` | EXTRACT(DAY) | Day matching |
| `unique_id` | 'jaffle_' || customer_id | Globally unique identifier |

**SQL Logic for Name Parsing**:
```sql
-- Remove common titles/suffixes before parsing
-- Handle "LASTNAME, FIRSTNAME" format
-- Titles to remove: MR., MRS., MS., DR., DVM, etc.

CASE
    WHEN customer_name LIKE '%,%' THEN
        LOWER(TRIM(SPLIT_PART(
            REGEXP_REPLACE(customer_name, '(^(MR\.|MRS\.|MS\.|DR\.|DVM)\s+|,\s*(MR\.|MRS\.|MS\.|DR\.|DVM)$)', '', 'gi'),
            ',', 2
        )))
    ELSE NULL
END AS first_name
```

### 2.2 Model: `int_sandwich_customers_cleaned`

**Location**: `models/intermediate/int_sandwich_customers_cleaned.sql`

**Transformations**: Identical to above but with:
- `source_system` = 'sandwich'
- `unique_id` = 'sandwich_' || customer_id

### 2.3 Model: `int_customers_union_cleaned`

**Location**: `models/intermediate/int_customers_union_cleaned.sql`

**Purpose**: Union both cleaned customer datasets into a single table for Splink processing.

```sql
SELECT * FROM {{ ref('int_customers_cleaned') }}
UNION ALL
SELECT * FROM {{ ref('int_sandwich_customers_cleaned') }}
```

---

## 3. Splink Configuration Strategy

### 3.1 Backend Selection

**Recommended**: **DuckDB** backend

**Rationale**:
- Fastest performance for datasets under 1 million records
- Complete function coverage (all string similarity functions available)
- No external database connection required
- Works seamlessly within dbt Python models
- PostgreSQL backend has gaps in fuzzy string matching functionality

### 3.2 Link Type

```python
link_type = "link_and_dedupe"  # Link between datasets AND dedupe within each source
```

We are performing **both operations**:
1. **Linking**: Finding matches between `jaffle` and `sandwich` customers (cross-selling candidates)
2. **Deduplication**: Finding duplicate records within each source (data quality improvement)

This approach provides:
- A complete view of unique customers across both systems
- Identification of duplicate entries within the Jaffle customer base
- Identification of duplicate entries within the Sandwich customer base
- Cross-system matches for customers who shop at both locations

### 3.3 Blocking Rules Strategy

Blocking rules determine which record pairs are compared. We use multiple rules as OR conditions to balance recall vs performance.

**Blocking Rules (in order of specificity)**:

```python
blocking_rules_to_generate_predictions = [
    # Block 1: High confidence - exact DOB + both names
    block_on("dob", "first_name", "last_name"),

    # Block 2: DOB + phonetic names (catches typos in names)
    block_on("dob", "first_name_soundex", "last_name_soundex"),

    # Block 3: Email local part exact match
    block_on("email_local_part"),

    # Block 4: DOB + last name soundex (catches first name variations)
    block_on("dob", "last_name_soundex"),

    # Block 5: Phonetic names + DOB year (broader catch)
    block_on("first_name_soundex", "last_name_soundex", "dob_year"),
]
```

**Estimated Comparison Volume**: With ~785 x 785 max pairs = ~616K pairs before blocking. Blocking should reduce this to ~5-20K pairs.

---

## 4. Comparison Configuration (High to Low Confidence)

The comparisons are ordered from **highest confidence** (exact matches) to **lowest confidence** (fuzzy matches). This ensures we capture the match quality distribution clearly.

### 4.1 Comparison 1: Date of Birth (Highest Confidence)

```python
import splink.comparison_level_library as cll

dob_comparison = {
    "output_column_name": "dob",
    "comparison_levels": [
        cll.NullLevel("dob"),                           # Handle nulls
        cll.ExactMatchLevel("dob"),                     # Exact DOB match (very high confidence)
        cll.DatediffLevel("dob", 1, "day"),            # Off by 1 day (typo)
        cll.DatediffLevel("dob", 30, "day"),           # Off by ~1 month
        cll.DatediffLevel("dob", 365, "day"),          # Same year
        cll.ElseLevel()                                 # All other cases
    ]
}
```

**Rationale**: DOB is a strong identifier - people rarely share the exact same birth date, and it's less likely to have typos than names.

### 4.2 Comparison 2: Email - Full Address

```python
email_comparison = {
    "output_column_name": "email_full",
    "comparison_levels": [
        cll.NullLevel("email_full"),
        cll.ExactMatchLevel("email_full"),              # Exact email match (very high confidence)
        cll.JaroWinklerLevel("email_full", 0.95),      # Near-exact (minor typo)
        cll.JaroWinklerLevel("email_full", 0.88),      # Moderate similarity
        cll.ElseLevel()
    ]
}
```

### 4.3 Comparison 3: Email - Local Part Only

```python
email_local_comparison = {
    "output_column_name": "email_local_part",
    "comparison_levels": [
        cll.NullLevel("email_local_part"),
        cll.ExactMatchLevel("email_local_part"),        # Same username, different domain
        cll.JaroWinklerLevel("email_local_part", 0.9), # Similar username
        cll.LevenshteinLevel("email_local_part", 2),   # 2 character edits
        cll.ElseLevel()
    ]
}
```

**Rationale**: People often use the same username (e.g., "john.smith") across different email providers.

### 4.4 Comparison 4: Last Name

```python
last_name_comparison = {
    "output_column_name": "last_name",
    "comparison_levels": [
        cll.NullLevel("last_name"),
        cll.ExactMatchLevel("last_name"),               # Exact match
        cll.JaroWinklerLevel("last_name", 0.95),       # Very high similarity (1 char diff)
        cll.JaroWinklerLevel("last_name", 0.9),        # High similarity
        cll.JaroWinklerLevel("last_name", 0.8),        # Moderate similarity
        cll.DamerauLevenshteinLevel("last_name", 1),   # Allow 1 transposition
        cll.ElseLevel()
    ]
}
```

**Rationale**: Jaro-Winkler is ideal for names as it gives extra weight to matching prefixes.

### 4.5 Comparison 5: First Name

```python
first_name_comparison = {
    "output_column_name": "first_name",
    "comparison_levels": [
        cll.NullLevel("first_name"),
        cll.ExactMatchLevel("first_name"),              # Exact match
        cll.JaroWinklerLevel("first_name", 0.95),      # Very high similarity
        cll.JaroWinklerLevel("first_name", 0.9),       # High similarity
        cll.JaroWinklerLevel("first_name", 0.8),       # Moderate similarity (nicknames)
        cll.DamerauLevenshteinLevel("first_name", 2),  # Allow 2 edits
        cll.ElseLevel()
    ]
}
```

### 4.6 Comparison 6: Phonetic - Last Name Soundex

```python
last_name_soundex_comparison = {
    "output_column_name": "last_name_soundex",
    "comparison_levels": [
        cll.NullLevel("last_name_soundex"),
        cll.ExactMatchLevel("last_name_soundex"),       # Same phonetic code
        cll.ElseLevel()
    ]
}
```

**Rationale**: Soundex catches spelling variations that sound similar (THOMPSON vs THOMSON).

### 4.7 Comparison 7: Phonetic - First Name Soundex

```python
first_name_soundex_comparison = {
    "output_column_name": "first_name_soundex",
    "comparison_levels": [
        cll.NullLevel("first_name_soundex"),
        cll.ExactMatchLevel("first_name_soundex"),      # Same phonetic code
        cll.ElseLevel()
    ]
}
```

---

## 5. Match Confidence Tiers

Based on the comparison configuration, matches will fall into confidence tiers:

| Tier | Match Probability | Description | Expected Evidence |
|------|------------------|-------------|-------------------|
| **Tier 1: Definite Match** | >= 0.95 | Near-certain match | Exact DOB + Exact email OR Exact DOB + Exact names |
| **Tier 2: Highly Likely** | 0.85 - 0.95 | Very confident | Exact DOB + similar names OR Exact email + similar names |
| **Tier 3: Likely** | 0.70 - 0.85 | Probable match | Similar DOB + exact names OR Soundex match + similar email |
| **Tier 4: Possible** | 0.50 - 0.70 | Needs review | Multiple fuzzy matches, no exact identifiers |
| **Tier 5: Unlikely** | < 0.50 | Probably not | Only 1-2 weak signals |

---

## 6. Splink Matching Package Architecture

### 6.1 Architecture Decision

**Problem**: The standard `dbt-postgres` adapter does not support Python models. Python models are only natively supported on cloud warehouses (Snowflake, Databricks, BigQuery).

**Solution**: Create a standalone Python package (`splink_matching/`) that:
- Runs independently of dbt for local development (PostgreSQL + DuckDB backend)
- Is portable to Databricks where it can be used within dbt Python models (Spark backend)
- Follows OOP best practices for configurability and extensibility

### 6.2 Package Structure

```
jaffle-shop-niki/
├── splink_matching/
│   ├── __init__.py         # Package exports
│   ├── config.py           # Configuration dataclasses
│   ├── comparisons.py      # Comparison definitions library
│   ├── linker.py           # Core CustomerLinker wrapper class
│   └── runner.py           # Orchestration for end-to-end execution
```

### 6.3 Module Descriptions

#### `config.py` - Configuration Management

Provides dataclasses for all configurable parameters:

```python
from splink_matching import MatchingConfig, BlockingRule, ThresholdConfig

# Create custom config
config = MatchingConfig(
    backend=Backend.DUCKDB,  # or Backend.SPARK for Databricks
    link_type="link_and_dedupe",
    blocking_rules=[
        BlockingRule(columns=["dob", "first_name", "last_name"]),
        BlockingRule(columns=["email_local_part"]),
        # Add/remove/reorder rules as needed
    ],
    thresholds=ThresholdConfig(
        definite_match=0.95,
        highly_likely=0.85,
        prediction_threshold=0.20,
    ),
)

# Serialize to dict for storage/modification
config_dict = config.to_dict()

# Deserialize from dict
config = MatchingConfig.from_dict(config_dict)
```

#### `comparisons.py` - Comparison Library

Pre-configured comparisons that can be enabled/disabled:

```python
from splink_matching import ComparisonLibrary

# Default library with all comparisons
library = ComparisonLibrary()

# Disable a comparison
library.disable_comparison("dob_year")

# List all comparisons and their status
for comp in library.list_comparisons():
    print(f"{comp['name']}: enabled={comp['enabled']}")

# Factory methods for common configurations
library = ComparisonLibrary.minimal()       # Fast, exact matches only
library = ComparisonLibrary.comprehensive()  # Full fuzzy matching
```

#### `linker.py` - CustomerLinker Class

High-level wrapper abstracting Splink internals:

```python
from splink_matching import CustomerLinker, MatchingConfig

config = MatchingConfig()
linker = CustomerLinker(config)

# Fit on data
linker.fit(jaffle_df, sandwich_df)

# Generate predictions with confidence tiers
results = linker.predict_with_tiers()

# Access visualizations
linker.get_match_weights_chart()
linker.get_m_u_parameters_chart()
```

#### `runner.py` - Orchestration

End-to-end execution for different environments:

```python
from splink_matching.runner import MatchingRunner

# Local development (PostgreSQL source, DuckDB compute)
runner = MatchingRunner.from_postgres(
    connection_string="postgresql://postgres:postgres@localhost:5432/jaffle_shop"
)
results = runner.run()
runner.write_results(results, table_name="customer_matches")

# Databricks (Spark source and compute)
runner = MatchingRunner.from_spark(spark_session=spark)
results = runner.run()
runner.write_results(results)
```

### 6.4 Backend Portability

| Environment | Data Source | Splink Backend | How to Run |
|-------------|-------------|----------------|------------|
| Local (POC) | PostgreSQL | DuckDB | `python -m splink_matching.runner` |
| Databricks | Spark Tables | Spark | dbt Python model imports package |

The same `CustomerLinker` class works in both environments - only the backend initialization differs.

### 6.5 Databricks Integration

In Databricks, the dbt Python model becomes a thin wrapper:

```python
# models/marts/customer_matches.py (Databricks version)
def model(dbt, session):
    from splink_matching import CustomerLinker, MatchingConfig
    from splink_matching.config import Backend

    # Load data via dbt refs
    jaffle_df = dbt.ref("int_customers_cleaned").toPandas()
    sandwich_df = dbt.ref("int_sandwich_customers_cleaned").toPandas()

    # Configure for Spark backend
    config = MatchingConfig(backend=Backend.SPARK)

    # Run matching
    linker = CustomerLinker(config)
    linker.fit(jaffle_df, sandwich_df)

    return linker.predict_with_tiers()
```

---

## 7. Output Models

### 7.1 Model: `customer_matches` (Python model output)

The Splink Python model outputs all match pairs above the 0.2 threshold. This includes:
- **Cross-source matches**: Jaffle ↔ Sandwich (cross-selling candidates)
- **Within-source duplicates**: Jaffle ↔ Jaffle, Sandwich ↔ Sandwich (data quality issues)

**Schema**:

| Column | Type | Description |
|--------|------|-------------|
| `jaffle_unique_id` | VARCHAR | Unique ID from jaffle source |
| `sandwich_unique_id` | VARCHAR | Unique ID from sandwich source |
| `jaffle_customer_id` | INTEGER | Original jaffle customer_id |
| `sandwich_customer_id` | INTEGER | Original sandwich customer_id |
| `jaffle_first_name` | VARCHAR | Cleaned first name from jaffle |
| `sandwich_first_name` | VARCHAR | Cleaned first name from sandwich |
| `jaffle_last_name` | VARCHAR | Cleaned last name from jaffle |
| `sandwich_last_name` | VARCHAR | Cleaned last name from sandwich |
| `jaffle_email` | VARCHAR | Email from jaffle |
| `sandwich_email` | VARCHAR | Email from sandwich |
| `jaffle_dob` | DATE | DOB from jaffle |
| `sandwich_dob` | DATE | DOB from sandwich |
| `match_weight` | FLOAT | Splink match weight (log odds) |
| `match_probability` | FLOAT | Probability of match (0-1) |
| `confidence_tier` | VARCHAR | Categorical tier (1_definite to 5_unlikely) |
| `match_type` | VARCHAR | 'cross_source', 'jaffle_duplicate', or 'sandwich_duplicate' |

### 7.2 Model: `customer_matches_summary` (SQL aggregation)

**Location**: `models/marts/customer_matches_summary.sql`

```sql
-- Summary statistics of match quality
WITH match_stats AS (
    SELECT
        confidence_tier,
        COUNT(*) as pair_count,
        AVG(match_probability) as avg_probability,
        MIN(match_probability) as min_probability,
        MAX(match_probability) as max_probability
    FROM {{ ref('customer_matches') }}
    GROUP BY confidence_tier
)
SELECT * FROM match_stats
ORDER BY confidence_tier
```

### 7.3 Model: `customer_crosswalk` (Final curated crosswalk)

**Location**: `models/marts/customer_crosswalk.sql`

```sql
-- Curated crosswalk of high-confidence matches only
SELECT
    jaffle_customer_id,
    sandwich_customer_id,
    jaffle_first_name,
    jaffle_last_name,
    jaffle_email,
    sandwich_email,
    match_probability,
    confidence_tier
FROM {{ ref('customer_matches') }}
WHERE match_probability >= 0.7  -- Only likely+ matches
ORDER BY match_probability DESC
```

---

## 8. Model DAG (Dependency Graph)

```
                    Sources
                       |
        +--------------+--------------+
        |                             |
  stg_customers              stg_sandwich_customers
        |                             |
        v                             v
  int_customers_cleaned    int_sandwich_customers_cleaned
        |                             |
        +-------------+---------------+
                      |
                      v
            int_customers_union_cleaned (optional)
                      |
                      v
              customer_matches (Python/Splink)
                      |
        +-------------+---------------+
        |                             |
        v                             v
customer_matches_summary    customer_crosswalk
```

---

## 9. Implementation Steps

### Phase 1: Data Cleaning Models (SQL) ✅ COMPLETE
1. ✅ Create `models/intermediate/` directory
2. ✅ Implement `int_customers_cleaned.sql`
3. ✅ Implement `int_sandwich_customers_cleaned.sql`
4. ✅ Add schema tests (not_null, unique on unique_id) - split into per-model YAML files
5. ✅ Run `dbt build --select int_customers_cleaned int_sandwich_customers_cleaned`

### Phase 2: Splink Python Package ✅ COMPLETE
1. ✅ Create `splink_matching/` package structure
2. ✅ Implement `config.py` - Configuration dataclasses with serialization
3. ✅ Implement `comparisons.py` - Comparison library with enable/disable
4. ✅ Implement `linker.py` - CustomerLinker wrapper class
5. ✅ Implement `runner.py` - Orchestration for Postgres and Spark
6. Install Splink locally: `pip install "splink[duckdb]" sqlalchemy psycopg2-binary`

### Phase 3: Output Models & Analysis ✅ COMPLETE (SQL models created)
1. ✅ Implement `customer_matches_summary.sql`
2. ✅ Implement `customer_crosswalk.sql`
3. ⏳ Run matching and review results
4. ⏳ Tune thresholds if needed
5. ⏳ Document final model outputs

### Phase 4: Validation & Tuning ⏳ NOT STARTED
1. Manual review of sample matches in each tier
2. Adjust Jaro-Winkler thresholds if false positives/negatives
3. Consider additional blocking rules if comparison count too high
4. Generate Splink cluster studio dashboard for visual inspection

### Phase 5: Databricks Migration (Future)
1. Install `splink_matching` package in Databricks cluster
2. Update `customer_matches.py` to use thin wrapper pattern
3. Change backend to `Backend.SPARK`
4. Test with production data volumes

---

## 10. Testing Strategy

### 10.1 Schema Tests

```yaml
# models/intermediate/schema.yml
models:
  - name: int_customers_cleaned
    columns:
      - name: unique_id
        tests:
          - unique
          - not_null
      - name: source_system
        tests:
          - accepted_values:
              values: ['jaffle']

  - name: int_sandwich_customers_cleaned
    columns:
      - name: unique_id
        tests:
          - unique
          - not_null
      - name: source_system
        tests:
          - accepted_values:
              values: ['sandwich']
```

### 10.2 Data Quality Tests

```yaml
# models/marts/schema.yml
models:
  - name: customer_matches
    columns:
      - name: match_probability
        tests:
          - dbt_utils.accepted_range:
              min_value: 0
              max_value: 1
      - name: jaffle_customer_id
        tests:
          - not_null
      - name: sandwich_customer_id
        tests:
          - not_null
```

---

## 11. Considerations & Risks

### 11.1 Technical Risks

| Risk | Mitigation |
|------|------------|
| dbt-postgres may not support Python models | Use `dbt-postgres-python` adapter or run Splink externally |
| Splink DuckDB performance on large datasets | Current dataset is small (~1500 records total), not a concern |
| Memory constraints with full comparison | Blocking rules significantly reduce comparison space |

### 11.2 Data Quality Risks

| Risk | Mitigation |
|------|------------|
| High false positive rate | Start with high threshold (0.7), tune down |
| Missing matches due to data quality | Use phonetic matching as fallback |
| Business emails matching to wrong person | Email local part comparison helps, but manual review needed |

### 11.3 Operational Considerations

- **Incremental Updates**: Consider if this should be full refresh or incremental
- **Match Stability**: Ensure same inputs produce same outputs (set random seed)
- **Audit Trail**: Retain intermediate calculation columns for debugging

---

## 12. Future Enhancements

1. **Active Learning**: Use confirmed matches to improve m/u probability estimates
2. **Address Matching**: If address data becomes available
3. **Phone Number Matching**: If phone data becomes available
4. **Clustering**: Use `cluster_pairwise_predictions_at_threshold()` to identify groups
5. **Golden Record Creation**: Merge matched records into unified customer profile

---

## Appendix A: Package Dependencies

```text
# requirements.txt (for local development)
splink[duckdb]>=4.0.0
pandas>=1.5.0
duckdb>=0.9.0
sqlalchemy>=2.0.0
psycopg2-binary>=2.9.0
```

## Appendix B: File Structure

```
jaffle-shop-niki/
├── splink_matching/              # NEW: Standalone Python package
│   ├── __init__.py               # Package exports
│   ├── config.py                 # MatchingConfig, BlockingRule, ThresholdConfig
│   ├── comparisons.py            # ComparisonLibrary with enable/disable
│   ├── linker.py                 # CustomerLinker wrapper class
│   └── runner.py                 # MatchingRunner for Postgres/Spark
├── models/
│   ├── intermediate/
│   │   ├── int_customers_cleaned.sql
│   │   ├── int_customers_cleaned.yml        # Per-model schema
│   │   ├── int_sandwich_customers_cleaned.sql
│   │   └── int_sandwich_customers_cleaned.yml  # Per-model schema
│   └── marts/
│       ├── customer_matches.py              # Thin wrapper (Databricks) or unused (local)
│       ├── customer_matches_summary.sql
│       ├── customer_crosswalk.sql
│       └── customer_matching.yml
├── dbt_project.yml
└── packages.yml
```

## Appendix D: Running the Matching (Local Development)

```bash
# Install dependencies
pip install "splink[duckdb]" sqlalchemy psycopg2-binary pandas

# Ensure intermediate models are built
dbt build --select int_customers_cleaned int_sandwich_customers_cleaned

# Run the matching
python -m splink_matching.runner

# Or with custom options
python -m splink_matching.runner \
    --connection-string "postgresql://user:pass@localhost:5432/jaffle_shop" \
    --output-table "customer_matches" \
    --threshold 0.3
```

## Appendix E: Customizing the Matching

```python
from splink_matching import MatchingConfig, BlockingRule, CustomerLinker
from splink_matching.comparisons import ComparisonLibrary

# Custom blocking rules
config = MatchingConfig(
    blocking_rules=[
        BlockingRule(
            columns=["dob", "last_name"],
            description="DOB + last name",
            enabled=True
        ),
        BlockingRule(
            columns=["email_local_part"],
            description="Email username",
            enabled=True
        ),
        # Disable a rule by setting enabled=False
        BlockingRule(
            columns=["first_name", "last_name", "dob_year"],
            description="Names + birth year",
            enabled=False  # Skip this rule
        ),
    ]
)

# Custom comparison library
library = ComparisonLibrary()
library.disable_comparison("dob_year")  # Remove birth year comparison

# Run with custom config
linker = CustomerLinker(config=config, comparison_library=library)
```

## Appendix C: Sample Splink Visualization Code

```python
# For debugging and analysis (run interactively, not in dbt)
linker.visualisations.match_weights_chart()
linker.visualisations.m_u_parameters_chart()
linker.visualisations.comparison_viewer_dashboard(
    predictions, "comparison_viewer.html", overwrite=True
)
linker.visualisations.cluster_studio_dashboard(
    predictions, clusters, "cluster_studio.html", overwrite=True
)
```
