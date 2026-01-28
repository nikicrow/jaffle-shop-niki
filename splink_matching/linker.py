"""
Core Linker wrapper class for customer matching.

Provides a high-level interface to Splink that abstracts backend differences
and provides consistent methods for training and prediction.
"""

from typing import Any
import pandas as pd

from splink import Linker, SettingsCreator
from splink import block_on

from splink_matching.config import MatchingConfig, Backend
from splink_matching.comparisons import ComparisonLibrary


class CustomerLinker:
    """
    High-level wrapper for Splink customer matching.

    Abstracts backend differences (DuckDB vs Spark) and provides a consistent
    interface for training models and generating predictions.

    Attributes:
        config: Matching configuration
        comparison_library: Library of comparison definitions
        linker: Underlying Splink Linker instance (created on fit)

    Usage:
        config = MatchingConfig()
        matcher = CustomerLinker(config)
        matcher.fit(jaffle_df, sandwich_df)
        results = matcher.predict()
    """

    def __init__(
        self,
        config: MatchingConfig | None = None,
        comparison_library: ComparisonLibrary | None = None,
    ):
        """
        Initialize the CustomerLinker.

        Args:
            config: Matching configuration. Defaults to MatchingConfig().
            comparison_library: Comparison library. Defaults to ComparisonLibrary().
        """
        self.config = config or MatchingConfig()
        self.comparison_library = comparison_library or ComparisonLibrary()
        self.linker: Linker | None = None
        self._is_trained = False

    def _get_db_api(self) -> Any:
        """Get the appropriate Splink database API based on config."""
        if self.config.backend == Backend.DUCKDB:
            from splink import DuckDBAPI
            return DuckDBAPI()

        elif self.config.backend == Backend.SPARK:
            from splink import SparkAPI
            # Spark session should be passed in or retrieved from context
            # In Databricks, spark is available globally
            try:
                from pyspark.sql import SparkSession
                spark = SparkSession.builder.getOrCreate()
                return SparkAPI(spark_session=spark)
            except ImportError:
                raise ImportError(
                    "PySpark not available. Install pyspark or use DuckDB backend."
                )

        elif self.config.backend == Backend.POSTGRES:
            raise NotImplementedError(
                "Postgres backend has limited fuzzy string support. "
                "Use DuckDB for local development."
            )

        else:
            raise ValueError(f"Unknown backend: {self.config.backend}")

    def _build_settings(self) -> SettingsCreator:
        """Build Splink settings from config and comparison library."""
        return SettingsCreator(
            link_type=self.config.link_type,
            comparisons=self.comparison_library.get_enabled_comparisons(),
            blocking_rules_to_generate_predictions=self.config.to_splink_blocking_rules(),
            retain_intermediate_calculation_columns=self.config.retain_intermediate_columns,
        )

    def fit(
        self,
        df_left: pd.DataFrame,
        df_right: pd.DataFrame,
        left_alias: str = "jaffle",
        right_alias: str = "sandwich",
    ) -> "CustomerLinker":
        """
        Fit the matching model on two datasets.

        Initializes the Splink linker and trains m/u probabilities using
        expectation maximisation.

        Args:
            df_left: First dataset (e.g., Jaffle customers)
            df_right: Second dataset (e.g., Sandwich customers)
            left_alias: Alias for first dataset in output
            right_alias: Alias for second dataset in output

        Returns:
            self for method chaining
        """
        db_api = self._get_db_api()
        settings = self._build_settings()

        self.linker = Linker(
            [df_left, df_right],
            settings,
            db_api,
            input_table_aliases=[left_alias, right_alias],
        )

        self._train()
        return self

    def _train(self) -> None:
        """Train the model's m and u probabilities.

        Uses multiple training blocks to estimate m probabilities for different
        comparison columns. Each block fixes certain columns (used in the block)
        and allows training of the others.

        Training strategy:
        1. Block on email_local_part -> trains DOB, names (strongest signal)
        2. Block on first_name + last_name -> trains email, dob (name matches)

        Note: Blocking on first_name + last_name + dob returns zero pairs in this
        dataset, indicating the two customer bases have no exact triple matches.
        """
        if self.linker is None:
            raise RuntimeError("Linker not initialized. Call fit() first.")

        # Step 1: Estimate u probabilities using random sampling
        self.linker.training.estimate_u_using_random_sampling(
            max_pairs=self.config.max_pairs_for_u
        )

        # Step 2: Estimate m probabilities using EM algorithm

        # Block on email - strongest signal for true matches
        # Trains: dob, last_name, first_name, dob_year
        self.linker.training.estimate_parameters_using_expectation_maximisation(
            block_on("email_local_part")
        )

        # Block on full name - finds same-name records to train email comparisons
        # Trains: email_full, email_local_part, dob, dob_year
        self.linker.training.estimate_parameters_using_expectation_maximisation(
            block_on("first_name", "last_name")
        )

        self._is_trained = True

    def predict(self) -> pd.DataFrame:
        """
        Generate match predictions.

        Returns:
            DataFrame with match pairs and probabilities
        """
        if self.linker is None or not self._is_trained:
            raise RuntimeError("Model not trained. Call fit() first.")

        predictions = self.linker.inference.predict(
            threshold_match_probability=self.config.thresholds.prediction_threshold
        )

        return predictions.as_pandas_dataframe()

    def predict_with_tiers(self) -> pd.DataFrame:
        """
        Generate predictions with confidence tiers and match type classification.

        Returns:
            DataFrame with match pairs, probabilities, tiers, and match types
        """
        results_df = self.predict()

        if results_df.empty:
            return results_df

        # Add confidence tier
        results_df['confidence_tier'] = pd.cut(
            results_df['match_probability'],
            bins=self.config.thresholds.get_tier_bins(),
            labels=self.config.thresholds.get_tier_labels(),
        )

        # Add match type classification
        results_df['match_type'] = results_df.apply(
            self._classify_match_type, axis=1
        )

        return results_df

    @staticmethod
    def _classify_match_type(row: pd.Series) -> str:
        """Classify match as cross-source or within-source duplicate."""
        unique_id_l = str(row.get('unique_id_l', ''))
        unique_id_r = str(row.get('unique_id_r', ''))

        left_source = unique_id_l.split('_')[0] if '_' in unique_id_l else 'unknown'
        right_source = unique_id_r.split('_')[0] if '_' in unique_id_r else 'unknown'

        if left_source != right_source:
            return 'cross_source'
        elif left_source == 'jaffle':
            return 'jaffle_duplicate'
        elif left_source == 'sandwich':
            return 'sandwich_duplicate'
        else:
            return 'unknown'

    def get_match_weights_chart(self):
        """Generate match weights visualization."""
        if self.linker is None:
            raise RuntimeError("Linker not initialized. Call fit() first.")
        return self.linker.visualisations.match_weights_chart()

    def get_m_u_parameters_chart(self):
        """Generate m/u parameters visualization."""
        if self.linker is None:
            raise RuntimeError("Linker not initialized. Call fit() first.")
        return self.linker.visualisations.m_u_parameters_chart()

    def get_comparison_viewer(self, predictions_df: pd.DataFrame, output_path: str):
        """Generate comparison viewer dashboard."""
        if self.linker is None:
            raise RuntimeError("Linker not initialized. Call fit() first.")
        self.linker.visualisations.comparison_viewer_dashboard(
            predictions_df, output_path, overwrite=True
        )

    @property
    def is_trained(self) -> bool:
        """Check if model has been trained."""
        return self._is_trained
