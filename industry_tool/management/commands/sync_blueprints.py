"""
Management command to sync blueprints from EVE Static Data or manual input
"""

# Standard Library
import logging

# Django
from django.core.management.base import BaseCommand, CommandError

# AA Industry Tool
from industry_tool.models import Blueprint

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Sync blueprints from various sources"""

    help = "Sync blueprints from EVE data sources"

    def add_arguments(self, parser):
        """Add command arguments"""
        parser.add_argument(
            "--source",
            type=str,
            default="manual",
            help="Data source: manual, esi, sde",
        )
        parser.add_argument(
            "--type-id",
            type=int,
            help="Sync specific blueprint by type ID",
        )

    def handle(self, *args, **options):
        """Handle command"""
        source = options.get("source", "manual")
        type_id = options.get("type_id")

        try:
            if source == "manual":
                self.sync_manual(type_id)
            elif source == "esi":
                self.sync_from_esi(type_id)
            elif source == "sde":
                self.sync_from_sde(type_id)
            else:
                raise CommandError(f"Unknown source: {source}")

            self.stdout.write(
                self.style.SUCCESS("Successfully synced blueprints")
            )

        except Exception as e:
            raise CommandError(f"Failed to sync blueprints: {e}")

    def sync_manual(self, type_id=None):
        """
        Manual blueprint sync - use for initial setup
        """
        self.stdout.write("Manual sync: No blueprints to sync")
        self.stdout.write(
            "Use the admin panel to manually add blueprints or use ESI source"
        )

    def sync_from_esi(self, type_id=None):
        """
        Sync blueprints from ESI
        Requires proper ESI scope and configuration
        """
        try:
            from industry_tool.esi import ESIBlueprints

            esi = ESIBlueprints()
            self.stdout.write("ESI sync not yet fully implemented")
            self.stdout.write(
                "Blueprints can be synced from ESI with proper authentication"
            )

        except ImportError as e:
            raise CommandError(f"ESI integration not available: {e}")

    def sync_from_sde(self, type_id=None):
        """
        Sync blueprints from SDE (Static Data Export)
        """
        self.stdout.write("SDE sync not yet implemented")
        self.stdout.write("Use admin panel to manually add blueprints for now")
