"""App Configuration"""

# Django
from django.apps import AppConfig

# AA Industry Tool
from industry_tool import __version__


class IndustryToolConfig(AppConfig):
    """App Config"""

    name = "industry_tool"
    label = "industry_tool"
    verbose_name = f"Industry Tool v{__version__}"
