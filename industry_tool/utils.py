"""
Bill of Materials (BOM) calculation utilities
"""

# Django
from decimal import Decimal

# AA Industry Tool
from industry_tool.models import Blueprint, Material


class MaterialBreakdown:
    """Handle material breakdown and BOM calculations"""

    def __init__(self, blueprint, quantity, me_level=None, structure=None):
        """
        Initialize material breakdown

        Args:
            blueprint: Blueprint object
            quantity: Quantity to produce
            me_level: Material Efficiency level (overrides blueprint's ME)
            structure: Industry structure for tax calculations
        """
        self.blueprint = blueprint
        self.quantity = quantity
        self.me_level = me_level if me_level is not None else blueprint.material_efficiency
        self.structure = structure
        self.materials = {}
        self.reactions = {}
        self.assembled_items = {}

    def calculate(self):
        """Calculate full BOM with all requirements"""
        self._calculate_materials()
        self._apply_me_modifier()
        self._apply_quantity_multiplier()
        return self.get_breakdown()

    def _calculate_materials(self):
        """Get all materials from blueprint"""
        for material in self.blueprint.materials.all():
            material_key = f"{material.eve_type_id}:{material.material_name}"
            
            if material.is_reaction:
                self.reactions[material_key] = {
                    "type_id": material.eve_type_id,
                    "name": material.material_name,
                    "quantity": material.quantity,
                    "is_reaction": True,
                }
            else:
                self.materials[material_key] = {
                    "type_id": material.eve_type_id,
                    "name": material.material_name,
                    "quantity": material.quantity,
                    "is_reaction": False,
                }

    def _apply_me_modifier(self):
        """Apply material efficiency modifier"""
        if self.me_level > 0:
            me_modifier = Decimal(1) - (Decimal(self.me_level) / Decimal(100))
            
            for key in self.materials:
                self.materials[key]["quantity"] = int(
                    Decimal(self.materials[key]["quantity"]) * me_modifier
                )
                # Round up to ensure we have enough
                self.materials[key]["quantity"] = max(1, self.materials[key]["quantity"])

    def _apply_quantity_multiplier(self):
        """Multiply all materials by requested quantity"""
        for key in self.materials:
            self.materials[key]["quantity"] *= self.quantity

        for key in self.reactions:
            self.reactions[key]["quantity"] *= self.quantity

    def get_breakdown(self):
        """Return breakdown organized by type"""
        return {
            "blueprint": {
                "type_id": self.blueprint.produced_item_type_id,
                "name": self.blueprint.produced_item_name,
                "quantity": self.quantity,
            },
            "materials": self.materials,
            "reactions": self.reactions,
            "totals": {
                "material_count": len(self.materials),
                "reaction_count": len(self.reactions),
                "total_items": len(self.materials) + len(self.reactions),
            },
        }


class RecursiveBOM:
    """Calculate recursive BOM for multi-level blueprints"""

    def __init__(self, blueprint, quantity, me_level=None):
        """Initialize recursive BOM calculation"""
        self.blueprint = blueprint
        self.quantity = quantity
        self.me_level = me_level if me_level is not None else blueprint.material_efficiency
        self.total_materials = {}
        self.total_reactions = {}
        self.visited_blueprints = set()

    def calculate(self):
        """Calculate complete BOM including sub-blueprints"""
        self._process_blueprint(self.blueprint, self.quantity)
        return self.get_complete_breakdown()

    def _process_blueprint(self, blueprint, quantity, depth=0):
        """Recursively process blueprint and dependencies"""
        blueprint_id = blueprint.id
        
        # Prevent infinite recursion
        if blueprint_id in self.visited_blueprints:
            return
        
        self.visited_blueprints.add(blueprint_id)
        
        # Get direct materials
        breakdown = MaterialBreakdown(blueprint, quantity, self.me_level).calculate()
        
        # Add materials to total
        for key, material in breakdown["materials"].items():
            if key not in self.total_materials:
                self.total_materials[key] = material.copy()
            else:
                self.total_materials[key]["quantity"] += material["quantity"]
        
        # Add reactions to total
        for key, reaction in breakdown["reactions"].items():
            if key not in self.total_reactions:
                self.total_reactions[key] = reaction.copy()
            else:
                self.total_reactions[key]["quantity"] += reaction["quantity"]
            
            # Try to find blueprint for this reaction and process it
            try:
                reaction_bp = Blueprint.objects.get(
                    produced_item_type_id=reaction["type_id"]
                )
                self._process_blueprint(reaction_bp, reaction["quantity"], depth + 1)
            except Blueprint.DoesNotExist:
                pass

    def get_complete_breakdown(self):
        """Return complete BOM with all materials"""
        return {
            "target_item": {
                "type_id": self.blueprint.produced_item_type_id,
                "name": self.blueprint.produced_item_name,
                "quantity": self.quantity,
            },
            "raw_materials": self.total_materials,
            "reactions_needed": self.total_reactions,
            "summary": {
                "total_unique_materials": len(self.total_materials),
                "total_unique_reactions": len(self.total_reactions),
            },
        }


def combine_similar_materials(materials_dict):
    """Combine materials by type ID to create single stacks"""
    combined = {}
    
    for key, material in materials_dict.items():
        type_id = material["type_id"]
        
        if type_id not in combined:
            combined[type_id] = {
                "type_id": type_id,
                "name": material["name"],
                "quantity": material["quantity"],
                "is_reaction": material.get("is_reaction", False),
            }
        else:
            combined[type_id]["quantity"] += material["quantity"]
    
    return combined
