# How Splink Works: A Step-by-Step Guide

This document explains how Splink performs probabilistic record linkage to find matching customers across the Jaffle Shop and Sandwich Shop databases.

## Overview

Splink uses a probabilistic approach based on the **Fellegi-Sunter framework** to determine whether two records refer to the same person. Instead of requiring exact matches, it calculates the *probability* that two records are a match based on how similar their fields are.

```
┌─────────────────┐
│  All Records    │  935 Jaffle + 786 Sandwich customers
└────────┬────────┘
         │
         ▼ Step 1: Blocking (filter candidates)
┌─────────────────┐
│ Candidate Pairs │  ~10-20K pairs that share DOB/email/name
└────────┬────────┘
         │
         ▼ Step 2: Training (learn probabilities)
┌─────────────────┐
│ Trained Model   │  m and u probabilities for each field
└────────┬────────┘
         │
         ▼ Step 3: Comparison (score each field)
┌─────────────────┐
│ Scored Pairs    │  Each pair has match_weight per field
└────────┬────────┘
         │
         ▼ Step 4: Scoring (combine weights)
┌─────────────────┐
│ Match Probs     │  Each pair has 0-1 probability
└────────┬────────┘
         │
         ▼ Step 5: Prediction (filter by threshold)
┌─────────────────┐
│ Output Matches  │  Pairs above threshold with confidence tiers
└─────────────────┘
```

---

## Step 1: Blocking (Candidate Generation)

### The Problem

Comparing every record to every other record is computationally expensive:
- 935 Jaffle × 786 Sandwich = **735,210** cross-source pairs
- Plus within-source pairs for deduplication
- Total could exceed 1 million comparisons

### The Solution

**Blocking rules** filter down to "plausible" pairs by requiring at least one exact match on certain fields. Only pairs that pass at least one blocking rule are compared.

### Our Blocking Rules

From `config.py`:

```python
blocking_rules = [
    block_on("dob", "first_name", "last_name"),    # Very specific: all 3 must match
    block_on("email_local_part"),                   # Same email username
    block_on("dob", "last_name"),                   # Same birthday + surname
    block_on("first_name", "last_name", "dob_year"), # Same name + birth year
]
```

These rules are **OR'd together** - a pair is compared if it matches ANY rule.

### Example

| Rule | Jaffle Record | Sandwich Record | Compared? |
|------|---------------|-----------------|-----------|
| `email_local_part` | john.smith@gmail.com | john.smith@yahoo.com | ✅ Yes |
| `dob + last_name` | 1990-05-15, Smith | 1990-05-15, Smith | ✅ Yes |
| `dob + first_name + last_name` | 1990-05-15, John, Smith | 1985-03-20, John, Smith | ❌ No |

---

## Step 2: Training (Learning Probabilities)

### The Key Insight

For each comparison field (email, name, DOB), Splink needs to learn two probabilities:

| Probability | Symbol | Meaning |
|-------------|--------|---------|
| **m probability** | P(match \| same person) | "If two records ARE the same person, how often does this field match?" |
| **u probability** | P(match \| different people) | "If two records are DIFFERENT people, how often does this field match by coincidence?" |

### Why This Matters

Consider email addresses:
- **m = 0.95**: 95% of true matches have the same email (high - same person usually uses same email)
- **u = 0.001**: 0.1% of random non-matches have the same email (low - random people rarely share emails)

This makes email a **strong signal**: if emails match, it's strong evidence of a true match.

Now consider birth year:
- **m = 0.98**: 98% of true matches have the same birth year
- **u = 0.02**: 2% of random non-matches share a birth year (1 in 50 chance)

Birth year is a **weaker signal**: matching is common for both true matches and random pairs.

### How Training Works

#### u Probabilities (Random Agreement)

Simple: sample random pairs and measure how often fields match by chance.

```python
linker.training.estimate_u_using_random_sampling(max_pairs=1_000_000_000)
```

#### m Probabilities (True Match Agreement)

Trickier: we don't know which pairs are true matches! Splink uses **Expectation Maximisation (EM)** with training blocks.

The idea: use a blocking rule to find pairs that are *likely* true matches, then observe what their other fields look like.

Training steps are configurable in YAML:

```yaml
# In configs/relaxed.yaml
training_steps:
  - method: expectation_maximisation
    blocking_columns: [email_local_part]
    description: "Block on email - trains DOB and name comparisons"
  - method: expectation_maximisation
    blocking_columns: [first_name, last_name]
    description: "Block on full name - trains email and DOB comparisons"
  - method: expectation_maximisation
    blocking_columns: [dob, last_name]
    description: "Block on DOB + last name - additional training coverage"
```

