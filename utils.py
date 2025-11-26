"""
Utility functions for the Linear Visual Agent
"""
import json
import re
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime


def sanitize_filename(filename: str, max_length: int = 50) -> str:
    """
    Sanitize a filename by removing invalid characters

    Args:
        filename: Original filename
        max_length: Maximum length for filename

    Returns:
        Sanitized filename
    """
    # Remove invalid characters
    sanitized = re.sub(r'[<>:"/\\|?*]', '', filename)

    # Replace spaces with underscores
    sanitized = sanitized.replace(' ', '_')

    # Lowercase
    sanitized = sanitized.lower()

    # Remove consecutive underscores
    sanitized = re.sub(r'_+', '_', sanitized)

    # Trim to max length
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length]

    # Remove trailing underscores
    sanitized = sanitized.rstrip('_')

    return sanitized


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """
    Format datetime as timestamp string

    Args:
        dt: Datetime object (uses now if None)

    Returns:
        Formatted timestamp string
    """
    if dt is None:
        dt = datetime.now()

    return dt.strftime("%Y%m%d_%H%M%S")


def parse_task_name(task: str) -> str:
    """
    Parse task string into a clean folder name

    Args:
        task: Task description

    Returns:
        Cleaned task name for folder
    """
    # Take first 50 chars
    name = task[:50]

    # Sanitize
    name = sanitize_filename(name)

    # Add timestamp
    timestamp = format_timestamp()

    return f"{name}_{timestamp}"


def load_json(file_path: Path) -> Dict:
    """
    Safely load JSON file

    Args:
        file_path: Path to JSON file

    Returns:
        Parsed JSON dict
    """
    try:
        with open(file_path, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading JSON from {file_path}: {e}")
        return {}


def save_json(data: Dict, file_path: Path, indent: int = 2) -> bool:
    """
    Safely save JSON file

    Args:
        data: Data to save
        file_path: Path to save to
        indent: JSON indentation

    Returns:
        Success status
    """
    try:
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=indent)
        return True
    except Exception as e:
        print(f"Error saving JSON to {file_path}: {e}")
        return False


def extract_json_from_text(text: str) -> Optional[Dict]:
    """
    Extract JSON from text that may contain markdown code blocks

    Args:
        text: Text potentially containing JSON

    Returns:
        Parsed JSON dict or None
    """
    # Remove markdown code blocks
    cleaned = text.strip()

    # Remove ```json and ```
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]

    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]

    cleaned = cleaned.strip()

    # Try to parse
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try to find JSON object in text
        json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except:
                pass

    return None


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """
    Truncate text to maximum length

    Args:
        text: Text to truncate
        max_length: Maximum length
        suffix: Suffix to add if truncated

    Returns:
        Truncated text
    """
    if len(text) <= max_length:
        return text

    return text[:max_length - len(suffix)] + suffix


def format_duration(seconds: float) -> str:
    """
    Format duration in seconds to human-readable string

    Args:
        seconds: Duration in seconds

    Returns:
        Formatted string (e.g., "1m 23s")
    """
    if seconds < 60:
        return f"{int(seconds)}s"

    minutes = int(seconds // 60)
    remaining_seconds = int(seconds % 60)

    return f"{minutes}m {remaining_seconds}s"


def estimate_cost(tokens: int, model: str = "gemini") -> float:
    """
    Estimate cost based on token usage

    Args:
        tokens: Number of tokens used
        model: Model name

    Returns:
        Estimated cost in USD
    """
    # Rough estimates (per 1M tokens)
    pricing = {
        "gemini": 0.075,  # Gemini 2.0 Flash input
        "gpt-4o": 2.50,   # GPT-4o input
        "claude": 3.00    # Claude Sonnet
    }

    # Get price per token
    price_per_million = pricing.get(model.lower().split("/")[0], 0.10)
    price_per_token = price_per_million / 1_000_000

    return tokens * price_per_token


def validate_linear_task(task: str) -> tuple[bool, str]:
    """
    Validate that a task is appropriate for Linear

    Args:
        task: Task description

    Returns:
        (is_valid, error_message)
    """
    if not task or len(task.strip()) == 0:
        return False, "Task cannot be empty"

    if len(task) < 5:
        return False, "Task too short (minimum 5 characters)"

    if len(task) > 500:
        return False, "Task too long (maximum 500 characters)"

    # Check for common Linear entities
    linear_keywords = [
        "project", "issue", "label", "triage", "assign",
        "create", "add", "move", "update", "invite", "team"
    ]

    task_lower = task.lower()
    has_keyword = any(keyword in task_lower for keyword in linear_keywords)

    if not has_keyword:
        return False, f"Task doesn't seem Linear-related. Try mentioning: {', '.join(linear_keywords[:5])}"

    return True, ""


def get_latest_output_dir(base_dir: Path = Path("./outputs")) -> Optional[Path]:
    """
    Get the most recently created output directory

    Args:
        base_dir: Base outputs directory

    Returns:
        Path to latest directory or None
    """
    if not base_dir.exists():
        return None

    dirs = [d for d in base_dir.iterdir() if d.is_dir()]

    if not dirs:
        return None

    # Sort by modification time
    latest = max(dirs, key=lambda d: d.stat().st_mtime)

    return latest


def count_screenshots(output_dir: Path) -> int:
    """
    Count screenshots in an output directory

    Args:
        output_dir: Output directory path

    Returns:
        Number of screenshots
    """
    if not output_dir.exists():
        return 0

    return len(list(output_dir.glob("*.png")))


def generate_task_id() -> str:
    """
    Generate a unique task ID

    Returns:
        Unique ID string
    """
    import uuid
    return str(uuid.uuid4())[:8]


def parse_linear_url(url: str) -> Dict[str, Optional[str]]:
    """
    Parse a Linear URL to extract workspace, team, issue, etc.

    Args:
        url: Linear URL

    Returns:
        Dict with parsed components
    """
    # Example: https://linear.app/acme/team/ENG/issue/ENG-123

    pattern = r'linear\.app/(?P<workspace>[^/]+)(/team/(?P<team>[^/]+))?(/issue/(?P<issue>[^/]+))?'
    match = re.search(pattern, url)

    if not match:
        return {
            "workspace": None,
            "team": None,
            "issue": None
        }

    return {
        "workspace": match.group("workspace"),
        "team": match.group("team"),
        "issue": match.group("issue")
    }


def format_screenshot_caption(
    action: str,
    target: str,
    result: str
) -> str:
    """
    Format a professional screenshot caption

    Args:
        action: Action performed
        target: Target element
        result: Result of action

    Returns:
        Formatted caption
    """
    action_verbs = {
        "click": "Clicked",
        "type": "Entered",
        "navigate": "Navigated to",
        "wait": "Waited for",
        "select": "Selected"
    }

    verb = action_verbs.get(action, action.capitalize())

    return f"{verb} {target} - {result}"


# Export all utilities
__all__ = [
    'sanitize_filename',
    'format_timestamp',
    'parse_task_name',
    'load_json',
    'save_json',
    'extract_json_from_text',
    'truncate_text',
    'format_duration',
    'estimate_cost',
    'validate_linear_task',
    'get_latest_output_dir',
    'count_screenshots',
    'generate_task_id',
    'parse_linear_url',
    'format_screenshot_caption'
]
