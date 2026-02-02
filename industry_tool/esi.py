"""
ESI Integration for EVE Online blueprint and material data
"""

# Standard Library
import logging
from typing import Dict, List, Optional

# Third Party
import requests
from esi.clients import EsiClientProvider

# Django
from django.core.cache import cache

logger = logging.getLogger(__name__)

# ESI Configuration
ESI_BASE_URL = "https://esi.evetech.net/latest"
BLUEPRINT_CACHE_TIMEOUT = 3600  # 1 hour


class ESIBlueprints:
    """Fetch and manage blueprint data from ESI"""

    def __init__(self):
        """Initialize ESI client"""
        self.client = EsiClientProvider()

    def get_corp_blueprints(self, corp_id: int) -> List[Dict]:
        """
        Get all blueprints from a corporation

        Args:
            corp_id: Corporation ID

        Returns:
            List of blueprint data
        """
        try:
            # This requires proper ESI scope: esi-corporations.read_blueprints.v1
            blueprints = []
            
            # Fetch from ESI
            response = requests.get(
                f"{ESI_BASE_URL}/corporations/{corp_id}/blueprints/",
                headers={"User-Agent": "3GODS-IndustryTool"},
            )
            response.raise_for_status()
            
            blueprints = response.json()
            return blueprints
            
        except Exception as e:
            logger.error(f"Failed to fetch corp blueprints: {e}")
            return []

    def get_blueprint_info(self, type_id: int) -> Optional[Dict]:
        """
        Get blueprint information from ESI

        Args:
            type_id: EVE Online type ID

        Returns:
            Blueprint information or None
        """
        cache_key = f"esi_blueprint_info_{type_id}"
        cached = cache.get(cache_key)
        
        if cached:
            return cached

        try:
            response = requests.get(
                f"{ESI_BASE_URL}/universe/types/{type_id}/",
                headers={"User-Agent": "3GODS-IndustryTool"},
            )
            response.raise_for_status()
            
            data = response.json()
            cache.set(cache_key, data, BLUEPRINT_CACHE_TIMEOUT)
            return data
            
        except Exception as e:
            logger.error(f"Failed to fetch blueprint info for {type_id}: {e}")
            return None

    def get_material_requirements(self, type_id: int) -> Optional[Dict]:
        """
        Get material requirements for a type

        Args:
            type_id: EVE Online type ID

        Returns:
            Material requirements or None
        """
        cache_key = f"esi_materials_{type_id}"
        cached = cache.get(cache_key)
        
        if cached:
            return cached

        try:
            response = requests.get(
                f"{ESI_BASE_URL}/universe/types/{type_id}/",
                headers={"User-Agent": "3GODS-IndustryTool"},
            )
            response.raise_for_status()
            
            data = response.json()
            cache.set(cache_key, data, BLUEPRINT_CACHE_TIMEOUT)
            return data
            
        except Exception as e:
            logger.error(f"Failed to fetch materials for {type_id}: {e}")
            return None

    def get_type_info(self, type_id: int) -> Optional[Dict]:
        """
        Get type information from ESI

        Args:
            type_id: EVE Online type ID

        Returns:
            Type information or None
        """
        cache_key = f"esi_type_{type_id}"
        cached = cache.get(cache_key)
        
        if cached:
            return cached

        try:
            response = requests.get(
                f"{ESI_BASE_URL}/universe/types/{type_id}/",
                headers={"User-Agent": "3GODS-IndustryTool"},
            )
            response.raise_for_status()
            
            data = response.json()
            cache.set(cache_key, data, BLUEPRINT_CACHE_TIMEOUT)
            return data
            
        except Exception as e:
            logger.error(f"Failed to fetch type info for {type_id}: {e}")
            return None

    @staticmethod
    def is_blueprint(type_id: int) -> bool:
        """
        Check if a type is a blueprint

        Args:
            type_id: EVE Online type ID

        Returns:
            True if type is a blueprint
        """
        # Blueprint type IDs typically have specific properties
        # This is a simplified check
        type_info = ESIBlueprints().get_type_info(type_id)
        
        if not type_info:
            return False
        
        # Check if it's a blueprint by group
        group_id = type_info.get("group_id")
        return group_id in [9, 11]  # 9=Blueprint, 11=Blueprint Copy


class ESIIndustry:
    """Fetch industry-related data from ESI"""

    def get_blueprint_manufacturing_materials(
        self, blueprint_type_id: int
    ) -> Optional[Dict]:
        """
        Get manufacturing materials for a blueprint

        Args:
            blueprint_type_id: Blueprint type ID

        Returns:
            Materials dict or None
        """
        try:
            response = requests.get(
                f"{ESI_BASE_URL}/universe/types/{blueprint_type_id}/",
                headers={"User-Agent": "3GODS-IndustryTool"},
            )
            response.raise_for_status()
            
            return response.json()
            
        except Exception as e:
            logger.error(f"Failed to fetch materials for {blueprint_type_id}: {e}")
            return None

    def get_blueprint_reactions(self, blueprint_type_id: int) -> Optional[Dict]:
        """
        Get reaction materials for a blueprint

        Args:
            blueprint_type_id: Blueprint type ID

        Returns:
            Reactions dict or None
        """
        try:
            response = requests.get(
                f"{ESI_BASE_URL}/universe/types/{blueprint_type_id}/",
                headers={"User-Agent": "3GODS-IndustryTool"},
            )
            response.raise_for_status()
            
            return response.json()
            
        except Exception as e:
            logger.error(f"Failed to fetch reactions for {blueprint_type_id}: {e}")
            return None
