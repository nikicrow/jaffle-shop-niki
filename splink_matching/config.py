"""
Configuration classes for Splink matching.

Provides dataclasses for configuring blocking rules, comparison thresholds,
and overall matching settings. Designed for easy serialization and modification.
"""

from dataclasses import dataclass, field
from typing import Literal
from enum import Enum
from pathlib import Path
import json
import yaml


class Backend(Enum):
    """Supported Splink backends."""
    DUCKDB = "duckdb"
    SPARK = "spark"
    POSTGRES = "postgres"


@dataclass
class BlockingRule:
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

    def to_splink(self):
        """Convert to Splink block_on format."""
        from splink import block_on
        return block_on(*self.columns)


@dataclass
class ThresholdConfig:
    """
    Threshold configuration for match probability tiers.

    Attributes:
        definite_match: Minimum probability for definite match (Tier 1)
        highly_likely: Minimum probability for highly likely match (Tier 2)
        likely: Minimum probability for likely match (Tier 3)
        possible: Minimum probability for possible match (Tier 4)
        prediction_threshold: Minimum probability to include in results
    """
    definite_match: float = 0.95
    highly_likely: float = 0.85
    likely: float = 0.70
    possible: float = 0.50
    prediction_threshold: float = 0.20

    def get_tier_bins(self) -> list[float]:
        """Return bins for pandas cut operation."""
        return [0, self.possible, self.likely, self.highly_likely, self.definite_match, 1.0]

    def get_tier_labels(self) -> list[str]:
        """Return labels for pandas cut operation."""
        return ['5_unlikely', '4_possible', '3_likely', '2_highly_likely', '1_definite']


@dataclass
class MatchingConfig:
    """
    Main configuration class for customer matching.

    Centralizes all configurable parameters for the Splink matching process.
    Can be serialized to/from dict for storage and modification.

    Attributes:
        backend: Which Splink backend to use
        link_type: Type of linking operation
        blocking_rules: List of blocking rules for candidate generation
        thresholds: Threshold configuration for match tiers
        random_seed: Seed for reproducibility
        max_pairs_for_u: Maximum pairs for u probability estimation
        retain_intermediate_columns: Keep Splink calculation columns in output
    """
    backend: Backend = Backend.DUCKDB
    link_type: Literal["link_only", "dedupe_only", "link_and_dedupe"] = "link_and_dedupe"

    blocking_rules: list[BlockingRule] = field(default_factory=lambda: [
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
    ])

    thresholds: ThresholdConfig = field(default_factory=ThresholdConfig)

    random_seed: int = 42
    max_pairs_for_u: int = 1_000_000_000  # 1e9 for accurate u estimates
    retain_intermediate_columns: bool = True

    def get_enabled_blocking_rules(self) -> list[BlockingRule]:
        """Return only enabled blocking rules."""
        return [rule for rule in self.blocking_rules if rule.enabled]

    def to_splink_blocking_rules(self) -> list:
        """Convert enabled blocking rules to Splink format."""
        return [rule.to_splink() for rule in self.get_enabled_blocking_rules()]

    def to_dict(self) -> dict:
        """Serialize config to dictionary for storage."""
        return {
            "backend": self.backend.value,
            "link_type": self.link_type,
            "blocking_rules": [
                {
                    "columns": rule.columns,
                    "description": rule.description,
                    "enabled": rule.enabled
                }
                for rule in self.blocking_rules
            ],
            "thresholds": {
                "definite_match": self.thresholds.definite_match,
                "highly_likely": self.thresholds.highly_likely,
                "likely": self.thresholds.likely,
                "possible": self.thresholds.possible,
                "prediction_threshold": self.thresholds.prediction_threshold,
            },
            "random_seed": self.random_seed,
            "max_pairs_for_u": self.max_pairs_for_u,
            "retain_intermediate_columns": self.retain_intermediate_columns,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MatchingConfig":
        """Deserialize config from dictionary."""
        blocking_rules = [
            BlockingRule(
                columns=rule["columns"],
                description=rule.get("description", ""),
                enabled=rule.get("enabled", True)
            )
            for rule in data.get("blocking_rules", [])
        ]

        thresholds_data = data.get("thresholds", {})
        thresholds = ThresholdConfig(
            definite_match=thresholds_data.get("definite_match", 0.95),
            highly_likely=thresholds_data.get("highly_likely", 0.85),
            likely=thresholds_data.get("likely", 0.70),
            possible=thresholds_data.get("possible", 0.50),
            prediction_threshold=thresholds_data.get("prediction_threshold", 0.20),
        )

        return cls(
            backend=Backend(data.get("backend", "duckdb")),
            link_type=data.get("link_type", "link_and_dedupe"),
            blocking_rules=blocking_rules if blocking_rules else cls().blocking_rules,
            thresholds=thresholds,
            random_seed=data.get("random_seed", 42),
            max_pairs_for_u=data.get("max_pairs_for_u", 1_000_000),
            retain_intermediate_columns=data.get("retain_intermediate_columns", True),
        )

    @classmethod
    def from_file(cls, filepath: str | Path) -> "MatchingConfig":
        """
        Load config from a YAML or JSON file.

        Args:
            filepath: Path to config file (.yaml, .yml, or .json)

        Returns:
            MatchingConfig instance

        Example:
            config = MatchingConfig.from_file("configs/strict_blocking.yaml")
        """
        filepath = Path(filepath)

        if not filepath.exists():
            raise FileNotFoundError(f"Config file not found: {filepath}")

        content = filepath.read_text()

        if filepath.suffix in (".yaml", ".yml"):
            data = yaml.safe_load(content)
        elif filepath.suffix == ".json":
            data = json.loads(content)
        else:
            raise ValueError(f"Unsupported file format: {filepath.suffix}. Use .yaml, .yml, or .json")

        return cls.from_dict(data)

    def to_file(self, filepath: str | Path) -> None:
        """
        Save config to a YAML or JSON file.

        Args:
            filepath: Path to save config (.yaml, .yml, or .json)

        Example:
            config.to_file("configs/my_experiment.yaml")
        """
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        data = self.to_dict()

        if filepath.suffix in (".yaml", ".yml"):
            content = yaml.dump(data, default_flow_style=False, sort_keys=False)
        elif filepath.suffix == ".json":
            content = json.dumps(data, indent=2)
        else:
            raise ValueError(f"Unsupported file format: {filepath.suffix}. Use .yaml, .yml, or .json")

        filepath.write_text(content)
