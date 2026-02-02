"""
Material calculation services for build requests
Handles material breakdown, ME calculations, and recursive component resolution
"""

import logging
from decimal import Decimal
from typing import Dict, List, Tuple
from collections import defaultdict

from django.db import transaction

from .models import (
    Blueprint,
    BuildRequest,
    BuildRequestItem,
    MaterialRequirement,
    StockItem,
)

logger = logging.getLogger(__name__)


class MaterialCalculator:
    """
    Calculate material requirements for build requests with ME factoring
    """

    def __init__(self, build_request: BuildRequest):
        self.build_request = build_request
        self.material_totals = defaultdict(lambda: {
            'quantity': 0,
            'type': 'RAW',
            'type_id': None,
            'name': None,
            'blueprint': None
        })

    def calculate_materials(self, recursive: bool = True) -> Dict:
        """
        Calculate all material requirements for the build request
        
        Args:
            recursive: If True, recursively calculate materials for buildable components
            
        Returns:
            Dictionary with material breakdown
        """
        logger.info(f"Calculating materials for build request: {self.build_request.name}")
        
        # Process each item in the build request
        for item in self.build_request.items.all():
            self._process_build_item(item, recursive=recursive)
        
        # Create MaterialRequirement records
        self._save_material_requirements()
        
        return {
            'total_unique_materials': len(self.material_totals),
            'materials': dict(self.material_totals),
        }

    def _process_build_item(self, item: BuildRequestItem, recursive: bool = True):
        """Process a single build request item and add materials"""
        blueprint = item.blueprint
        quantity = item.quantity
        me_level = item.get_effective_me()
        
        logger.debug(f"Processing {blueprint.name} x{quantity} with ME {me_level}")
        
        # Get base materials from blueprint
        base_materials = blueprint.materials.all()
        
        for material in base_materials:
            # Calculate quantity with ME bonus
            adjusted_quantity = self._apply_me_bonus(
                material.quantity,
                me_level,
                quantity
            )
            
            # Check if this material is itself buildable
            if recursive and self._is_buildable(material.eve_type_id):
                # Recursively calculate materials for this component
                component_blueprint = self._get_blueprint_for_product(material.eve_type_id)
                if component_blueprint:
                    logger.debug(f"  Recursing into component: {material.material_name}")
                    self._process_component(
                        component_blueprint,
                        adjusted_quantity,
                        material.material_name
                    )
                    continue
            
            # Add to totals as raw material
            self._add_material(
                eve_type_id=material.eve_type_id,
                name=material.material_name,
                quantity=adjusted_quantity,
                material_type='RAW'
            )

    def _process_component(self, blueprint: Blueprint, quantity: int, component_name: str):
        """Process a buildable component recursively"""
        me_level = blueprint.material_efficiency
        
        # Calculate how many runs needed
        produced_per_run = blueprint.produced_quantity or 1
        runs_needed = (quantity + produced_per_run - 1) // produced_per_run
        
        logger.debug(f"    Component needs {runs_needed} runs to produce {quantity} units")
        
        # Get materials for this component
        for material in blueprint.materials.all():
            total_quantity = material.quantity * runs_needed
            
            # Apply ME bonus
            adjusted_quantity = self._apply_me_bonus(
                material.quantity,
                me_level,
                runs_needed
            )
            
            # Check if this is also buildable (recursive components)
            if self._is_buildable(material.eve_type_id):
                sub_blueprint = self._get_blueprint_for_product(material.eve_type_id)
                if sub_blueprint:
                    self._process_component(
                        sub_blueprint,
                        adjusted_quantity,
                        material.material_name
                    )
                    continue
            
            # Add as raw material
            self._add_material(
                eve_type_id=material.eve_type_id,
                name=material.material_name,
                quantity=adjusted_quantity,
                material_type='COMPONENT' if blueprint.blueprint_type == 'REACTION' else 'RAW'
            )

    def _apply_me_bonus(self, base_quantity: int, me_level: int, runs: int) -> int:
        """
        Apply Material Efficiency bonus to material quantity
        
        Formula: quantity = base * runs * (1 - (ME / 100))
        Then round up to nearest integer
        """
        if me_level <= 0:
            return base_quantity * runs
        
        # ME reduces material usage by ME% (max 10% at ME10)
        efficiency_multiplier = 1.0 - (min(me_level, 10) / 100.0)
        adjusted = base_quantity * runs * efficiency_multiplier
        
        # Always round up (can't use partial materials)
        return max(1, int(adjusted + 0.5))

    def _is_buildable(self, eve_type_id: int) -> bool:
        """Check if a material is buildable (has a blueprint that produces it)"""
        return Blueprint.objects.filter(produced_item_type_id=eve_type_id).exists()

    def _get_blueprint_for_product(self, product_type_id: int) -> Blueprint:
        """Get the blueprint that produces a given item"""
        try:
            return Blueprint.objects.get(produced_item_type_id=product_type_id)
        except Blueprint.DoesNotExist:
            return None
        except Blueprint.MultipleObjectsReturned:
            # If multiple blueprints produce the same item, prefer BPO over BPC
            return Blueprint.objects.filter(
                produced_item_type_id=product_type_id
            ).order_by('-blueprint_type').first()

    def _add_material(self, eve_type_id: int, name: str, quantity: int, material_type: str):
        """Add material to running totals"""
        key = str(eve_type_id)
        self.material_totals[key]['quantity'] += quantity
        self.material_totals[key]['type'] = material_type
        self.material_totals[key]['type_id'] = eve_type_id
        self.material_totals[key]['name'] = name

    def _save_material_requirements(self):
        """Save calculated materials as MaterialRequirement records"""
        # Clear existing requirements
        self.build_request.material_requirements.all().delete()
        
        # Create new requirements
        requirements = []
        for type_id_str, data in self.material_totals.items():
            # Check stock
            try:
                stock_item = StockItem.objects.get(eve_type_id=data['type_id'])
                quantity_in_stock = stock_item.available_quantity
            except StockItem.DoesNotExist:
                quantity_in_stock = 0
            
            quantity_needed = max(0, data['quantity'] - quantity_in_stock)
            
            # Find blueprint if this is buildable
            blueprint = None
            if data['type'] in ['COMPONENT', 'REACTION']:
                blueprint = self._get_blueprint_for_product(data['type_id'])
            
            requirement = MaterialRequirement(
                build_request=self.build_request,
                eve_type_id=data['type_id'],
                material_name=data['name'],
                quantity_required=data['quantity'],
                requirement_type=data['type'],
                blueprint=blueprint,
                quantity_in_stock=quantity_in_stock,
                quantity_needed=quantity_needed,
            )
            requirements.append(requirement)
        
        # Bulk create
        MaterialRequirement.objects.bulk_create(requirements)
        logger.info(f"Created {len(requirements)} material requirements")


