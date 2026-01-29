"""
Splink Matching Package

A reusable, configurable package for probabilistic record linkage using Splink.
Designed for portability between local development (DuckDB) and production (Databricks/Spark).

Configuration uses Pydantic models for validation and YAML/JSON serialization.
"""

from splink_matching.config import MatchingConfig, BlockingRule, ThresholdConfig, Backend
from splink_matching.comparisons import ComparisonLibrary, ComparisonDefinition
from splink_matching.linker import CustomerLinker

__all__ = [
    # Config
    "MatchingConfig",
    "BlockingRule",
    "ThresholdConfig",
    "Backend",
    # Comparisons
    "ComparisonLibrary",
    "ComparisonDefinition",
    # Linker
    "CustomerLinker",
]
