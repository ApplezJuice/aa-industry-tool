"""
Services for Industry Tool
"""

# Standard Library
import logging
from typing import List, Dict, Optional, Tuple

# Third Party
import requests
from requests.exceptions import RequestException

# Django
from django.core.cache import cache

# Alliance Auth
from esi.models import Token

# AA Industry Tool
from industry_tool.models import Blueprint, Material

logger = logging.getLogger(__name__)

ESI_TIMEOUT = 30
# EVE Cookbook API endpoint - using REST API instead of GraphQL due to certificate issues
EVE_COOKBOOK_API = "https://evecookbook.com/api"


class BlueprintSyncService:
    """Service for syncing blueprints from ESI"""

    def __init__(self, user=None):
        """
        Initialize service with optional user
        Uses the app's own ESI token if available, otherwise falls back to user token
        
        Args:
            user: Optional Django user object (for fallback to user token)
        """
        self.user = user
        self.token = None
        
        try:
            # Log all available tokens for debugging
            all_tokens = Token.objects.filter(refresh_token__isnull=False)
            logger.info(f"Total valid tokens in database: {all_tokens.count()}")
            for t in all_tokens:
                try:
                    scopes = t.get_scopes()
                    has_bp = 'esi-characters.read_blueprints.v1' in scopes or 'esi-corporations.read_blueprints.v1' in scopes
                    logger.info(f"  Token: {t.character_name} | User: {t.user} | Has BP scopes: {has_bp}")
                except Exception as e:
                    logger.info(f"  Token: {t.character_name} | User: {t.user} | Error getting scopes: {e}")
            
            # First, try to get the app's ESI token (no user association)
            # App tokens are those without a user_id set
            app_tokens = Token.objects.filter(
                user__isnull=True,
                refresh_token__isnull=False
            )
            
            logger.info(f"App tokens found (user__isnull=True): {app_tokens.count()}")
            
            if app_tokens.exists():
                # Try to find a token with the required scopes
                for token in app_tokens:
                    try:
                        token_scopes = token.get_scopes()
                        has_char_scope = 'esi-characters.read_blueprints.v1' in token_scopes
                        has_corp_scope = 'esi-corporations.read_blueprints.v1' in token_scopes
                        
                        logger.info(
                            f"Checking app token {token.character_name}: "
                            f"char_bp={has_char_scope}, corp_bp={has_corp_scope}"
                        )
                        
                        if has_char_scope or has_corp_scope:
                            self.token = token
                            logger.info(
                                f"✓ Using application ESI token (character: {token.character_name}) with scopes: "
                                f"char_bp={has_char_scope}, corp_bp={has_corp_scope}"
                            )
                            return
                    except Exception as e:
                        logger.debug(f"Error checking app token scopes: {e}", exc_info=True)
                
                # If we found app tokens but none with proper scopes, log a warning
                if app_tokens.exists():
                    first_token = app_tokens.first()
                    try:
                        scopes = first_token.get_scopes()
                    except:
                        scopes = "Unable to retrieve"
                    logger.warning(
                        f"App token found for {first_token.character_name} but lacks blueprint scopes. "
                        f"Available scopes: {scopes}"
                    )
            else:
                logger.warning("No app tokens found (user__isnull=True)")
            
            # Fallback to user's token
            if user:
                user_tokens = Token.objects.filter(
                    user=user,
                    refresh_token__isnull=False
                )
                
                logger.info(f"User tokens found for {user.username}: {user_tokens.count()}")
                
                if user_tokens.exists():
                    self.token = user_tokens.first()
                    try:
                        scopes = self.token.get_scopes()
                        has_bp = 'esi-characters.read_blueprints.v1' in scopes or 'esi-corporations.read_blueprints.v1' in scopes
                        logger.info(f"Using user ESI token for {user.username} | Has BP scopes: {has_bp} | Scopes: {scopes}")
                    except:
                        logger.info(f"Using user ESI token for {user.username}")
                else:
                    logger.warning(f"No ESI token found for user {user}")
        except Exception as e:
            logger.error(f"Error initializing BlueprintSyncService: {e}", exc_info=True)

    def sync_corp_blueprints(self, corp_id: int) -> Tuple[int, List[str]]:
        """
        Sync blueprints from corporation
        
        Args:
            corp_id: Corporation ID
            
        Returns:
            Tuple of (count_synced, error_messages)
        """
        try:
            if not self.token:
                raise ValueError("No ESI token available for authenticated access")
            
            # Get ESI data with authenticated token
            esi = self.token.get_esi_client()
            blueprints = esi.Corporation.get_corporations_corporation_id_blueprints(
                corporation_id=corp_id
            ).result()
            
            count = 0
            errors = []
            
            for bp_data in blueprints:
                try:
                    if self._process_blueprint(bp_data):
                        count += 1
                except Exception as e:
                    errors.append(f"Error processing blueprint {bp_data.get('type_id')}: {e}")
                    logger.error(f"Error processing blueprint: {e}")
            
            return count, errors
            
        except Exception as e:
            logger.error(f"Failed to sync corp blueprints: {e}")
            raise

    def sync_char_blueprints(self, char_id: int) -> Tuple[int, List[str]]:
        """
        Sync blueprints from character
        
        Args:
            char_id: Character ID
            
        Returns:
            Tuple of (count_synced, error_messages)
        """
        try:
            if not self.token:
                raise ValueError("No ESI token available for authenticated access")
            
            # Get ESI data with authenticated token
            esi = self.token.get_esi_client()
            blueprints = esi.Character.get_characters_character_id_blueprints(
                character_id=char_id
            ).result()
            
            count = 0
            errors = []
            
            for bp_data in blueprints:
                try:
                    if self._process_blueprint(bp_data):
                        count += 1
                except Exception as e:
                    errors.append(f"Error processing blueprint {bp_data.get('type_id')}: {e}")
                    logger.error(f"Error processing blueprint: {e}")
            
            return count, errors
            
        except Exception as e:
            logger.error(f"Failed to sync char blueprints: {e}")
            raise

    def _process_blueprint(self, bp_data: Dict) -> bool:
        """
        Process a single blueprint from ESI
        
        Args:
            bp_data: Blueprint data from ESI
            
        Returns:
            True if successfully processed
        """
        blueprint_type_id = bp_data.get("type_id")
        item_id = bp_data.get("item_id")
        
        if not blueprint_type_id:
            return False
        
        # Get blueprint type info from cache or ESI
        bp_info = self._get_type_info(blueprint_type_id)
        if not bp_info:
            logger.warning(f"Could not fetch type info for {blueprint_type_id}")
            return False
        
        # Determine blueprint type
        group_id = bp_info.get("group_id")
        blueprint_type = self._get_blueprint_type(group_id)
        
        if not blueprint_type:
            logger.warning(f"Could not determine blueprint type for {blueprint_type_id} (group {group_id})")
            return False  # Not a blueprint type
        
        logger.info(f"Processing blueprint {blueprint_type_id} ({bp_info.get('name')}): type={blueprint_type}, group={group_id}")
        
        # Get produced item info - for blueprints, we need to look up what they produce
        # This is a bit tricky without SDE, so we'll use the blueprint's name
        produced_type_id = self._get_produced_type_id(blueprint_type_id)
        produced_info = self._get_type_info(produced_type_id) if produced_type_id else None
        
        if not produced_info:
            produced_info = {"name": f"Unknown (Type {blueprint_type_id})"}
        
        # Create or update blueprint
        bp, created = Blueprint.objects.update_or_create(
            eve_type_id=blueprint_type_id,
            defaults={
                "name": bp_info.get("name", f"Blueprint {blueprint_type_id}"),
                "blueprint_type": blueprint_type,
                "material_efficiency": bp_data.get("material_efficiency", 0),
                "time_efficiency": bp_data.get("time_efficiency", 0),
                "max_runs": bp_data.get("runs"),
                "produced_item_type_id": produced_type_id or blueprint_type_id,
                "produced_item_name": produced_info.get("name", "Unknown"),
                "produced_quantity": 1,
                "build_time_seconds": 0,  # Would need SDE for this
            }
        )
        
        logger.info(f"{'Created' if created else 'Updated'} blueprint: {bp.name}")
        return True

    def _get_type_info(self, type_id: int) -> Optional[Dict]:
        """
        Get type information from ESI cache
        
        Args:
            type_id: EVE type ID
            
        Returns:
            Type info or None
        """
        cache_key = f"eve_type_{type_id}"
        cached = cache.get(cache_key)
        
        if cached:
            return cached
        
        try:
            # Use authenticated client if available, otherwise use unauthenticated
            if self.token:
                esi = self.token.get_esi_client()
            else:
                # Fallback to unauthenticated access
                from esi.clients import EsiClientPool
                esi_pool = EsiClientPool()
                esi = esi_pool.get_client()
            
            type_info = esi.Universe.get_universe_types_type_id(type_id=type_id).result()
            cache.set(cache_key, type_info, 3600)  # Cache for 1 hour
            return type_info
        except Exception as e:
            logger.error(f"Failed to get type info for {type_id}: {e}")
            return None

    def _get_blueprint_type(self, group_id: int) -> Optional[str]:
        """
        Determine blueprint type from group ID
        
        Args:
            group_id: EVE group ID
            
        Returns:
            Blueprint type string or None
        """
        # Blueprint groups in EVE
        # Group 9 = Blueprint (these are the original blueprints)
        # We'll default to T1_BPO since we can't easily distinguish from ESI alone
        BLUEPRINT_GROUPS = {
            9: "T1_BPO",      # Blueprint
        }
        
        # If it's group 9, it's a blueprint
        if group_id == 9:
            return BLUEPRINT_GROUPS.get(group_id)
        
        # For other groups (108-125 are research/manufacturable items that CAN be blueprints)
        # but we need the actual blueprint, not the item. The ESI returns the blueprint's group.
        # Most crafted items have their own groups, but blueprints for them are typically in specific ranges
        # For now, accept any item with a non-standard group as potentially being a blueprint product source
        # But actually, we should return T1_BPO as default for blueprints we encounter
        # since we're querying blueprints endpoint which should only return blueprints
        return "T1_BPO"

    def _get_produced_type_id(self, blueprint_type_id: int) -> Optional[int]:
        """
        Get the type ID of what a blueprint produces
        This would ideally use SDE data, but we'll use ESI + heuristics
        
        Args:
            blueprint_type_id: Blueprint type ID
            
        Returns:
            Produced type ID or None
        """
        # This is a simplified approach - ideally you'd use EVE SDE data
        # For now, we'll return None and use the blueprint type itself as fallback
        try:
            # Use authenticated client if available, otherwise use unauthenticated
            if self.token:
                esi = self.token.get_esi_client()
            else:
                # Fallback to unauthenticated access
                from esi.clients import EsiClientPool
                esi_pool = EsiClientPool()
                esi = esi_pool.get_client()
            
            bp_info = esi.Universe.get_universe_types_type_id(
                type_id=blueprint_type_id
            ).result()
            
            # Try to extract produced type from blueprint info if available
            if "activities" in bp_info:
                manufacturing = bp_info.get("activities", {}).get("manufacturing")
                if manufacturing and "products" in manufacturing:
                    products = manufacturing.get("products", [])
                    if products:
                        return products[0].get("type_id")
            
            # Fallback: return None, blueprint itself will be used
            return None
        except Exception as e:
            logger.debug(f"Could not determine produced type for {blueprint_type_id}: {e}")
            return None


