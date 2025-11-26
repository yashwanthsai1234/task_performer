"""
Generic AppConfig for supporting multiple web applications
Supports Linear, Notion, Asana, and any other web app
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class AppConfig:
    """Configuration for a specific web application"""

    name: str
    base_url: str
    login_url: Optional[str] = None
    workspace_url: Optional[str] = None
    cookie_file: Optional[Path] = None

    def __post_init__(self):
        """Set default values based on app name"""
        # Set cookie file if not provided
        if self.cookie_file is None:
            self.cookie_file = Path(f"./{self.name.lower()}_cookies.json")

        # Set login URL if not provided
        if self.login_url is None:
            self.login_url = f"{self.base_url}/login"


# Pre-configured apps
LINEAR_CONFIG = AppConfig(
    name="Linear",
    base_url="https://linear.app",
    workspace_url=None,  # Will be set from env or detected
)

NOTION_CONFIG = AppConfig(
    name="Notion",
    base_url="https://www.notion.so",
    login_url="https://www.notion.so/login",
)

ASANA_CONFIG = AppConfig(
    name="Asana",
    base_url="https://app.asana.com",
    login_url="https://app.asana.com/-/login",
)

# Registry of supported apps
SUPPORTED_APPS = {
    "linear": LINEAR_CONFIG,
    "notion": NOTION_CONFIG,
    "asana": ASANA_CONFIG,
}


def get_app_config(app_name: str, custom_url: Optional[str] = None) -> AppConfig:
    """
    Get configuration for a specific app

    Args:
        app_name: Name of the app (linear, notion, asana, or custom)
        custom_url: Optional custom URL for unlisted apps

    Returns:
        AppConfig instance

    Example:
        >>> config = get_app_config("linear")
        >>> config = get_app_config("custom", "https://myapp.com")
    """
    app_name_lower = app_name.lower()

    # Check if it's a supported app
    if app_name_lower in SUPPORTED_APPS:
        return SUPPORTED_APPS[app_name_lower]

    # Create custom app config
    if custom_url:
        return AppConfig(
            name=app_name,
            base_url=custom_url,
        )

    raise ValueError(
        f"Unknown app '{app_name}'. Supported apps: {list(SUPPORTED_APPS.keys())} "
        f"or provide custom_url for unlisted apps."
    )


def create_custom_app_config(
    name: str,
    base_url: str,
    login_url: Optional[str] = None,
    workspace_url: Optional[str] = None,
) -> AppConfig:
    """
    Create a custom app configuration

    Args:
        name: Display name of the app
        base_url: Base URL of the application
        login_url: Optional custom login URL
        workspace_url: Optional workspace/team URL

    Returns:
        AppConfig instance

    Example:
        >>> config = create_custom_app_config(
        ...     name="MyApp",
        ...     base_url="https://myapp.com",
        ...     login_url="https://myapp.com/auth"
        ... )
    """
    return AppConfig(
        name=name,
        base_url=base_url,
        login_url=login_url,
        workspace_url=workspace_url,
    )
