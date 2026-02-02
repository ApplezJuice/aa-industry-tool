"""
Management command to load blueprint materials from EVE SDE
"""

# Standard Library
import json
import logging
import os
from pathlib import Path
from typing import Dict, List

# Third Party
import requests

# Django
from django.core.management.base import BaseCommand

# Alliance Auth
from esi.clients import EsiClientProvider

# AA Industry Tool
from industry_tool.models import Blueprint, Material

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Load blueprint materials from EVE SDE"""

    help = "Load blueprint materials from EVE SDE (Static Data Extract)"

    def add_arguments(self, parser):
        """Add command arguments"""
        parser.add_argument(
            "--sde-url",
            type=str,
            default="https://resources.eve-online.com/server/tranquility/blueprints.json",
            help="URL to SDE blueprints.json file",
        )
        parser.add_argument(
            "--sde-file",
            type=str,
            help="Path to local SDE blueprints.json file (overrides URL)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be done without making changes",
        )

    def handle(self, *args, **options):
        """Execute command"""
        sde_url = options["sde_url"]
        sde_file = options.get("sde_file")
        dry_run = options.get("dry_run", False)

        self.stdout.write("Loading SDE blueprint data...")
        
        try:
            # Try to load from file first if provided
            if sde_file:
                self.stdout.write(f"Loading from file: {sde_file}")
                sde_data = self._load_sde_file(sde_file)
            else:
                # Download from URL
                self.stdout.write(f"Fetching from: {sde_url}")
                response = requests.get(sde_url, timeout=30)
                response.raise_for_status()
                sde_data = response.json()
            
            self.stdout.write(f"Loaded SDE data with {len(sde_data)} entries")
            
            # Debug: Show first few SDE blueprint IDs
            sample_ids = list(sde_data.keys())[:5]
            self.stdout.write(f"Sample SDE blueprint IDs: {', '.join(sample_ids)}")
            
            # Debug: Show our database blueprint IDs
            blueprints = Blueprint.objects.all()
            our_ids = [str(bp.eve_type_id) for bp in blueprints[:5]]
            self.stdout.write(f"Sample database blueprint IDs: {', '.join(our_ids)}")
            self.stdout.write("")
            
            # Build reverse lookup: product_type_id -> blueprint_data
            # This is much faster than searching through all blueprints for each product
            self.stdout.write("Building product lookup index...")
            product_to_blueprint = {}
            for bp_id, bp_data in sde_data.items():
                activities = bp_data.get("activities", {})
                manufacturing = activities.get("manufacturing", {})  # Changed from "1" to "manufacturing"
                products = manufacturing.get("products", [])
                
                for product in products:
                    product_id = str(product.get("typeID"))
                    product_to_blueprint[product_id] = (bp_id, bp_data)
            
            self.stdout.write(f"Built index for {len(product_to_blueprint)} products")
            self.stdout.write("")
            
            # Initialize ESI client for type name lookups
            self.stdout.write("Initializing ESI client...")
            esi = EsiClientProvider()
            type_name_cache = {}  # Cache names to avoid duplicate API calls
            
            # Process each blueprint in our database
            updated_count = 0
            skipped_count = 0
            
            for blueprint in blueprints:
                blueprint_type_id = str(blueprint.eve_type_id)
                
                # Find in SDE data
                sde_bp = None
                
                # Try direct match first (in case we have blueprint type IDs)
                if blueprint_type_id in sde_data:
                    sde_bp = sde_data[blueprint_type_id]
                # Try product lookup (in case we have product type IDs)
                elif blueprint_type_id in product_to_blueprint:
                    bp_id, sde_bp = product_to_blueprint[blueprint_type_id]
                    if options['verbosity'] >= 2:
                        self.stdout.write(
                            f"  Matched {blueprint.name} (product ID {blueprint_type_id}) "
                            f"to blueprint ID {bp_id}"
                        )
                
                if not sde_bp:
                    if options['verbosity'] >= 2:
                        logger.debug(f"Blueprint {blueprint.name} (ID {blueprint_type_id}) not found in SDE")
                    skipped_count += 1
                    continue
                
                # Get activities - use string key "manufacturing" not numeric "1"
                activities = sde_bp.get("activities", {})
                manufacturing = activities.get("manufacturing", {})
                
                if not manufacturing:
                    logger.debug(f"No manufacturing activity for {blueprint.name}")
                    skipped_count += 1
                    continue
                
                # Get materials
                materials_list = manufacturing.get("materials", [])
                
                if not materials_list:
                    logger.debug(f"No materials for {blueprint.name}")
                    skipped_count += 1
                    continue
                
                if not materials_list:
                    logger.debug(f"No materials for {blueprint.name}")
                    skipped_count += 1
                    continue
                
                if not dry_run:
                    # Clear existing materials
                    blueprint.materials.all().delete()
                    
                    # Get the product type ID and name from manufacturing products
                    products = manufacturing.get("products", [])
                    if products:
                        product_id = products[0].get("typeID")
                        if product_id:
                            # Fetch product name from ESI
                            if product_id not in type_name_cache:
                                try:
                                    type_info = esi.client.Universe.get_universe_types_type_id(
                                        type_id=product_id
                                    ).results()
                                    type_name_cache[product_id] = type_info.get('name', f'Type {product_id}')
                                except Exception as e:
                                    logger.warning(f"Failed to fetch name for type {product_id}: {e}")
                                    type_name_cache[product_id] = f'Type {product_id}'
                            
                            blueprint.produced_item_name = type_name_cache[product_id]
                    
                    # Add new materials from SDE
                    for material in materials_list:
                        type_id = material.get("typeID")
                        quantity = material.get("quantity", 0)
                        
                        if type_id and quantity > 0:
                            # Get material name from ESI
                            if type_id not in type_name_cache:
                                try:
                                    type_info = esi.client.Universe.get_universe_types_type_id(
                                        type_id=type_id
                                    ).results()
                                    type_name_cache[type_id] = type_info.get('name', f'Type {type_id}')
                                except Exception as e:
                                    logger.warning(f"Failed to fetch name for type {type_id}: {e}")
                                    type_name_cache[type_id] = f'Type {type_id}'
                            
                            mat_name = type_name_cache[type_id]
                            
                            Material.objects.create(
                                blueprint=blueprint,
                                eve_type_id=type_id,
                                material_name=mat_name,
                                quantity=quantity,
                                is_reaction=False,
                            )
                    
                    blueprint.save()
                
                self.stdout.write(
                    f"{'[DRY RUN] ' if dry_run else ''}Updated {blueprint.name}: "
                    f"{len(materials_list)} materials"
                )
                updated_count += 1
            
            # Summary
            self.stdout.write("\n" + "=" * 60)
            self.stdout.write(f"SDE Load Complete!")
            self.stdout.write(f"  ✓ Updated: {updated_count}")
            self.stdout.write(f"  ⊘ Skipped: {skipped_count}")
            self.stdout.write("=" * 60)
            
            if dry_run:
                self.stdout.write("\nThis was a DRY RUN. Use without --dry-run to apply changes.")
        
        except Exception as e:
            logger.error(f"Error loading SDE data: {e}", exc_info=True)
            self.stdout.write(self.style.ERROR(f"Error: {e}"))
            raise

    def _load_sde_file(self, file_path: str) -> Dict:
        """
        Load SDE data from file (supports JSON and JSONL formats)
        
        Args:
            file_path: Path to SDE file
            
        Returns:
            Dictionary with blueprint data
        """
        sde_data = {}
        
        if file_path.endswith('.jsonl'):
            # JSONL format - one JSON object per line
            with open(file_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        obj = json.loads(line)
                        # JSONL format has blueprintTypeID field
                        blueprint_id = str(obj.get("blueprintTypeID"))
                        if blueprint_id:
                            sde_data[blueprint_id] = obj
        else:
            # JSON format - single object
            with open(file_path, 'r') as f:
                sde_data = json.load(f)
        
        return sde_data
