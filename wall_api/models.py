"""
Django models for the Game of Thrones Wall Construction Simulation API.

This module defines the core data models for wall profiles, sections,
daily progress tracking, and team activities.
"""

from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from django.core.exceptions import ValidationError
from typing import List, Optional
import json


class WallProfile(models.Model):
    """Profile representing a wall configuration with sections and team settings."""

    name = models.CharField(max_length=255, blank=True, null=True)
    sections_data = models.TextField()
    num_teams = models.IntegerField(blank=True, null=True, help_text="Number of teams (null for unlimited)")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['created_at']),
            models.Index(fields=['num_teams']),
        ]

    def __str__(self) -> str:
        return f"Profile {self.id} - {self.name or 'Unnamed'}"

    def get_sections(self) -> List[int]:
        """Parse sections_data and return list of heights"""
        if not hasattr(self, '_cached_sections'):
            try:
                self._cached_sections = [int(h) for h in self.sections_data.split()]
            except (ValueError, AttributeError):
                self._cached_sections = []
        return self._cached_sections

    def save(self, *args, **kwargs) -> None:
        # Clear cache when sections_data changes
        if hasattr(self, '_cached_sections'):
            delattr(self, '_cached_sections')
        super().save(*args, **kwargs)

    def get_section_count(self) -> int:
        """Get total number of sections"""
        return len(self.get_sections())

    def clean(self) -> None:
        """Validate the model"""
        super().clean()
        if self.num_teams is not None and self.num_teams < 1:
            raise ValidationError({'num_teams': 'Number of teams must be positive or null'})


class WallSection(models.Model):
    """Individual section of a wall with height tracking."""

    profile = models.ForeignKey(WallProfile, on_delete=models.CASCADE, related_name='sections')
    initial_height = models.IntegerField(validators=[MinValueValidator(0), MaxValueValidator(30)])
    current_height = models.IntegerField(validators=[MinValueValidator(0), MaxValueValidator(30)])
    target_height = models.IntegerField(default=30, validators=[MinValueValidator(1), MaxValueValidator(30)])
    section_index = models.IntegerField()

    class Meta:
        unique_together = ('profile', 'section_index')
        ordering = ['section_index']

    def __str__(self) -> str:
        return f"Section {self.section_index} of Profile {self.profile.id}"

    def add_height(self, amount: int = 1) -> bool:
        """Add height to section, return True if target reached"""
        from django.db import transaction

        # Use select_for_update to lock the row for this transaction
        with transaction.atomic():
            section = WallSection.objects.select_for_update().get(pk=self.pk)
            if section.current_height < section.target_height:
                section.current_height = min(section.current_height + amount, section.target_height)
                section.save()
                # Update the current instance as well
                self.current_height = section.current_height
                return section.current_height >= section.target_height
            # If already at target, return True but don't modify
            return True

    def get_remaining_height(self) -> int:
        """Get remaining height needed"""
        return max(0, self.target_height - self.current_height)

    def is_completed(self) -> bool:
        """Check if section has reached target height"""
        return self.current_height >= self.target_height


class DailyProgress(models.Model):
    """Daily progress tracking for a wall profile."""

    profile = models.ForeignKey(WallProfile, on_delete=models.CASCADE, related_name='daily_progress')
    day = models.IntegerField()
    ice_used = models.IntegerField(default=0)
    sections_worked = models.IntegerField(default=0)
    sections_completed = models.IntegerField(default=0)
    active_teams = models.IntegerField(default=0)

    class Meta:
        unique_together = ('profile', 'day')
        ordering = ['profile_id', 'day']
        indexes = [
            models.Index(fields=['profile', 'day']),
            models.Index(fields=['day']),
        ]

    def __str__(self) -> str:
        return f"Day {self.day} - Profile {self.profile.id}"


class TeamActivity(models.Model):
    """Activity log for team actions during construction."""

    ACTIONS = [
        ('working', 'Working'),
        ('relieved', 'Relieved'),
    ]

    profile = models.ForeignKey(WallProfile, on_delete=models.CASCADE, related_name='team_activities')
    team_id = models.IntegerField()
    day = models.IntegerField()
    action = models.CharField(max_length=20, choices=ACTIONS)
    section = models.ForeignKey(
        WallSection,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activities'
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['profile', 'day']),
            models.Index(fields=['timestamp']),
        ]
        verbose_name_plural = "Team activities"

    def __str__(self) -> str:
        team_id = self.team_id if self.team_id is not None else 'Unknown'
        return f"Team {team_id} {self.action} on Day {self.day}"
