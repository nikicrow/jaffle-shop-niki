# Makefile for Jaffle Shop Customer Matching Pipeline
#
# Usage:
#   make matching                    - Run the full matching pipeline (default config)
#   make matching-strict             - Run with strict blocking rules
#   make matching-relaxed            - Run with relaxed blocking rules
#   make splink CONFIG=path/to.yaml  - Run splink with custom config
#   make clean-match                 - Re-run matching from scratch
#   make deps                        - Install Python dependencies
#
# Config files are in splink_matching/configs/:
#   - strict.yaml   : Fewer blocking rules, faster, fewer false positives
#   - relaxed.yaml  : More blocking rules, catches more potential matches

.PHONY: deps intermediate splink downstream matching matching-strict matching-relaxed clean-match all

# Default config (empty = use built-in defaults)
CONFIG ?=

# Install Python dependencies for Splink
deps:
	pip install "splink[duckdb]" sqlalchemy psycopg2-binary pandas pyyaml pydantic

# Build intermediate cleaned models (prerequisite for matching)
intermediate:
	dbt build --select int_customers_cleaned int_sandwich_customers_cleaned

# Run Splink matching (writes to customer_matches table in PostgreSQL)
# Usage: make splink CONFIG=splink_matching/configs/relaxed.yaml
splink:
ifdef CONFIG
	python -m splink_matching.runner --config $(CONFIG)
else
	python -m splink_matching.runner
endif

# Build downstream summary and crosswalk models
downstream:
	dbt build --select customer_matches_summary customer_crosswalk

# Full matching pipeline: intermediate -> splink -> downstream
matching: intermediate splink downstream
	@echo "Matching pipeline complete!"

# Matching with strict config (high confidence only)
matching-strict: intermediate
	python -m splink_matching.runner --config splink_matching/configs/strict.yaml
	$(MAKE) downstream
	@echo "Strict matching pipeline complete!"

# Matching with relaxed config (catches more matches)
matching-relaxed: intermediate
	python -m splink_matching.runner --config splink_matching/configs/relaxed.yaml
	$(MAKE) downstream
	@echo "Relaxed matching pipeline complete!"

# Clean and re-run matching from scratch
clean-match:
	dbt build --select int_customers_cleaned int_sandwich_customers_cleaned --full-refresh
ifdef CONFIG
	python -m splink_matching.runner --config $(CONFIG)
else
	python -m splink_matching.runner
endif
	dbt build --select customer_matches_summary customer_crosswalk --full-refresh
	@echo "Clean matching pipeline complete!"

# Run everything
all: deps matching
