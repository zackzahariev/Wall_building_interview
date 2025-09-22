from django.contrib import admin
from .models import WallProfile, WallSection, DailyProgress, TeamActivity


@admin.register(WallProfile)
class WallProfileAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'num_teams', 'section_count', 'created_at', 'updated_at']
    list_filter = ['num_teams', 'created_at']
    search_fields = ['name', 'sections_data']
    readonly_fields = ['created_at', 'updated_at']

    def section_count(self, obj):
        return obj.get_section_count()


@admin.register(WallSection)
class WallSectionAdmin(admin.ModelAdmin):
    list_display = ['id', 'profile', 'section_index', 'initial_height', 'current_height', 'target_height', 'is_completed']
    list_filter = ['profile', 'target_height']
    search_fields = ['profile__name']


@admin.register(DailyProgress)
class DailyProgressAdmin(admin.ModelAdmin):
    list_display = ['profile', 'day', 'ice_used', 'sections_worked', 'sections_completed', 'active_teams']
    list_filter = ['profile', 'day']
    ordering = ['-profile', '-day']


@admin.register(TeamActivity)
class TeamActivityAdmin(admin.ModelAdmin):
    list_display = ['profile', 'team_id', 'day', 'action', 'section_id', 'timestamp']
    list_filter = ['profile', 'action', 'day']
    search_fields = ['profile__name']
    ordering = ['-timestamp']