Each training step blocks on certain columns and allows Splink to learn m probabilities for the other columns.

### Training Block Limitations

When you block on a field for training, you **cannot** train that field's m probability (because it's fixed to "matching" by the block).

| Training Block | Can Train | Cannot Train |
|----------------|-----------|--------------|
| `email_local_part` | DOB, first_name, last_name, dob_year | email_local_part, email_full |
| `first_name + last_name` | DOB, email_full, email_local_part, dob_year | first_name, last_name |

This is why we use multiple training blocks - each one trains different fields.

---

## Step 3: Comparison (Scoring Each Field)

For each candidate pair, Splink compares each field at **multiple levels** of similarity.

### Example: Date of Birth Comparison

```python
DateOfBirthComparison("dob"):
  Level 5: Exact match              → "1990-05-15" == "1990-05-15"
  Level 4: Off by 1 day (typo)      → "1990-05-15" vs "1990-05-16"
  Level 3: Off by 1 month           → "1990-05-15" vs "1990-06-15"
  Level 2: Off by 1 year            → "1990-05-15" vs "1991-05-15"
  Level 1: Off by 10 years          → "1990-05-15" vs "1980-05-15"
  Level 0: Everything else          → Completely different
```

### Example: Name Comparison (Jaro-Winkler)

```python
JaroWinklerAtThresholds("last_name", [0.95, 0.9, 0.8]):
  Level 4: Exact match              → "smith" == "smith"
  Level 3: Jaro-Winkler >= 0.95     → "smith" vs "smyth" (1-2 char diff)
  Level 2: Jaro-Winkler >= 0.9      → "smith" vs "smithe" (typo)
  Level 1: Jaro-Winkler >= 0.8      → "smith" vs "smitha" (moderate diff)
  Level 0: Below 0.8                → "smith" vs "jones" (different)
```

Each level has its own m and u probabilities learned during training.

---

## Step 4: Scoring (Combining Evidence)

### Match Weight Calculation

For each pair, Splink calculates a **match weight** using Bayes' theorem:

```
match_weight = Σ log₂(m/u) for each comparison level observed
```

#### Intuition

- If **m >> u** (field matches are common for true matches, rare for random pairs):
  - log₂(m/u) is **positive** → evidence FOR a match

- If **m << u** (field matches are rare even for true matches):
  - log₂(m/u) is **negative** → evidence AGAINST a match

#### Example Calculation

| Field | Observed Level | m | u | log₂(m/u) |
|-------|----------------|---|---|-----------|
| email | Exact match | 0.90 | 0.001 | +9.8 |
| last_name | Exact match | 0.85 | 0.01 | +6.4 |
| first_name | Jaro-Winkler 0.9 | 0.70 | 0.02 | +5.1 |
| dob | Off by 1 year | 0.05 | 0.02 | +1.3 |
| **Total** | | | | **+22.6** |

### Converting to Probability

The match weight is converted to a probability using:

```
match_probability = 1 / (1 + 2^(-match_weight))
```

A match weight of +22.6 → probability ≈ 0.9999998 (very high confidence)

---

## Step 5: Prediction (Output)

Finally, Splink outputs all pairs where `match_probability >= prediction_threshold`.

### Confidence Tiers

We categorize matches into tiers for easier interpretation:

| Tier | Probability Range | Meaning |
|------|-------------------|---------|
| 1_definite | >= 0.95 | Near-certain match |
| 2_highly_likely | 0.85 - 0.95 | Very confident |
| 3_likely | 0.70 - 0.85 | Probable match |
| 4_possible | 0.50 - 0.70 | Needs review |
| 5_unlikely | 0.20 - 0.50 | Probably not a match |

### Match Types

We also classify by source:

| Type | Meaning |
|------|---------|
| `cross_source` | Jaffle ↔ Sandwich (cross-selling candidates) |
| `jaffle_duplicate` | Jaffle ↔ Jaffle (duplicate within Jaffle) |
| `sandwich_duplicate` | Sandwich ↔ Sandwich (duplicate within Sandwich) |

---

## Configuration Files

| File | Purpose |
|------|---------|
| `config.py` | Pydantic models for blocking rules, training steps, thresholds, backend settings |
| `linker.py` | Comparison definitions, training logic, and prediction generation |
| `runner.py` | Orchestration - loads data, runs matching, writes results |
| `configs/*.yaml` | Preset configurations for different matching strategies |

### Dependencies

```bash
pip install splink[duckdb] sqlalchemy psycopg2-binary pandas pyyaml pydantic
# Or use: make deps
```

