"""
Management command to sync blueprints from ESI (EVE Online API)
"""

# Standard Library
import logging
from typing import List, Dict, Optional

# Django
from django.core.management.base import BaseCommand, CommandError

# Third Party
import requests

# AA Industry Tool
from industry_tool.models import Blueprint, Material

logger = logging.getLogger(__name__)

# ESI Configuration
ESI_BASE_URL = "https://esi.evetech.net/latest"
ESI_TIMEOUT = 30


class Command(BaseCommand):
    """Sync blueprints from ESI"""

    help = "Sync blueprints from ESI corporation or character"

    def add_arguments(self, parser):
        """Add command arguments"""
        parser.add_argument(
            "--corp-id",
            type=int,
            help="Corporation ID to fetch blueprints from",
        )
        parser.add_argument(
            "--char-id",
            type=int,
            help="Character ID to fetch blueprints from",
        )
        parser.add_argument(
            "--token",
            type=str,
            help="ESI token for authentication (optional for public data)",
        )

    def handle(self, *args, **options):
        """Handle command"""
        corp_id = options.get("corp_id")
        char_id = options.get("char_id")
        token = options.get("token")

        if not corp_id and not char_id:
            raise CommandError(
                "Either --corp-id or --char-id must be provided"
            )

        try:
            if corp_id:
                self.sync_corp_blueprints(corp_id, token)
            elif char_id:
                self.sync_char_blueprints(char_id, token)

            self.stdout.write(
                self.style.SUCCESS("Successfully synced blueprints from ESI")
            )

        except Exception as e:
            raise CommandError(f"Failed to sync blueprints from ESI: {e}")

    def sync_corp_blueprints(self, corp_id: int, token: Optional[str] = None):
        """
        Sync blueprints from corporation
        
        Args:
            corp_id: Corporation ID
            token: Optional ESI token for authentication
        """
        self.stdout.write(f"Fetching blueprints for corporation {corp_id}...")
        
        # Get corporation blueprints
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        
        url = f"{ESI_BASE_URL}/corporations/{corp_id}/blueprints/"
        
        try:
            response = requests.get(url, headers=headers, timeout=ESI_TIMEOUT)
            response.raise_for_status()
            blueprints = response.json()
            
            self.stdout.write(f"Found {len(blueprints)} blueprints")
            
            # Process each blueprint
            for bp in blueprints:
                self._process_esi_blueprint(bp, corp_id)
                
        except requests.exceptions.RequestException as e:
            raise CommandError(f"Failed to fetch corporation blueprints: {e}")

    def sync_char_blueprints(self, char_id: int, token: Optional[str] = None):
        """
        Sync blueprints from character
        
        Args:
            char_id: Character ID
            token: Optional ESI token for authentication
        """
        self.stdout.write(f"Fetching blueprints for character {char_id}...")
        
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        
        url = f"{ESI_BASE_URL}/characters/{char_id}/blueprints/"
        
        try:
            response = requests.get(url, headers=headers, timeout=ESI_TIMEOUT)
            response.raise_for_status()
            blueprints = response.json()
            
            self.stdout.write(f"Found {len(blueprints)} blueprints")
            
            # Process each blueprint
            for bp in blueprints:
                self._process_esi_blueprint(bp, char_id)
                
        except requests.exceptions.RequestException as e:
            raise CommandError(f"Failed to fetch character blueprints: {e}")

    def _process_esi_blueprint(self, esi_bp: Dict, owner_id: int):
        """
        Process a single ESI blueprint and create/update in database
        
        Args:
            esi_bp: Blueprint data from ESI
            owner_id: Owner ID (corp or character)
        """
        blueprint_type_id = esi_bp.get("type_id")
        
        # Get blueprint info from ESI
        bp_info = self._get_type_info(blueprint_type_id)
        if not bp_info:
            self.stdout.write(
                self.style.WARNING(f"Could not fetch info for blueprint {blueprint_type_id}")
            )
            return
        
        # Determine blueprint type
        group_id = bp_info.get("group_id")
        blueprint_type = self._get_blueprint_type(group_id, esi_bp.get("quantity", 1))
        
        if not blueprint_type:
            return  # Skip non-blueprint types
        
        # Get produced item info
        produced_type_id = esi_bp.get("type_id")
        produced_info = self._get_type_info(produced_type_id)
        
        if not produced_info:
            self.stdout.write(
                self.style.WARNING(f"Could not fetch produced item info for {produced_type_id}")
            )
            return
        
        # Create or update blueprint
        try:
            bp, created = Blueprint.objects.update_or_create(
                eve_type_id=blueprint_type_id,
                defaults={
                    "name": bp_info.get("name", f"Blueprint {blueprint_type_id}"),
                    "blueprint_type": blueprint_type,
                    "material_efficiency": esi_bp.get("material_efficiency", 0),
                    "time_efficiency": esi_bp.get("time_efficiency", 0),
                    "max_runs": esi_bp.get("runs"),
                    "produced_item_type_id": produced_type_id,
                    "produced_item_name": produced_info.get("name", "Unknown"),
                    "produced_quantity": produced_info.get("portion_size", 1),
                    "build_time_seconds": produced_info.get("published", {}).get("manufacturing_time", 0),
                }
            )
            
            status = "Created" if created else "Updated"
            self.stdout.write(
                self.style.SUCCESS(
                    f"{status}: {bp_info.get('name')} (ME: {esi_bp.get('material_efficiency', 0)}, "
                    f"TE: {esi_bp.get('time_efficiency', 0)})"
                )
            )
            
            # Note: Material requirements require additional ESI calls or SDE data
            # For now, they would need to be manually added or fetched from another source
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Error creating blueprint {blueprint_type_id}: {e}")
            )

    def _get_type_info(self, type_id: int) -> Optional[Dict]:
        """
        Get type information from ESI
        
        Args:
            type_id: EVE Online type ID
            
        Returns:
            Type information or None
        """
        try:
            url = f"{ESI_BASE_URL}/universe/types/{type_id}/"
            response = requests.get(url, timeout=ESI_TIMEOUT)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Failed to fetch type info for {type_id}: {e}")
            return None

    def _get_blueprint_type(self, group_id: int, quantity: int) -> Optional[str]:
        """
        Determine blueprint type from group ID
        
        Args:
            group_id: EVE group ID
            quantity: Quantity owned (for distinguishing BPC from BPO)
            
        Returns:
            Blueprint type or None
        """
        # Group IDs for blueprints
        BLUEPRINT_GROUPS = {
            9: "BPO",      # Blueprint
            11: "BPC",     # Blueprint Copy
            1980: "BPO",   # Reaction Blueprint
            1981: "BPC",   # Reaction Blueprint Copy
        }
        
        bp_type = BLUEPRINT_GROUPS.get(group_id)
        
        if not bp_type:
            return None
        
        # Assume T1 for now (would need additional data to determine T2)
        if bp_type == "BPO":
            return "T1_BPO"
        elif bp_type == "BPC":
            return "T1_BPC"
        
        return None
