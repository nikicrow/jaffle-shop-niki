# Makefile for Jaffle Shop Customer Matching Pipeline
#
# Usage:
#   make matching      - Run the full matching pipeline
#   make clean-match   - Re-run matching from scratch
#   make deps          - Install Python dependencies

.PHONY: deps intermediate matching downstream clean-match all

# Install Python dependencies for Splink
deps:
	pip install "splink[duckdb]" sqlalchemy psycopg2-binary pandas

# Build intermediate cleaned models (prerequisite for matching)
intermediate:
	dbt build --select int_customers_cleaned int_sandwich_customers_cleaned

# Run Splink matching (writes to customer_matches table in PostgreSQL)
splink:
	python -m splink_matching.runner

# Build downstream summary and crosswalk models
downstream:
	dbt build --select customer_matches_summary customer_crosswalk

# Full matching pipeline: intermediate -> splink -> downstream
matching: intermediate splink downstream
	@echo "Matching pipeline complete!"

# Clean and re-run matching from scratch
clean-match:
	dbt build --select int_customers_cleaned int_sandwich_customers_cleaned --full-refresh
	python -m splink_matching.runner
	dbt build --select customer_matches_summary customer_crosswalk --full-refresh
	@echo "Clean matching pipeline complete!"

# Run everything
all: deps matching
