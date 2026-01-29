"""
Orchestration script for running customer matching.

Handles data loading from PostgreSQL, running the Splink matching,
and writing results back to the database.

Can be run standalone or imported into other contexts (e.g., Databricks).
"""

import os
import logging
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text

from splink_matching.config import MatchingConfig, Backend
from splink_matching.comparisons import ComparisonLibrary
from splink_matching.linker import CustomerLinker


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MatchingRunner:
    """
    Orchestrates the end-to-end matching process.

    Handles:
    - Loading data from source (PostgreSQL or Spark)
    - Running the Splink matching
    - Writing results to destination
    - Generating summary statistics

    Usage:
        runner = MatchingRunner.from_postgres(connection_string)
        results = runner.run()
        runner.write_results(results)
    """

    def __init__(
        self,
        config: MatchingConfig | None = None,
        comparison_library: ComparisonLibrary | None = None,
    ):
        """
        Initialize the runner.

        Args:
            config: Matching configuration
            comparison_library: Comparison library
        """
        self.config = config or MatchingConfig()
        self.comparison_library = comparison_library or ComparisonLibrary()
        self._engine = None
        self._spark = None

    @classmethod
    def from_postgres(
        cls,
        connection_string: str | None = None,
        config: MatchingConfig | None = None,
    ) -> "MatchingRunner":
        """
        Create a runner configured for PostgreSQL source.

        Args:
            connection_string: PostgreSQL connection string.
                Defaults to environment variable DATABASE_URL or
                postgresql://postgres:postgres@localhost:5432/jaffle_shop
            config: Optional matching configuration

        Returns:
            Configured MatchingRunner instance
        """
        config = config or MatchingConfig(backend=Backend.DUCKDB)

        runner = cls(config=config)
        runner._engine = create_engine(
            connection_string
            or os.environ.get("DATABASE_URL")
            or "postgresql://postgres:Ember1808@localhost:5432/jaffle_shop"
        )
        return runner

    @classmethod
    def from_spark(
        cls,
        spark_session: Any,
        config: MatchingConfig | None = None,
    ) -> "MatchingRunner":
        """
        Create a runner configured for Spark source (Databricks).

        Args:
            spark_session: Active SparkSession
            config: Optional matching configuration

        Returns:
            Configured MatchingRunner instance
        """
        config = config or MatchingConfig(backend=Backend.SPARK)

        runner = cls(config=config)
        runner._spark = spark_session
        return runner

    def load_data(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Load cleaned customer data from source.

        Returns:
            Tuple of (jaffle_df, sandwich_df)
        """
        if self._engine is not None:
            return self._load_from_postgres()
        elif self._spark is not None:
            return self._load_from_spark()
        else:
            raise RuntimeError("No data source configured. Use from_postgres() or from_spark().")

    def _load_from_postgres(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Load data from PostgreSQL."""
        logger.info("Loading data from PostgreSQL...")

        jaffle_query = "SELECT * FROM public.int_customers_cleaned"
        sandwich_query = "SELECT * FROM public.int_sandwich_customers_cleaned"

        with self._engine.connect() as conn:
            jaffle_df = pd.read_sql(jaffle_query, conn)
            sandwich_df = pd.read_sql(sandwich_query, conn)

        # Convert date columns to string for Splink compatibility
        # Splink's DateOfBirthComparison expects VARCHAR string input
        for df in [jaffle_df, sandwich_df]:
            if 'dob' in df.columns:
                # Convert to string format YYYY-MM-DD, handling NaT/None
                df['dob'] = pd.to_datetime(df['dob']).dt.strftime('%Y-%m-%d')
                # Replace 'NaT' strings with None
                df.loc[df['dob'] == 'NaT', 'dob'] = None

        logger.info(f"Loaded {len(jaffle_df)} Jaffle customers, {len(sandwich_df)} Sandwich customers")
        return jaffle_df, sandwich_df

    def _load_from_spark(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Load data from Spark tables."""
        logger.info("Loading data from Spark...")

        # Assumes tables exist in the current catalog/schema
        jaffle_df = self._spark.table("int_customers_cleaned").toPandas()
        sandwich_df = self._spark.table("int_sandwich_customers_cleaned").toPandas()

        logger.info(f"Loaded {len(jaffle_df)} Jaffle customers, {len(sandwich_df)} Sandwich customers")
        return jaffle_df, sandwich_df

    def run(self) -> pd.DataFrame:
        """
        Execute the full matching pipeline.

        Returns:
            DataFrame with match results including confidence tiers
        """
        # Load data
        jaffle_df, sandwich_df = self.load_data()

        # Initialize and fit linker
        logger.info("Initializing Splink linker...")
        linker = CustomerLinker(
            config=self.config,
            comparison_library=self.comparison_library,
        )

        logger.info("Training model...")
        linker.fit(jaffle_df, sandwich_df)

        # Generate predictions
        logger.info("Generating predictions...")
        results = linker.predict_with_tiers()

        logger.info(f"Found {len(results)} potential matches")
        self._log_summary(results)

        # Store linker for visualization access
        self._linker = linker

        return results

    def _log_summary(self, results: pd.DataFrame) -> None:
        """Log summary statistics of results."""
        if results.empty:
            logger.info("No matches found above threshold")
            return

        # Summary by confidence tier
        tier_summary = results['confidence_tier'].value_counts().sort_index()
        logger.info("Matches by confidence tier:")
        for tier, count in tier_summary.items():
            logger.info(f"  {tier}: {count}")

        # Summary by match type
        type_summary = results['match_type'].value_counts()
        logger.info("Matches by type:")
        for match_type, count in type_summary.items():
            logger.info(f"  {match_type}: {count}")

    def write_results(
        self,
        results: pd.DataFrame,
        table_name: str = "customer_matches",
        if_exists: str = "replace",
    ) -> None:
        """
        Write results to destination.

        Args:
            results: DataFrame with match results
            table_name: Target table name
            if_exists: How to handle existing table ('replace', 'append', 'fail')
        """
        if self._engine is not None:
            self._write_to_postgres(results, table_name, if_exists)
        elif self._spark is not None:
            self._write_to_spark(results, table_name)
        else:
            raise RuntimeError("No data source configured.")

    def _write_to_postgres(
        self,
        results: pd.DataFrame,
        table_name: str,
        if_exists: str,
    ) -> None:
        """Write results to PostgreSQL."""
        logger.info(f"Writing {len(results)} results to PostgreSQL table '{table_name}'...")

        # Select and order columns for output
        output_columns = self._get_output_columns(results)
        output_df = results[output_columns].copy()

        output_df.to_sql(
            table_name,
            self._engine,
            schema="public",
            if_exists=if_exists,
            index=False,
        )
        logger.info(f"Successfully wrote results to {table_name}")

    def _write_to_spark(self, results: pd.DataFrame, table_name: str) -> None:
        """Write results to Spark table."""
        logger.info(f"Writing {len(results)} results to Spark table '{table_name}'...")

        output_columns = self._get_output_columns(results)
        output_df = results[output_columns].copy()

        spark_df = self._spark.createDataFrame(output_df)
        spark_df.write.mode("overwrite").saveAsTable(table_name)
        logger.info(f"Successfully wrote results to {table_name}")

    def _get_output_columns(self, results: pd.DataFrame) -> list[str]:
        """Get ordered list of output columns."""
        # Core identification columns
        core_columns = [
            'unique_id_l', 'unique_id_r',
            'source_customer_id_l', 'source_customer_id_r',
        ]

        # Comparison columns (if present)
        comparison_columns = [
            'first_name_l', 'first_name_r',
            'last_name_l', 'last_name_r',
            'email_full_l', 'email_full_r',
            'dob_l', 'dob_r',
        ]

        # Result columns
        result_columns = [
            'match_weight', 'match_probability',
            'confidence_tier', 'match_type',
        ]

        # Filter to columns that exist in results
        all_desired = core_columns + comparison_columns + result_columns
        return [col for col in all_desired if col in results.columns]

    def get_linker(self) -> CustomerLinker:
        """Get the trained linker for visualization."""
        if not hasattr(self, '_linker'):
            raise RuntimeError("No linker available. Call run() first.")
        return self._linker


def main():
    """
    Main entry point for command-line execution.

    Usage:
        python -m splink_matching.runner
        python -m splink_matching.runner --config splink_matching/configs/relaxed.yaml
    """
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Run customer matching")
    parser.add_argument(
        "--connection-string",
        default=None,
        help="PostgreSQL connection string",
    )
    parser.add_argument(
        "--output-table",
        default="customer_matches",
        help="Output table name",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to config file (YAML or JSON). Overrides --threshold if provided.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Minimum match probability threshold (ignored if --config is provided)",
    )
    args = parser.parse_args()

    # Load config from file or use defaults
    if args.config:
        config_path = Path(args.config)
        if not config_path.exists():
            print(f"Error: Config file not found: {args.config}")
            return 1
        config = MatchingConfig.from_file(config_path)
        logger.info(f"Loaded config from {args.config}")
    else:
        config = MatchingConfig()
        # Apply threshold override if provided
        if args.threshold is not None:
            config.thresholds.prediction_threshold = args.threshold

    runner = MatchingRunner.from_postgres(
        connection_string=args.connection_string,
        config=config,
    )

    results = runner.run()
    runner.write_results(results, table_name=args.output_table)

    print(f"\nMatching complete! Results written to '{args.output_table}'")
    print(f"Total matches: {len(results)}")


if __name__ == "__main__":
    main()
