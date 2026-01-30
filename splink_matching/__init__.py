"""
Splink Matching Package

A reusable, configurable package for probabilistic record linkage using Splink.
Designed for portability between local development (DuckDB) and production (Databricks/Spark).

Configuration uses Pydantic models for validation and YAML/JSON serialization.
"""

from splink_matching.config import MatchingConfig, BlockingRule, ThresholdConfig, Backend
from splink_matching.linker import CustomerLinker

__all__ = [
    "MatchingConfig",
    "BlockingRule",
    "ThresholdConfig",
    "Backend",
    "CustomerLinker",
]