### Pydantic Validation

Configuration classes use [Pydantic](https://docs.pydantic.dev/) for automatic validation:

- **Threshold values** must be between 0.0 and 1.0
- **Blocking rule columns** must be a non-empty list
- **Invalid configs** raise clear validation errors with field paths

```python
from splink_matching.config import MatchingConfig, ThresholdConfig

# This will raise a validation error:
# "prediction_threshold: Input should be less than or equal to 1"
config = MatchingConfig(
    thresholds=ThresholdConfig(prediction_threshold=1.5)  # Invalid!
)
```

---

## Experimenting with Different Blocking Rules

The matching configuration can be loaded from YAML or JSON files, making it easy to experiment with different blocking strategies without changing code.

### Available Presets

| Config File | Strategy | Use Case |
|-------------|----------|----------|
| `configs/strict.yaml` | Fewer, high-confidence blocking rules | Fast runs, fewer false positives |
| `configs/relaxed.yaml` | More permissive blocking rules | Catch more potential matches |

### Using Config Files

#### In Python (standalone runner)

```python
from splink_matching import CustomerLinker, MatchingConfig

# Load a specific config
config = MatchingConfig.from_file("splink_matching/configs/relaxed.yaml")
linker = CustomerLinker(config=config)
linker.fit(jaffle_df, sandwich_df)
results = linker.predict_with_tiers()
```

#### Via CLI

```bash
# Default config
python -m splink_matching.runner

# With a specific config file
python -m splink_matching.runner --config splink_matching/configs/relaxed.yaml

# Override just the threshold
python -m splink_matching.runner --threshold 0.15
```

#### Via Make

```bash
# Default config
make matching

# Preset configs
make matching-strict
make matching-relaxed

# Custom config
make matching CONFIG=splink_matching/configs/my_experiment.yaml
```

#### In dbt

```bash
# Use default config
dbt run --select customer_matches

# Use a specific config file
dbt run --select customer_matches --vars '{"splink_config_file": "splink_matching/configs/relaxed.yaml"}'
```

### Creating Custom Configs

1. Copy an existing config as a starting point:
   ```bash
   cp splink_matching/configs/strict.yaml splink_matching/configs/my_experiment.yaml
   ```

2. Edit the YAML file to adjust blocking rules:
   ```yaml
   blocking_rules:
     - columns: [dob, first_name, last_name]
       description: "Exact DOB + both names"
       enabled: true
     - columns: [email_local_part]
       description: "Same email username"
       enabled: true
     # Add or modify rules as needed
   ```

3. Run with your custom config:
   ```python
   config = MatchingConfig.from_file("splink_matching/configs/my_experiment.yaml")
   ```

### Modifying Configs Programmatically

You can modify configs in Python before running:

```python
config = MatchingConfig.from_file("splink_matching/configs/strict.yaml")

# Modify thresholds
config.thresholds.prediction_threshold = 0.10

# Add a new blocking rule
from splink_matching.config import BlockingRule
config.blocking_rules.append(
    BlockingRule(columns=["last_name", "dob_year"], description="Last name + birth year")
)
```

### Comparing Results Across Configs

A common workflow for experimenting:

```python
from splink_matching import CustomerLinker, MatchingConfig

configs = {
    "strict": MatchingConfig.from_file("splink_matching/configs/strict.yaml"),
    "relaxed": MatchingConfig.from_file("splink_matching/configs/relaxed.yaml"),
}

results = {}
for name, config in configs.items():
    linker = CustomerLinker(config=config)
    linker.fit(jaffle_df, sandwich_df)
    results[name] = linker.predict_with_tiers()
    print(f"{name}: {len(results[name])} matches found")

# Compare match counts by tier
for name, df in results.items():
    print(f"\n{name}:")
    print(df['confidence_tier'].value_counts())
```

---

## Key Takeaways

1. **Blocking reduces computational cost** by only comparing plausible pairs
2. **Training learns what matches look like** from your actual data
3. **Multiple comparison levels** capture partial matches (typos, variations)
4. **Probabilistic scoring** combines evidence across all fields
5. **Thresholds and tiers** help you decide which matches to trust

---

## Further Reading

- [Splink Documentation](https://moj-analytical-services.github.io/splink/)
- [Fellegi-Sunter Model Explained](https://moj-analytical-services.github.io/splink/topic_guides/theory/fellegi_sunter.html)
- [Expectation Maximisation in Splink](https://moj-analytical-services.github.io/splink/topic_guides/theory/expectation_maximisation.html)
