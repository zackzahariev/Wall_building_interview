from django.core.management.base import BaseCommand
from wall_api.services import WallSimulationService
from wall_api.models import WallProfile, DailyProgress


class Command(BaseCommand):
    help = 'Test wall construction simulation'

    def add_arguments(self, parser):
        parser.add_argument('--teams', type=int, help='Number of teams (null for unlimited)')
        parser.add_argument('--sections', nargs='+', type=int, default=[21, 25, 28, 30],
                            help='Space-separated list of initial heights')

    def handle(self, *args, **options):
        teams = options.get('teams')
        sections = options.get('sections')

        self.stdout.write(f"Creating profile with sections: {sections}")
        self.stdout.write(f"Number of teams: {teams if teams else 'unlimited'}")

        # Convert sections to string
        sections_data = ' '.join(map(str, sections))

        try:
            # Create profile
            profile = WallSimulationService.create_profile(
                name="Test Simulation",
                sections_data=sections_data,
                num_teams=teams
            )

            self.stdout.write(self.style.SUCCESS(f"\nProfile created with ID: {profile.id}"))

            # Show simulation results
            self.stdout.write("\n=== Simulation Results ===")
            progress_records = DailyProgress.objects.filter(profile=profile).order_by('day')

            total_ice = 0
            total_cost = 0

            for record in progress_records:
                total_ice += record.ice_used
                daily_cost = record.ice_used * 1900
                total_cost += daily_cost

                self.stdout.write(
                    f"Day {record.day}: "
                    f"Ice={record.ice_used:,} yd³, "
                    f"Cost={daily_cost:,} GD, "
                    f"Sections worked={record.sections_worked}, "
                    f"Completed={record.sections_completed}, "
                    f"Active teams={record.active_teams}"
                )

            self.stdout.write(f"\n=== Summary ===")
            self.stdout.write(f"Total ice used: {total_ice:,} cubic yards")
            self.stdout.write(f"Total cost: {total_cost:,} Gold Dragons")
            self.stdout.write(f"Construction days: {len(progress_records)}")

            # Show final section heights
            self.stdout.write("\n=== Final Section Heights ===")
            for section in profile.sections.all():
                remaining = section.get_remaining_height()
                status = "✓ Complete" if remaining == 0 else f"({remaining} ft remaining)"
                self.stdout.write(f"  Section {section.section_index}: {section.current_height}/30 ft {status}")

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error: {e}"))