"""
Configuration management for the Visual UI Agent
Supports multiple web applications (Linear, Notion, Asana, etc.)
"""
import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Config:
    """Centralized configuration management"""

    # LLM Configuration - Gemini (primary) + GPT-4 (fallback)
    PRIMARY_MODEL: str = os.getenv("PRIMARY_MODEL", "gemini/gemini-2.0-flash-exp")
    FALLBACK_MODEL: str = os.getenv("FALLBACK_MODEL", "gpt-4o")
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")

    # Model fallback chain
    MODEL_CHAIN = [PRIMARY_MODEL, FALLBACK_MODEL]

    # Application Configuration (can be overridden at runtime)
    DEFAULT_APP: str = os.getenv("DEFAULT_APP", "linear")
    APP_URL: Optional[str] = os.getenv("APP_URL")  # Custom app URL
    APP_EMAIL: Optional[str] = os.getenv("APP_EMAIL")  # For login
    APP_WORKSPACE: Optional[str] = os.getenv("APP_WORKSPACE")  # Workspace URL if applicable

    # Browser Configuration
    HEADLESS: bool = os.getenv("HEADLESS", "false").lower() == "true"
    SCREENSHOT_DELAY: int = int(os.getenv("SCREENSHOT_DELAY", "500"))
    MAX_WAIT_TIME: int = int(os.getenv("MAX_WAIT_TIME", "10000"))
    VIEWPORT_WIDTH: int = 1920
    VIEWPORT_HEIGHT: int = 1080

    # Output Configuration
    OUTPUT_DIR: Path = Path(os.getenv("OUTPUT_DIR", "./outputs"))
    DATASET_DIR: Path = Path(os.getenv("DATASET_DIR", "./dataset"))
    SAVE_VIDEO: bool = os.getenv("SAVE_VIDEO", "false").lower() == "true"

    # Cookie Storage (will be set dynamically based on app)
    @classmethod
    def get_cookie_file(cls, app_name: str) -> Path:
        """Get cookie file path for specific app"""
        return Path(f"./{app_name.lower()}_cookies.json")

    # Screenshot Configuration
    SCREENSHOT_FORMAT: str = "png"
    SCREENSHOT_QUALITY: int = 90

    # Timeout Configuration
    DEFAULT_TIMEOUT: int = 30000  # 30 seconds
    NAVIGATION_TIMEOUT: int = 60000  # 60 seconds

    @classmethod
    def validate(cls) -> None:
        """Validate required configuration"""
        if not cls.GEMINI_API_KEY and not cls.OPENAI_API_KEY:
            raise ValueError(
                "At least one API key (GEMINI_API_KEY or OPENAI_API_KEY) must be set"
            )

        # Create directories
        cls.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        cls.DATASET_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_model_config(cls) -> dict:
        """Get LiteLLM configuration"""
        config = {
            "primary_model": cls.PRIMARY_MODEL,
            "fallback_models": [cls.FALLBACK_MODEL],
            "timeout": 60,
            "max_retries": 2,
        }

        # Set API keys for litellm
        if cls.GEMINI_API_KEY:
            os.environ["GEMINI_API_KEY"] = cls.GEMINI_API_KEY
        if cls.OPENAI_API_KEY:
            os.environ["OPENAI_API_KEY"] = cls.OPENAI_API_KEY

        return config

# Validate configuration on import
Config.validate()
