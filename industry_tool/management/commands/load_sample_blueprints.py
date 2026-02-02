"""
Management command to load sample blueprints for testing
"""

# Django
from django.core.management.base import BaseCommand

# AA Industry Tool
from industry_tool.models import Blueprint, Material


class Command(BaseCommand):
    """Load sample blueprints"""

    help = "Load sample blueprints for testing"

    def handle(self, *args, **options):
        """Handle command"""
        
        # Sample blueprints with real EVE data
        blueprints_data = [
            {
                "name": "Rifter",
                "eve_type_id": 589,
                "blueprint_type": "T1_BPC",
                "produced_item_type_id": 587,
                "produced_item_name": "Rifter",
                "produced_quantity": 1,
                "build_time_seconds": 595,
                "material_efficiency": 0,
                "time_efficiency": 0,
                "materials": [
                    {"name": "Tritanium", "type_id": 34, "quantity": 1644, "is_reaction": False},
                    {"name": "Pyerite", "type_id": 35, "quantity": 411, "is_reaction": False},
                    {"name": "Mexallon", "type_id": 36, "quantity": 205, "is_reaction": False},
                    {"name": "Isogen", "type_id": 37, "quantity": 41, "is_reaction": False},
                    {"name": "Nocxium", "type_id": 38, "quantity": 20, "is_reaction": False},
                ]
            },
            {
                "name": "Catalyst",
                "eve_type_id": 594,
                "blueprint_type": "T1_BPC",
                "produced_item_type_id": 588,
                "produced_item_name": "Catalyst",
                "produced_quantity": 1,
                "build_time_seconds": 595,
                "material_efficiency": 0,
                "time_efficiency": 0,
                "materials": [
                    {"name": "Tritanium", "type_id": 34, "quantity": 1644, "is_reaction": False},
                    {"name": "Pyerite", "type_id": 35, "quantity": 411, "is_reaction": False},
                    {"name": "Mexallon", "type_id": 36, "quantity": 205, "is_reaction": False},
                    {"name": "Isogen", "type_id": 37, "quantity": 41, "is_reaction": False},
                    {"name": "Nocxium", "type_id": 38, "quantity": 20, "is_reaction": False},
                ]
            },
            {
                "name": "Atron",
                "eve_type_id": 591,
                "blueprint_type": "T1_BPC",
                "produced_item_type_id": 585,
                "produced_item_name": "Atron",
                "produced_quantity": 1,
                "build_time_seconds": 595,
                "material_efficiency": 0,
                "time_efficiency": 0,
                "materials": [
                    {"name": "Tritanium", "type_id": 34, "quantity": 1644, "is_reaction": False},
                    {"name": "Pyerite", "type_id": 35, "quantity": 411, "is_reaction": False},
                    {"name": "Mexallon", "type_id": 36, "quantity": 205, "is_reaction": False},
                    {"name": "Isogen", "type_id": 37, "quantity": 41, "is_reaction": False},
                ]
            },
            {
                "name": "Venture",
                "eve_type_id": 596,
                "blueprint_type": "T1_BPC",
                "produced_item_type_id": 586,
                "produced_item_name": "Venture",
                "produced_quantity": 1,
                "build_time_seconds": 595,
                "material_efficiency": 0,
                "time_efficiency": 0,
                "materials": [
                    {"name": "Tritanium", "type_id": 34, "quantity": 822, "is_reaction": False},
                    {"name": "Pyerite", "type_id": 35, "quantity": 205, "is_reaction": False},
                    {"name": "Mexallon", "type_id": 36, "quantity": 102, "is_reaction": False},
                ]
            },
            {
                "name": "Merlin",
                "eve_type_id": 592,
                "blueprint_type": "T1_BPC",
                "produced_item_type_id": 590,
                "produced_item_name": "Merlin",
                "produced_quantity": 1,
                "build_time_seconds": 595,
                "material_efficiency": 0,
                "time_efficiency": 0,
                "materials": [
                    {"name": "Tritanium", "type_id": 34, "quantity": 1644, "is_reaction": False},
                    {"name": "Pyerite", "type_id": 35, "quantity": 411, "is_reaction": False},
                    {"name": "Mexallon", "type_id": 36, "quantity": 205, "is_reaction": False},
                    {"name": "Isogen", "type_id": 37, "quantity": 41, "is_reaction": False},
                    {"name": "Nocxium", "type_id": 38, "quantity": 20, "is_reaction": False},
                ]
            },
            {
                "name": "Incursus",
                "eve_type_id": 597,
                "blueprint_type": "T1_BPC",
                "produced_item_type_id": 601,
                "produced_item_name": "Incursus",
                "produced_quantity": 1,
                "build_time_seconds": 595,
                "material_efficiency": 0,
                "time_efficiency": 0,
                "materials": [
                    {"name": "Tritanium", "type_id": 34, "quantity": 1644, "is_reaction": False},
                    {"name": "Pyerite", "type_id": 35, "quantity": 411, "is_reaction": False},
                    {"name": "Mexallon", "type_id": 36, "quantity": 205, "is_reaction": False},
                    {"name": "Isogen", "type_id": 37, "quantity": 41, "is_reaction": False},
                    {"name": "Nocxium", "type_id": 38, "quantity": 20, "is_reaction": False},
                ]
            },
            {
                "name": "Arkonor Processing",
                "eve_type_id": 17911,
                "blueprint_type": "REACTION",
                "produced_item_type_id": 22,
                "produced_item_name": "Tritanium",
                "produced_quantity": 350,
                "build_time_seconds": 2700,
                "material_efficiency": 0,
                "time_efficiency": 0,
                "materials": [
                    {"name": "Arkonor", "type_id": 22, "quantity": 1, "is_reaction": False},
                    {"name": "Catalyst", "type_id": 4247, "quantity": 1, "is_reaction": False},
                ]
            },
        ]

        for bp_data in blueprints_data:
            materials = bp_data.pop("materials")
            
            # Create or update blueprint
            bp, created = Blueprint.objects.update_or_create(
                eve_type_id=bp_data["eve_type_id"],
                defaults=bp_data
            )
            
            # Clear existing materials
            bp.materials.all().delete()
            
            # Add materials
            for material in materials:
                Material.objects.create(
                    blueprint=bp,
                    eve_type_id=material["type_id"],
                    material_name=material["name"],
                    quantity=material["quantity"],
                    is_reaction=material["is_reaction"],
                )
            
            status = "Created" if created else "Updated"
            self.stdout.write(
                self.style.SUCCESS(f"{status} blueprint: {bp.name}")
            )

        self.stdout.write(
            self.style.SUCCESS(f"Successfully loaded {len(blueprints_data)} blueprints")
        )
