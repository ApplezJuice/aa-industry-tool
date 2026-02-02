"""
Management command to sync Bill of Materials for all blueprints
"""

# Standard Library
import logging
from time import sleep

# Django
from django.core.management.base import BaseCommand, CommandError

# AA Industry Tool
from industry_tool.models import Blueprint
from industry_tool.services import BOMService

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Sync BOM data for all blueprints"""

    help = "Sync Bill of Materials data for all blueprints from EVE Cookbook API"

    def add_arguments(self, parser):
        """Add command arguments"""
        parser.add_argument(
            "--delay",
            type=float,
            default=0.5,
            help="Delay between API requests in seconds (default: 0.5)",
        )
        parser.add_argument(
            "--blueprint-id",
            type=int,
            help="Sync BOM for a specific blueprint ID",
        )
        parser.add_argument(
            "--skip-existing",
            action="store_true",
            help="Skip blueprints that already have materials",
        )
        parser.add_argument(
            "--no-sleep",
            action="store_true",
            help="Don't sleep between requests (faster but may hit rate limits)",
        )

    def handle(self, *args, **options):
        """Execute command"""
        delay = options["delay"] if not options.get("no_sleep") else 0
        blueprint_id = options.get("blueprint_id")
        skip_existing = options.get("skip_existing")

        self.stdout.write("Starting BOM sync...")
        self.stdout.write(f"Delay between requests: {delay}s")

        # Get blueprints to process
        if blueprint_id:
            blueprints = Blueprint.objects.filter(id=blueprint_id)
            if not blueprints.exists():
                raise CommandError(f"Blueprint with ID {blueprint_id} not found")
        else:
            blueprints = Blueprint.objects.all()

        if skip_existing:
            blueprints = blueprints.filter(materials__isnull=True).distinct()
            self.stdout.write(f"Processing {blueprints.count()} blueprints without materials...")
        else:
            self.stdout.write(f"Processing {blueprints.count()} blueprints...")

        service = BOMService()
        success_count = 0
        error_count = 0
        skip_count = 0

        for idx, blueprint in enumerate(blueprints, 1):
            try:
                self.stdout.write(
                    f"[{idx}/{blueprints.count()}] Syncing {blueprint.name}...",
                    ending=" ",
                )

                # Skip if already has materials and flag is set
                if skip_existing and blueprint.materials.exists():
                    self.stdout.write("SKIPPED (already has materials)")
                    skip_count += 1
                    continue

                # Populate materials
                if service.populate_blueprint_materials(blueprint):
                    self.stdout.write(self.style.SUCCESS("✓ OK"))
                    success_count += 1
                else:
                    self.stdout.write(self.style.ERROR("✗ FAILED"))
                    error_count += 1

            except Exception as e:
                import traceback
                tb = traceback.format_exc()
                self.stdout.write(self.style.ERROR(f"✗ ERROR: {e}"))
                self.stdout.write(self.style.ERROR(f"\n{tb}\n"))
                logger.error(f"Error syncing BOM for blueprint {blueprint.id}: {e}", exc_info=True)
                error_count += 1

            # Rate limiting
            if delay > 0 and idx < blueprints.count():
                sleep(delay)

        # Summary
        self.stdout.write("\n" + "=" * 60)
        self.stdout.write(f"Sync complete!")
        self.stdout.write(f"  ✓ Successful: {success_count}")
        self.stdout.write(f"  ✗ Failed: {error_count}")
        if skip_count:
            self.stdout.write(f"  ⊘ Skipped: {skip_count}")
        self.stdout.write("=" * 60)

        if error_count > 0:
            raise CommandError(f"Sync completed with {error_count} errors")
