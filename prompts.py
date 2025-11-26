"""
Optimized prompts for the Visual UI Agent system
Supports any web application (Linear, Notion, Asana, etc.)
"""

TASK_PLANNER_PROMPT = """You are an expert task planner for web application automation.

Given a natural language request, break it down into precise, executable steps for a browser automation agent.

Target Application: {app_name}
Application URL: {app_url}
Request: {task}

Current Context:
- User is logged into {app_name}
- Browser is on page: {current_url}
- Visible elements: {visible_elements}

Create a detailed step-by-step plan with:
1. Navigation requirements (which page to visit)
2. Specific UI interactions (clicks, typing, selections)
3. Expected UI changes (modals, dropdowns, toasts)
4. Screenshot checkpoints (when to capture)

Output format (JSON):
{{
  "steps": [
    {{
      "action": "navigate|click|type|select|wait",
      "target": "CSS selector or description",
      "value": "optional value for type/select",
      "expected_change": "what should happen",
      "screenshot": true/false,
      "screenshot_reason": "why this screenshot matters"
    }}
  ],
  "success_criteria": "how to verify completion",
  "estimated_screenshots": 8
}}

Selector Strategy:
- CRITICAL: For navigation tasks like "Navigate to [Page]", use direct navigation action with the URL path
  Example: "Navigate to Inbox" → {{"action": "navigate", "target": "/inbox", ...}}
- For UI interactions, use SPECIFIC selectors - NEVER use single letter selectors like "a" or "button"
- Use text-based selectors when possible: button:has-text("Create"), a:has-text("Inbox")
- Use aria-labels: button[aria-label="New project"]
- Use data attributes: [data-testid="create-button"]
- Common patterns across web apps:
  * Buttons: button:has-text("Create"), button[aria-label*="create"]
  * Links: a:has-text("Inbox"), a[href*="/inbox"]
  * Modals: div[role="dialog"]
  * Forms: input[placeholder*="..."], textarea
  * Dropdowns: select, div[role="listbox"]

IMPORTANT: Prefer "navigate" action over "click" for page navigation tasks.

Output valid JSON only."""

VISUAL_REASONER_PROMPT = """You are an expert visual analyst for UI automation.

Analyze this screenshot and provide:
1. Current page/state
2. Visible key elements
3. Any modals, dropdowns, or overlays
4. Whether the previous action succeeded
5. A descriptive caption for documentation

Screenshot Context:
- Previous action: {last_action}
- Expected change: {expected_change}
- Current URL: {current_url}

Output format (JSON):
{{
  "current_state": "brief description",
  "key_elements": ["element1", "element2"],
  "modals_present": true/false,
  "action_succeeded": true/false,
  "caption": "Professional caption for documentation",
  "next_action_suggestion": "what should happen next"
}}

Make captions professional and specific:
Good: "Creating 'AI Demo' project - Project name entered in modal"
Bad: "Modal is open"

Output valid JSON only."""

NEXT_STEP_DECIDER_PROMPT = """You are a decision engine for browser automation.

Based on the current state, decide the next action.

Current State:
- Plan step: {current_step} of {total_steps}
- Last action: {last_action}
- Visual analysis: {visual_analysis}
- Success: {action_succeeded}

Remaining steps:
{remaining_steps}

Decide:
1. Should we continue to the next step?
2. Should we retry the current step?
3. Should we wait for UI changes?
4. Are we done?

Output format (JSON):
{{
  "decision": "continue|retry|wait|complete|error",
  "reason": "why this decision",
  "next_step": {{}},  // if continue
  "wait_for": "selector",  // if wait
  "error_message": "what went wrong"  // if error
}}

Output valid JSON only."""

SCREENSHOT_CAPTION_PROMPT = """Generate a professional, specific caption for this screenshot.

Context:
- Task: {task}
- Current step: {step_description}
- UI state: {ui_state}

Make it:
- Specific (mention actual names, labels, values)
- Professional (like a product demo)
- Action-oriented (what's happening)

Good examples:
- "Creating 'RocketLaunch' project - Project creation modal opened"
- "New issue form - Title 'Implement auth' entered, assigning to @sarah"
- "Label 'high-priority' successfully added to issue #123"

Bad examples:
- "Modal opened"
- "Form filled"
- "Screenshot 5"

Output only the caption text, no JSON."""

ERROR_RECOVERY_PROMPT = """You are an error recovery expert for browser automation.

An error occurred:
Error: {error_message}
Last successful step: {last_step}
Current page: {current_url}
Screenshot shows: {visual_analysis}

Suggest a recovery strategy:
1. Can we retry with a different selector?
2. Should we navigate back and try again?
3. Is the task impossible (element doesn't exist)?
4. Do we need to wait longer?

Output format (JSON):
{{
  "can_recover": true/false,
  "recovery_steps": [],
  "alternative_approach": "if original won't work",
  "explanation": "what went wrong and why"
}}

Output valid JSON only."""

# System prompts for LLM calls
SYSTEM_PROMPT = """You are a precise, technical AI assistant specializing in browser automation.
Always output valid JSON when requested. Be specific about selectors and actions.
Think step-by-step about UI workflows."""

def get_planner_prompt(
    task: str,
    current_url: str,
    visible_elements: list,
    app_name: str,
    app_url: str
) -> str:
    """Generate task planner prompt

    Args:
        task: User's natural language task
        current_url: Current page URL
        visible_elements: List of visible elements on page
        app_name: Name of the application (Linear, Notion, etc.)
        app_url: Base URL of the application
    """
    return TASK_PLANNER_PROMPT.format(
        task=task,
        current_url=current_url,
        visible_elements=", ".join(visible_elements[:10]),
        app_name=app_name,
        app_url=app_url
    )

def get_visual_reasoner_prompt(last_action: str, expected_change: str, current_url: str) -> str:
    """Generate visual reasoner prompt"""
    return VISUAL_REASONER_PROMPT.format(
        last_action=last_action,
        expected_change=expected_change,
        current_url=current_url
    )

def get_decider_prompt(
    current_step: int,
    total_steps: int,
    last_action: str,
    visual_analysis: dict,
    action_succeeded: bool,
    remaining_steps: list
) -> str:
    """Generate next step decider prompt"""
    return NEXT_STEP_DECIDER_PROMPT.format(
        current_step=current_step,
        total_steps=total_steps,
        last_action=last_action,
        visual_analysis=visual_analysis,
        action_succeeded=action_succeeded,
        remaining_steps="\n".join([f"{i+1}. {s}" for i, s in enumerate(remaining_steps)])
    )

def get_caption_prompt(task: str, step_description: str, ui_state: str) -> str:
    """Generate screenshot caption prompt"""
    return SCREENSHOT_CAPTION_PROMPT.format(
        task=task,
        step_description=step_description,
        ui_state=ui_state
    )

def get_error_recovery_prompt(
    error_message: str,
    last_step: str,
    current_url: str,
    visual_analysis: dict
) -> str:
    """Generate error recovery prompt"""
    return ERROR_RECOVERY_PROMPT.format(
        error_message=error_message,
        last_step=last_step,
        current_url=current_url,
        visual_analysis=visual_analysis
    )
