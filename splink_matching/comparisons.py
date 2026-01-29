"""
Comparison definitions for Splink matching.

Provides a library of pre-configured comparisons that can be mixed and matched
based on available data fields. Designed for reusability across different
matching scenarios.
"""

from typing import Any, Literal

from pydantic import BaseModel
import splink.comparison_library as cl


class ComparisonDefinition(BaseModel):
    """
    Wrapper for a Splink comparison with metadata.

    Attributes:
        name: Identifier for this comparison
        description: What this comparison measures
        comparison: The Splink comparison object (not validated by Pydantic)
        weight_hint: Expected relative importance (high/medium/low)
        enabled: Whether to include in matching
    """
    name: str
    description: str
    comparison: Any  # Splink comparison object - can't be validated
    weight_hint: Literal["high", "medium", "low"] = "medium"
    enabled: bool = True

    model_config = {
        "arbitrary_types_allowed": True,  # Allow Splink comparison objects
    }


class ComparisonLibrary:
    """
    Library of pre-configured comparisons for customer matching.

    Provides factory methods for creating comparison sets based on
    available fields. Comparisons can be enabled/disabled individually.

    Usage:
        library = ComparisonLibrary()
        comparisons = library.get_enabled_comparisons()
    """

    def __init__(self):
        """Initialize with default customer matching comparisons."""
        self._comparisons: list[ComparisonDefinition] = self._build_default_comparisons()

    def _build_default_comparisons(self) -> list[ComparisonDefinition]:
        """Build the default set of comparisons for customer matching."""
        return [
            # Date of Birth - highest confidence identifier
            ComparisonDefinition(
                name="dob",
                description="Date of birth comparison with date arithmetic",
                comparison=cl.DateOfBirthComparison(
                    "dob",
                    input_is_string=True,
                ),
                weight_hint="high",
            ),

            # Full email comparison
            ComparisonDefinition(
                name="email_full",
                description="Full email address with fuzzy matching",
                comparison=cl.EmailComparison("email_full"),
                weight_hint="high",
            ),

            # Email local part (username) - catches same person, different domain
            ComparisonDefinition(
                name="email_local_part",
                description="Email username portion with Jaro-Winkler similarity",
                comparison=cl.JaroWinklerAtThresholds(
                    "email_local_part",
                    score_threshold_or_thresholds=[0.95, 0.88],
                ),
                weight_hint="medium",
            ),

            # Last name with multiple similarity levels
            ComparisonDefinition(
                name="last_name",
                description="Last name with Jaro-Winkler at multiple thresholds",
                comparison=cl.JaroWinklerAtThresholds(
                    "last_name",
                    score_threshold_or_thresholds=[0.95, 0.90, 0.80],
                ),
                weight_hint="high",
            ),

            # First name with multiple similarity levels
            ComparisonDefinition(
                name="first_name",
                description="First name with Jaro-Winkler at multiple thresholds",
                comparison=cl.JaroWinklerAtThresholds(
                    "first_name",
                    score_threshold_or_thresholds=[0.95, 0.90, 0.80],
                ),
                weight_hint="high",
            ),

            # Birth year as fallback when full DOB doesn't match
            ComparisonDefinition(
                name="dob_year",
                description="Birth year exact match",
                comparison=cl.ExactMatch("dob_year"),
                weight_hint="low",
            ),
        ]

    @property
    def comparisons(self) -> list[ComparisonDefinition]:
        """Get all comparison definitions."""
        return self._comparisons

    def get_comparison_by_name(self, name: str) -> ComparisonDefinition | None:
        """Get a specific comparison by name."""
        for comp in self._comparisons:
            if comp.name == name:
                return comp
        return None

    def enable_comparison(self, name: str) -> None:
        """Enable a comparison by name."""
        comp = self.get_comparison_by_name(name)
        if comp:
            comp.enabled = True

    def disable_comparison(self, name: str) -> None:
        """Disable a comparison by name."""
        comp = self.get_comparison_by_name(name)
        if comp:
            comp.enabled = False

    def get_enabled_comparisons(self) -> list[Any]:
        """Get list of enabled Splink comparison objects."""
        return [
            comp.comparison
            for comp in self._comparisons
            if comp.enabled
        ]

    def add_comparison(self, definition: ComparisonDefinition) -> None:
        """Add a custom comparison to the library."""
        self._comparisons.append(definition)

    def remove_comparison(self, name: str) -> None:
        """Remove a comparison by name."""
        self._comparisons = [
            comp for comp in self._comparisons
            if comp.name != name
        ]

    def list_comparisons(self) -> list[dict]:
        """List all comparisons with their status."""
        return [
            comp.model_dump(exclude={"comparison"})
            for comp in self._comparisons
        ]

    @classmethod
    def minimal(cls) -> "ComparisonLibrary":
        """
        Create a minimal comparison library for quick testing.

        Uses only exact matches - faster but less fuzzy matching capability.
        """
        library = cls()
        # Disable fuzzy comparisons, keep only essential ones
        library.disable_comparison("email_local_part")
        library.disable_comparison("dob_year")
        return library

    @classmethod
    def comprehensive(cls) -> "ComparisonLibrary":
        """
        Create a comprehensive comparison library with all features enabled.

        Best recall but slower performance.
        """
        library = cls()
        # Ensure all comparisons are enabled
        for comp in library.comparisons:
            comp.enabled = True
        return library
