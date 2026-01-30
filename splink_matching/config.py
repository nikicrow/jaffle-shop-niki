"""
Configuration classes for Splink matching.

Provides Pydantic models for configuring blocking rules, comparison thresholds,
and overall matching settings. Supports YAML/JSON serialization out of the box.
"""

from typing import Literal
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field, field_validator
import yaml


class Backend(str, Enum):
    """Supported Splink backends."""
    DUCKDB = "duckdb"
    SPARK = "spark"
    POSTGRES = "postgres"


class BlockingRule(BaseModel):
    """
    Defines a blocking rule for candidate pair generation.

    Blocking rules determine which record pairs are compared. Multiple rules
    are combined as OR conditions - a pair is compared if it matches ANY rule.

    Attributes:
        columns: List of column names to block on (exact match required)
        description: Human-readable description of what this rule catches
        enabled: Whether this rule is active

    Example:
        BlockingRule(
            columns=["dob", "last_name"],
            description="Same DOB and last name"
        )
    """
    columns: list[str]
    description: str = ""
    enabled: bool = True

    @field_validator('columns')
    @classmethod
    def columns_not_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError('columns must not be empty')
        return v

    def to_splink(self):
        """Convert to Splink block_on format."""
        from splink import block_on
        return block_on(*self.columns)


class TrainingMethod(str, Enum):
    """Supported training methods for m probability estimation."""
    EXPECTATION_MAXIMISATION = "expectation_maximisation"
    TWO_DATASET_LABEL_PROPAGATION = "two_dataset_label_propagation"


class TrainingStep(BaseModel):
    """
    Defines a single training step for m probability estimation.

    Attributes:
        method: Training algorithm to use
        blocking_columns: Columns to block on during training
        description: Human-readable description
        enabled: Whether this step is active

    Example:
        TrainingStep(
            method="expectation_maximisation",
            blocking_columns=["email_local_part"],
            description="Block on email to train name/DOB comparisons"
        )
    """
    method: TrainingMethod = TrainingMethod.EXPECTATION_MAXIMISATION
    blocking_columns: list[str]
    description: str = ""
    enabled: bool = True

    @field_validator('blocking_columns')
    @classmethod
    def columns_not_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError('blocking_columns must not be empty')
        return v

    def to_splink_blocking_rule(self):
        """Convert to Splink block_on format."""
        from splink import block_on
        return block_on(*self.blocking_columns)


def _default_training_steps() -> list[TrainingStep]:
    """Default training steps for customer matching."""
    return [
        TrainingStep(
            method=TrainingMethod.EXPECTATION_MAXIMISATION,
            blocking_columns=["email_local_part"],
            description="Block on email - trains DOB and name comparisons"
        ),
        TrainingStep(
            method=TrainingMethod.EXPECTATION_MAXIMISATION,
            blocking_columns=["first_name", "last_name"],
            description="Block on full name - trains email and DOB comparisons"
        ),
    ]


class ThresholdConfig(BaseModel):
    """
    Threshold configuration for match probability tiers.

    Attributes:
        definite_match: Minimum probability for definite match (Tier 1)
        highly_likely: Minimum probability for highly likely match (Tier 2)
        likely: Minimum probability for likely match (Tier 3)
        possible: Minimum probability for possible match (Tier 4)
        prediction_threshold: Minimum probability to include in results
    """
    definite_match: float = Field(default=0.95, ge=0.0, le=1.0)
    highly_likely: float = Field(default=0.85, ge=0.0, le=1.0)
    likely: float = Field(default=0.70, ge=0.0, le=1.0)
    possible: float = Field(default=0.50, ge=0.0, le=1.0)
    prediction_threshold: float = Field(default=0.20, ge=0.0, le=1.0)

    def get_tier_bins(self) -> list[float]:
        """Return bins for pandas cut operation."""
        return [0, self.possible, self.likely, self.highly_likely, self.definite_match, 1.0]

    def get_tier_labels(self) -> list[str]:
        """Return labels for pandas cut operation."""
        return ['5_unlikely', '4_possible', '3_likely', '2_highly_likely', '1_definite']


def _default_blocking_rules() -> list[BlockingRule]:
    """Default blocking rules for customer matching."""
    return [
        BlockingRule(
            columns=["dob", "first_name", "last_name"],
            description="Exact DOB + both names (high confidence)"
        ),
        BlockingRule(
            columns=["email_local_part"],
            description="Exact email username match"
        ),
        BlockingRule(
            columns=["dob", "last_name"],
            description="Exact DOB + last name"
        ),
        BlockingRule(
            columns=["first_name", "last_name", "dob_year"],
            description="Both names + birth year"
        ),
    ]


class MatchingConfig(BaseModel):
    """
    Main configuration class for customer matching.

    Centralizes all configurable parameters for the Splink matching process.
    Supports YAML/JSON serialization via Pydantic.

    Attributes:
        backend: Which Splink backend to use
        link_type: Type of linking operation
        blocking_rules: List of blocking rules for candidate generation
        training_steps: List of training steps for m probability estimation
        thresholds: Threshold configuration for match tiers
        random_seed: Seed for reproducibility
        max_pairs_for_u: Maximum pairs for u probability estimation
        retain_intermediate_columns: Keep Splink calculation columns in output
    """
    backend: Backend = Backend.DUCKDB
    link_type: Literal["link_only", "dedupe_only", "link_and_dedupe"] = "link_and_dedupe"
    blocking_rules: list[BlockingRule] = Field(default_factory=_default_blocking_rules)
    training_steps: list[TrainingStep] = Field(default_factory=_default_training_steps)
    thresholds: ThresholdConfig = Field(default_factory=ThresholdConfig)
    random_seed: int = Field(default=42, ge=0)
    max_pairs_for_u: int = Field(default=1_000_000_000, ge=1)  # 1e9 for accurate u estimates
    retain_intermediate_columns: bool = True

    model_config = {
        "use_enum_values": True,  # Serialize enums as their values
    }

    def get_enabled_blocking_rules(self) -> list[BlockingRule]:
        """Return only enabled blocking rules."""
        return [rule for rule in self.blocking_rules if rule.enabled]

    def get_enabled_training_steps(self) -> list[TrainingStep]:
        """Return only enabled training steps."""
        return [step for step in self.training_steps if step.enabled]

    def to_splink_blocking_rules(self) -> list:
        """Convert enabled blocking rules to Splink format."""
        return [rule.to_splink() for rule in self.get_enabled_blocking_rules()]

    @classmethod
    def from_file(cls, filepath: str | Path) -> "MatchingConfig":
        """Load config from a YAML or JSON file."""
        filepath = Path(filepath)
        content = filepath.read_text()

        if filepath.suffix in (".yaml", ".yml"):
            return cls.model_validate(yaml.safe_load(content))
        elif filepath.suffix == ".json":
            return cls.model_validate_json(content)
        else:
            raise ValueError(f"Unsupported file format: {filepath.suffix}")