class BuildOptimizer:
    """
    Optimize build runs based on max runs per BPC and material efficiency
    """

    @staticmethod
    def calculate_optimal_runs(blueprint: Blueprint, total_quantity: int) -> List[Tuple[int, int]]:
        """
        Calculate optimal run distribution to minimize material waste
        
        Args:
            blueprint: Blueprint to build from
            total_quantity: Total quantity needed
            
        Returns:
            List of (runs, quantity) tuples representing build jobs
        """
        if not blueprint.max_runs:
            # BPO - can do any number of runs
            return [(total_quantity, total_quantity)]
        
        max_runs = blueprint.max_runs
        produced_per_run = blueprint.produced_quantity or 1
        
        # Calculate how many BPCs needed
        total_runs = (total_quantity + produced_per_run - 1) // produced_per_run
        
        jobs = []
        remaining_runs = total_runs
        
        while remaining_runs > 0:
            runs_this_job = min(remaining_runs, max_runs)
            quantity_this_job = runs_this_job * produced_per_run
            jobs.append((runs_this_job, quantity_this_job))
            remaining_runs -= runs_this_job
        
        return jobs

    @staticmethod
    def calculate_material_savings(base_quantity: int, me_level: int, runs: int) -> Dict:
        """
        Calculate material savings from ME
        
        Returns:
            Dictionary with base, adjusted, and saved quantities
        """
        calculator = MaterialCalculator(None)
        adjusted = calculator._apply_me_bonus(base_quantity, me_level, runs)
        base_total = base_quantity * runs
        
        return {
            'base_quantity': base_total,
            'adjusted_quantity': adjusted,
            'quantity_saved': base_total - adjusted,
            'percentage_saved': ((base_total - adjusted) / base_total * 100) if base_total > 0 else 0,
        }
