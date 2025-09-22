#!/usr/bin/env python
"""
Simple test for Django API
"""
import os
import sys
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'wall_project.settings')
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
django.setup()

from wall_api.services import WallSimulationService
from wall_api.models import WallProfile, DailyProgress
import json

def test_simulation():
    """Test simulation directly"""
    print("=== Testing Simulation Directly ===")

    # Test unlimited teams
    print("\n1. Unlimited teams:")
    profile1 = WallSimulationService.create_profile(
        name="Unlimited Test",
        sections_data="21 25 28 30",
        num_teams=None
    )
    print(f"   Profile ID: {profile1.id}")
    progress = DailyProgress.objects.filter(profile=profile1).count()
    print(f"   Days simulated: {progress}")

    # Test limited teams
    print("\n2. Limited teams (2):")
    profile2 = WallSimulationService.create_profile(
        name="Limited Test",
        sections_data="21 25 28 30",
        num_teams=2
    )
    print(f"   Profile ID: {profile2.id}")
    progress = DailyProgress.objects.filter(profile=profile2).count()
    print(f"   Days simulated: {progress}")

    # Test daily ice usage
    print("\n3. Daily ice usage:")
    from wall_api.services import CalculationService
    day1_data = CalculationService.get_daily_ice_usage(profile1, 1)
    print(f"   Day 1: {json.dumps(day1_data, indent=4)}")

    # Test cost overview
    print("\n4. Cost overview:")
    cost_data = CalculationService.get_profile_cost_overview(profile1)
    print(f"   Overview: {json.dumps(cost_data, indent=4)}")

    print("\n=== All tests completed successfully! ===")

if __name__ == '__main__':
    test_simulation()