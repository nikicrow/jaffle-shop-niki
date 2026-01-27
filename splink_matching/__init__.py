"""
Splink Matching Package

A reusable, configurable package for probabilistic record linkage using Splink.
Designed for portability between local development (DuckDB) and production (Databricks/Spark).
"""

from splink_matching.config import MatchingConfig, BlockingRule
from splink_matching.comparisons import ComparisonLibrary
from splink_matching.linker import CustomerLinker

__all__ = [
    "MatchingConfig",
    "BlockingRule",
    "ComparisonLibrary",
    "CustomerLinker",
]
