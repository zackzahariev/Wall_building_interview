"""
Data validation utilities for the Game of Thrones Wall Construction Simulation API.

This module contains validation logic for wall sections, configuration data,
and other input validation requirements.
"""

from django.core.exceptions import ValidationError
from typing import List


MAX_SECTIONS_PER_PROFILE = 2000


class SectionDataValidator:
    """Validator for wall sections data."""

    @staticmethod
    def validate_sections_data(sections_data: str) -> List[int]:
        """Validate and parse sections data string."""
        if not sections_data or not sections_data.strip():
            raise ValidationError("Sections data cannot be empty")

        heights = sections_data.split()
        if len(heights) > MAX_SECTIONS_PER_PROFILE:
            raise ValidationError(f"Maximum {MAX_SECTIONS_PER_PROFILE} sections allowed")

        validated_heights = []
        for height_str in heights:
            try:
                height = int(height_str)
                if not 0 <= height <= 30:
                    raise ValidationError(f"Height {height} must be between 0 and 30")
                validated_heights.append(height)
            except ValueError:
                raise ValidationError("All heights must be integers")

        return validated_heights