class BOMService:
    """Service for fetching Bill of Materials data"""
    
    # Fallback BOM data for common blueprints (manually curated)
    # Format: blueprint_type_id: {"materials": {type_id: {name: "", quantity: N}}, "build_time": seconds}
    FALLBACK_BOMS = {
        27015: {  # Civilian Data Analyzer Blueprint
            "materials": {
                34: {"name": "Tritanium", "quantity": 10},
                35: {"name": "Pyerite", "quantity": 5},
            },
            "build_time": 300,
        },
        2604: {  # Nanofiber Internal Structure I Blueprint
            "materials": {
                34: {"name": "Tritanium", "quantity": 25},
                35: {"name": "Pyerite", "quantity": 5},
                36: {"name": "Mexallon", "quantity": 2},
                37: {"name": "Isogen", "quantity": 1},
            },
            "build_time": 450,
        },
        950: {  # Merlin Blueprint
            "materials": {
                34: {"name": "Tritanium", "quantity": 1000},
                35: {"name": "Pyerite", "quantity": 500},
                36: {"name": "Mexallon", "quantity": 350},
                37: {"name": "Isogen", "quantity": 75},
            },
            "build_time": 3600,
        },
    }

    def __init__(self):
        """Initialize BOM service"""
        self.session = requests.Session()
        self.session.timeout = ESI_TIMEOUT
        # Disable SSL verification due to EVE Cookbook certificate issues
        self.session.verify = False
        # Suppress SSL warnings
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    def get_blueprint_bom(self, blueprint_type_id: int) -> Optional[Dict]:
        """
        Get Bill of Materials for a blueprint using EVE Cookbook API with fallback
        
        Args:
            blueprint_type_id: EVE type ID of the blueprint
            
        Returns:
            Dictionary with BOM data or None
        """
        cache_key = f"blueprint_bom_{blueprint_type_id}"
        cached = cache.get(cache_key)
        
        if cached:
            logger.debug(f"Using cached BOM data for blueprint {blueprint_type_id}")
            return cached
        
        # Try EVE Cookbook API first
        data = self._fetch_from_eve_cookbook(blueprint_type_id)
        
        # Fall back to hardcoded data if API fails
        if data is None:
            logger.debug(f"EVE Cookbook API failed for blueprint {blueprint_type_id}, trying fallback data")
            data = self.FALLBACK_BOMS.get(blueprint_type_id)
            if data:
                logger.info(f"Using fallback BOM data for blueprint {blueprint_type_id}")
        
        # Cache the result
        if data:
            cache.set(cache_key, data, 86400)  # Cache for 24 hours
        
        return data

    def _fetch_from_eve_cookbook(self, blueprint_type_id: int) -> Optional[Dict]:
        """
        Fetch BOM data from EVE Cookbook API
        
        Args:
            blueprint_type_id: EVE type ID of the blueprint
            
        Returns:
            Dictionary with BOM data or None if fetch fails
        """
        try:
            # Try buildMaterials endpoint first - it returns the actual materials list
            url = "https://evecookbook.com/api/buildMaterials"
            
            params = {
                "blueprintTypeId": blueprint_type_id,
                "quantity": 1,
                "blueprintVersion": "tq",
            }
            
            logger.debug(f"Fetching materials from EVE Cookbook buildMaterials: {blueprint_type_id}")
            
            response = self.session.get(
                url,
                params=params,
                timeout=ESI_TIMEOUT
            )
            
            # Handle 404 gracefully - endpoint may not exist for this blueprint
            if response.status_code == 404:
                logger.debug(f"buildMaterials endpoint returned 404 for blueprint {blueprint_type_id}, falling back to defaults")
                return None
            
            response.raise_for_status()
            
            data = response.json()
            logger.debug(f"EVE Cookbook buildMaterials response: {data}")
            
            # buildMaterials returns an array of materials directly
            if isinstance(data, list) and len(data) > 0:
                # Convert list format to dict format for consistency
                materials = {}
                for mat in data:
                    type_id = mat.get("typeId", mat.get("type_id"))
                    if type_id:
                        materials[type_id] = {
                            "name": mat.get("typeName", mat.get("name", f"Type {type_id}")),
                            "quantity": mat.get("quantity", mat.get("qty", 0))
                        }
                
                if materials:
                    logger.info(f"Fetched {len(materials)} materials for blueprint {blueprint_type_id} from buildMaterials")
                    return {
                        "materials": materials,
                        "build_time": 0,
                    }
            
            logger.debug(f"No materials found in buildMaterials response for {blueprint_type_id}")
            return None
                
        except RequestException as e:
            logger.debug(f"Request error fetching BOM for blueprint {blueprint_type_id}: {e}")
            return None
        except Exception as e:
            logger.debug(f"Error fetching BOM from EVE Cookbook for blueprint {blueprint_type_id}: {e}")
            return None

    def _fetch_materials_from_eve_cookbook(self, blueprint_type_id: int) -> Optional[Dict]:
        """
        Fetch materials list from EVE Cookbook buildMaterials endpoint
        
        Args:
            blueprint_type_id: EVE type ID of the blueprint
            
        Returns:
            Dictionary with materials, or None if fetch fails
        """
        try:
            url = "https://evecookbook.com/api/buildMaterials"
            
            params = {
                "blueprintTypeId": blueprint_type_id,
                "quantity": 1,
                "blueprintVersion": "tq",
            }
            
            logger.debug(f"Fetching materials from EVE Cookbook buildMaterials: {blueprint_type_id}")
            
            response = self.session.get(
                url,
                params=params,
                timeout=ESI_TIMEOUT
            )
            response.raise_for_status()
            
            data = response.json()
            logger.debug(f"EVE Cookbook buildMaterials response: {data}")
            
            # buildMaterials returns an array of materials
            if isinstance(data, list) and len(data) > 0:
                # Convert list format to dict format for consistency
                materials = {}
                for mat in data:
                    type_id = mat.get("typeId", mat.get("type_id"))
                    if type_id:
                        materials[type_id] = {
                            "name": mat.get("typeName", mat.get("name", f"Type {type_id}")),
                            "quantity": mat.get("quantity", 0)
                        }
                
                if materials:
                    logger.info(f"Fetched {len(materials)} materials for blueprint {blueprint_type_id}")
                    return {
                        "materials": materials,
                        "build_time": 0,
                    }
            
            logger.warning(f"No materials found in buildMaterials response for {blueprint_type_id}")
            return None
            
        except Exception as e:
            logger.error(f"Error fetching materials from buildMaterials endpoint for {blueprint_type_id}: {e}", exc_info=True)
            return None

    def populate_blueprint_materials(self, blueprint: Blueprint) -> bool:
        """
        Fetch and populate materials for a blueprint
        
        Args:
            blueprint: Blueprint object to populate
            
        Returns:
            True if successful (even if no materials found)
        """
        try:
            bom_data = self.get_blueprint_bom(blueprint.eve_type_id)
            
            if not bom_data:
                # No BOM data available - this is OK, just skip
                logger.debug(f"No BOM data available for blueprint {blueprint.eve_type_id}, skipping materials")
                return True
            
            # Clear existing materials
            blueprint.materials.all().delete()
            
            # Add materials from BOM data
            materials = bom_data.get("materials", {})
            created_count = 0
            
            if isinstance(materials, dict):
                # Convert dict format to list of material objects
                for type_id_str, material_data in materials.items():
                    try:
                        type_id = int(type_id_str)
                        # Handle both quantity and qty fields
                        quantity = material_data.get("quantity")
                        if quantity is None:
                            quantity = material_data.get("qty", 0)
                        
                        quantity = int(quantity) if quantity else 0
                        name = material_data.get("name", f"Type {type_id}")
                        
                        if quantity > 0:
                            material, created = Material.objects.update_or_create(
                                blueprint=blueprint,
                                eve_type_id=type_id,
                                defaults={
                                    "material_name": name,
                                    "quantity": quantity,
                                    "is_reaction": False,
                                }
                            )
                            if created:
                                created_count += 1
                            logger.debug(f"  Material: {name} x{quantity}")
                    except (ValueError, TypeError) as e:
                        logger.warning(f"Error processing material {type_id_str}: {e}")
                        continue
            elif isinstance(materials, list):
                # Handle list format if API returns it that way
                for material_data in materials:
                    try:
                        type_id = material_data.get("typeID") or material_data.get("typeId")
                        quantity = material_data.get("quantity") or material_data.get("qty", 0)
                        name = material_data.get("name") or material_data.get("typeName", f"Type {type_id}")
                        
                        if type_id and quantity > 0:
                            material, created = Material.objects.update_or_create(
                                blueprint=blueprint,
                                eve_type_id=type_id,
                                defaults={
                                    "material_name": name,
                                    "quantity": quantity,
                                    "is_reaction": False,
                                }
                            )
                            if created:
                                created_count += 1
                    except (ValueError, TypeError) as e:
                        logger.warning(f"Error processing material: {e}")
                        continue
            
            # Update blueprint with info if available
            if bom_data.get("craftTime"):
                blueprint.build_time_seconds = int(bom_data.get("craftTime", 0))
                blueprint.save()
            
            if created_count > 0 or blueprint.materials.exists():
                blueprint.save()
            
            material_count = blueprint.materials.count()
            if material_count > 0:
                logger.info(f"Populated materials for blueprint {blueprint.name}: {created_count} new materials, {material_count} total")
            else:
                logger.debug(f"No materials populated for blueprint {blueprint.name}")
            
            return True
            
        except Exception as e:
            logger.error(f"Error populating materials for blueprint {blueprint.eve_type_id}: {e}", exc_info=True)
            return False
