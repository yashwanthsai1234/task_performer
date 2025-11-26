"""
LangGraph-based visual agent for web application automation

4-Node Architecture:
1. Planner: Breaks down task into steps
2. Executor: Executes browser actions
3. VisualReasoner: Analyzes screenshots
4. Decider: Decides next action
"""
import asyncio
from typing import Dict, List, TypedDict, Annotated, Optional
from datetime import datetime
import operator

from langgraph.graph import StateGraph, END
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from playwright_core import WebBrowser
from llm_utils import get_llm_client
from prompts import (
    get_planner_prompt,
    get_visual_reasoner_prompt,
    get_decider_prompt,
    get_caption_prompt,
    get_error_recovery_prompt
)
from config import Config
from app_config import AppConfig, LINEAR_CONFIG

console = Console()

class AgentState(TypedDict):
    """State passed between nodes"""
    # Input
    task: str
    task_name: str

    # Planning
    plan: Optional[Dict]
    steps: List[Dict]
    current_step_index: int

    # Execution
    current_step: Optional[Dict]
    last_action: Optional[str]
    last_action_result: Optional[bool]

    # Visual reasoning
    screenshots: List[Dict]
    last_screenshot_analysis: Optional[Dict]

    # Decision
    decision: Optional[str]
    should_continue: bool
    error_message: Optional[str]

    # Browser
    current_url: str
    visible_elements: List[str]

    # Metadata
    iteration_count: int
    max_iterations: int
    retry_count: int

class LinearAgent:
    """
    LangGraph agent for automating web applications
    """

    def __init__(self, app_config: AppConfig = None):
        self.app_config = app_config or LINEAR_CONFIG
        self.browser = WebBrowser(app_config=self.app_config)
        self.llm = get_llm_client()
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow"""

        # Create graph
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("planner", self.planner_node)
        workflow.add_node("visual_confirmer", self.visual_confirmer_node)  # NEW: Pre-execution vision check
        workflow.add_node("executor", self.executor_node)
        workflow.add_node("visual_reasoner", self.visual_reasoner_node)
        workflow.add_node("decider", self.decider_node)

        # Define edges
        workflow.set_entry_point("planner")

        workflow.add_edge("planner", "visual_confirmer")  # Vision confirms selector before execution
        workflow.add_edge("visual_confirmer", "executor")  # Execute with confirmed selector
        workflow.add_edge("executor", "visual_reasoner")   # Verify result after execution
        workflow.add_edge("visual_reasoner", "decider")

        # Conditional edge from decider
        workflow.add_conditional_edges(
            "decider",
            self._should_continue,
            {
                "continue": "visual_confirmer",  # Continue to next step (visual confirm → execute)
                "complete": END,
                "error": END
            }
        )

        return workflow.compile()

    def _should_continue(self, state: AgentState) -> str:
        """Decide whether to continue, complete, or error"""
        if state.get("error_message"):
            return "error"

        if not state.get("should_continue"):
            return "complete"

        if state.get("iteration_count", 0) >= state.get("max_iterations", 20):
            console.print("[yellow]Max iterations reached[/yellow]")
            return "complete"

        return "continue"

    async def planner_node(self, state: AgentState) -> Dict:
        """
        Node 1: Task Planner
        Breaks down the task into executable steps
        """
        console.print("\n[bold cyan]PLANNER[/bold cyan]")
        console.print(f"[cyan]Task: {state['task']}[/cyan]")

        try:
            # Get current context
            visible_elements = await self.browser.get_visible_elements()

            # Print the visible elements list for debugging
            console.print(f"[dim]Visible elements on page ({len(visible_elements)} items):[/dim]")
            for i, elem in enumerate(visible_elements[:20], 1):  # Show first 20
                console.print(f"[dim]  {i}. {elem}[/dim]")
            if len(visible_elements) > 20:
                console.print(f"[dim]  ... and {len(visible_elements) - 20} more[/dim]")

            # Generate plan
            prompt = get_planner_prompt(
                task=state['task'],
                current_url=state.get('current_url', self.app_config.base_url),
                visible_elements=visible_elements,
                app_name=self.app_config.name,
                app_url=self.app_config.base_url
            )

            messages = [{"role": "user", "content": prompt}]
            plan_response = await self.llm.complete_json(messages, temperature=0.3)

            console.print(f"[green]Plan generated with {len(plan_response['steps'])} steps[/green]")

            return {
                "plan": plan_response,
                "steps": plan_response["steps"],
                "current_step_index": 0,
                "visible_elements": visible_elements,
                "current_url": self.browser.page.url
            }

        except Exception as e:
            console.print(f"[red]Planning error: {e}[/red]")
            return {
                "error_message": f"Planning failed: {e}",
                "should_continue": False
            }

    async def visual_confirmer_node(self, state: AgentState) -> Dict:
        """
        Node 1.5: Visual Confirmer
        Takes screenshot BEFORE execution and confirms/corrects the selector using vision
        Uses: DOM list + Vision + URL context
        """
        console.print("\n[bold cyan]VISUAL CONFIRMER[/bold cyan]")

        step_index = state.get("current_step_index", 0)
        steps = state.get("steps", [])

        if step_index >= len(steps):
            return {}

        current_step = steps[step_index]
        action = current_step.get("action")
        planned_target = current_step.get("target", "")

        console.print(f"[cyan]Confirming selector for: {action} → {planned_target}[/cyan]")

        # Take screenshot BEFORE executing the action
        screenshot = await self.browser.smart_screenshot(
            reason=f"Pre-execution confirmation: {action}",
            task_name=state['task_name'],
            wait_for_stability=True
        )

        # For navigate actions, no need to confirm - just use the URL
        if action == "navigate":
            console.print("[green]Navigate action - no selector confirmation needed[/green]")
            return {
                "confirmed_selector": planned_target,
                "vision_confirmed": True
            }

        # For click/type actions, use vision to confirm/correct the selector
        if action in ["click", "type"]:
            try:
                confirmation_prompt = f"""
You are analyzing a screenshot to confirm or correct a selector for browser automation.

Task: {state['task']}
Current Step: {action} on element
Planned Selector: {planned_target}
Current URL: {self.browser.page.url}
App: {self.app_config.name}

Your job:
1. Look at the screenshot and identify the element that should be clicked/typed into
2. Verify if the planned selector is correct
3. If incorrect, provide the ACTUAL selector you see

Look for:
- Buttons: Check aria-label, text content, data attributes
- Icons: Check aria-label, title, parent button
- Inputs: Check placeholder, name, aria-label
- Links: Check href, text content

YOU MUST output ONLY valid JSON in this EXACT format:
{{
  "selector_correct": true or false,
  "confirmed_selector": "the correct selector to use",
  "reasoning": "what you see in the screenshot",
  "element_description": "describe the element (e.g., 'magnifying glass icon in top-right')"
}}

CRITICAL: Output ONLY the JSON object. No other text.
"""

                console.print("[cyan]Asking vision to confirm selector...[/cyan]")
                vision_result = await self.llm.analyze_screenshot(
                    screenshot_path=screenshot["path"],
                    prompt=confirmation_prompt
                )

                selector_correct = vision_result.get("selector_correct", False)
                confirmed_selector = vision_result.get("confirmed_selector", planned_target)
                reasoning = vision_result.get("reasoning", "N/A")
                element_desc = vision_result.get("element_description", "N/A")

                console.print(f"[cyan]Vision analysis:[/cyan]")
                console.print(f"  Selector correct: {selector_correct}")
                console.print(f"  Element: {element_desc}")
                console.print(f"  Reasoning: {reasoning}")

                if not selector_correct:
                    console.print(f"[yellow]Correcting selector:[/yellow]")
                    console.print(f"  Planned:   {planned_target}")
                    console.print(f"  Confirmed: {confirmed_selector}")

                    # Update the step with the confirmed selector
                    current_step["target"] = confirmed_selector
                    steps[step_index] = current_step
                else:
                    console.print(f"[green]✓ Selector confirmed: {confirmed_selector}[/green]")

                return {
                    "steps": steps,
                    "confirmed_selector": confirmed_selector,
                    "vision_confirmed": True
                }

            except Exception as e:
                console.print(f"[yellow]Vision confirmation failed: {e}[/yellow]")
                console.print("[yellow]Proceeding with original selector...[/yellow]")
                return {
                    "confirmed_selector": planned_target,
                    "vision_confirmed": False
                }

        # For other actions (wait, etc.), no confirmation needed
        return {
            "confirmed_selector": planned_target,
            "vision_confirmed": True
        }

    async def executor_node(self, state: AgentState) -> Dict:
        """
        Node 2: Executor
        Executes the current step's browser action
        """
        console.print("\n[bold cyan]EXECUTOR[/bold cyan]")

        step_index = state.get("current_step_index", 0)
        steps = state.get("steps", [])

        if step_index >= len(steps):
            console.print("[yellow]No more steps to execute[/yellow]")
            return {
                "should_continue": False,
                "current_step": None
            }

        current_step = steps[step_index]
        console.print(f"[cyan]Step {step_index + 1}/{len(steps)}: {current_step.get('action')}[/cyan]")

        action_result = False

        try:
            action = current_step.get("action")
            target = current_step.get("target", "")
            value = current_step.get("value", "")

            # Execute action
            if action == "navigate":
                # Handle relative URLs by prepending base_url
                if target.startswith("/"):
                    full_url = self.app_config.base_url + target
                else:
                    full_url = target
                await self.browser.page.goto(full_url, wait_until="domcontentloaded")
                action_result = True
                console.print(f"[green]Navigated to {full_url}[/green]")

            elif action == "click":
                action_result = await self.browser.safe_click(target)

            elif action == "type":
                action_result = await self.browser.safe_type(target, value)

            elif action == "wait":
                wait_time = int(value) if value else 2000
                await asyncio.sleep(wait_time / 1000)
                action_result = True

            elif action == "wait_for_element":
                try:
                    await self.browser.page.wait_for_selector(target, timeout=10000)
                    action_result = True
                except Exception:
                    action_result = False

            else:
                console.print(f"[yellow]Unknown action: {action}[/yellow]")
                action_result = False

            # Wait for any UI changes to settle
            if action_result:
                await self.browser.wait_for_dom_stability()

            # Take screenshot if specified or for key actions
            should_screenshot = current_step.get("screenshot", False) or action in ["click", "type"]

            # Build screenshots list
            screenshots = state.get("screenshots", [])
            if should_screenshot:
                screenshot_data = await self.browser.smart_screenshot(
                    reason=current_step.get("screenshot_reason", f"After {action}"),
                    task_name=state["task_name"]
                )
                if screenshot_data:  # Only add if screenshot succeeded
                    screenshots = screenshots + [screenshot_data]

            return {
                "current_step": current_step,
                "last_action": f"{action} on {target}",
                "last_action_result": action_result,
                "screenshots": screenshots,
                "current_url": self.browser.page.url,
                "iteration_count": state.get("iteration_count", 0) + 1
            }

        except Exception as e:
            console.print(f"[red]Execution error: {e}[/red]")
            return {
                "current_step": current_step,
                "last_action": f"Failed: {current_step.get('action')}",
                "last_action_result": False,
                "error_message": str(e),
                "iteration_count": state.get("iteration_count", 0) + 1
            }

    async def visual_reasoner_node(self, state: AgentState) -> Dict:
        """
        Node 3: Visual Reasoner
        Analyzes the latest screenshot to verify action success
        """
        console.print("\n[bold cyan]VISUAL REASONER[/bold cyan]")

        screenshots = state.get("screenshots", [])
        if not screenshots:
            console.print("[yellow]No screenshots to analyze[/yellow]")
            return {
                "last_screenshot_analysis": {
                    "action_succeeded": state.get("last_action_result", False),
                    "current_state": "No screenshot available"
                }
            }

        latest_screenshot = screenshots[-1]

        try:
            # Analyze screenshot
            current_step = state.get("current_step", {})
            last_action = state.get("last_action", "unknown")

            prompt = get_visual_reasoner_prompt(
                last_action=last_action,
                expected_change=current_step.get("expected_change", "UI update"),
                current_url=state.get("current_url", "")
            )

            analysis = await self.llm.analyze_screenshot(
                screenshot_path=latest_screenshot["path"],
                prompt=prompt
            )

            console.print(f"[green]Analysis: {analysis.get('current_state', 'Unknown')}[/green]")
            console.print(f"[dim]Success: {analysis.get('action_succeeded', False)}[/dim]")

            # Generate caption
            caption_prompt = get_caption_prompt(
                task=state["task"],
                step_description=last_action,
                ui_state=analysis.get("current_state", "")
            )

            caption = await self.llm.complete(
                messages=[{"role": "user", "content": caption_prompt}],
                temperature=0.5,
                max_tokens=100
            )

            # Update screenshot with caption
            latest_screenshot["caption"] = caption.strip()
            latest_screenshot["analysis"] = analysis

            console.print(f"[green]Caption: {caption.strip()}[/green]")

            return {
                "last_screenshot_analysis": analysis,
                "screenshots": screenshots  # Updated with caption
            }

        except Exception as e:
            console.print(f"[red]Visual reasoning error: {e}[/red]")
            return {
                "last_screenshot_analysis": {
                    "action_succeeded": state.get("last_action_result", False),
                    "error": str(e)
                }
            }

    def _move_to_next_step(self, step_index: int, steps: List[Dict]) -> Dict:
        """Helper: Move to next step or complete"""
        next_step_index = step_index + 1
        if next_step_index >= len(steps):
            return {
                "decision": "complete",
                "should_continue": False
            }
        return {
            "decision": "continue",
            "should_continue": True,
            "current_step_index": next_step_index,
            "retry_count": 0
        }

    async def decider_node(self, state: AgentState) -> Dict:
        """
        Node 4: Decider
        Decides whether to continue, retry, or complete
        """
        console.print("\n[bold cyan]DECIDER[/bold cyan]")

        step_index = state.get("current_step_index", 0)
        steps = state.get("steps", [])
        analysis = state.get("last_screenshot_analysis") or {}
        action_succeeded = analysis.get("action_succeeded", False)

        try:
            # Prepare decision prompt
            remaining_steps = steps[step_index + 1:]  # Python handles out of bounds

            prompt = get_decider_prompt(
                current_step=step_index + 1,
                total_steps=len(steps),
                last_action=state.get("last_action", ""),
                visual_analysis=analysis,
                action_succeeded=action_succeeded,
                remaining_steps=[s.get("action", "") if s else "" for s in remaining_steps]
            )

            messages = [{"role": "user", "content": prompt}]
            decision_response = await self.llm.complete_json(messages, temperature=0.3)

            decision = decision_response.get("decision", "continue")
            console.print(f"[green]Decision: {decision}[/green]")
            console.print(f"[dim]Reason: {decision_response.get('reason', '')}[/dim]")

            # Handle complete/error
            if decision in ["complete", "error"]:
                return {
                    "decision": decision,
                    "should_continue": False,
                    "error_message": decision_response.get("error_message") if decision == "error" else None
                }

            # Handle retry with limit
            if decision == "retry":
                retry_count = state.get("retry_count", 0)
                if retry_count >= 2:  # Max 2 retries per step
                    console.print("[yellow]Max retries reached, moving to next step[/yellow]")
                    return self._move_to_next_step(step_index, steps)

                return {
                    "decision": "retry",
                    "should_continue": True,
                    "current_step_index": step_index,
                    "retry_count": retry_count + 1
                }

            # Handle wait
            if decision == "wait":
                wait_selector = decision_response.get("wait_for", "")
                if wait_selector:
                    try:
                        await self.browser.page.wait_for_selector(wait_selector, timeout=5000)
                    except Exception:
                        pass  # Timeout is acceptable
                return {
                    "decision": "wait",
                    "should_continue": True,
                    "current_step_index": step_index,
                    "retry_count": 0
                }

            # Handle continue (move to next step)
            return self._move_to_next_step(step_index, steps)

        except Exception as e:
            console.print(f"[red]Decision error: {e}[/red]")
            return {
                "decision": "error",
                "should_continue": False,
                "error_message": str(e)
            }

    async def run(self, task: str) -> Dict:
        """
        Execute the agent workflow

        Args:
            task: Natural language task description

        Returns:
            Final state with results
        """
        console.print(f"\n[bold green]Starting {self.app_config.name} Agent[/bold green]")
        console.print(f"[cyan]Task: {task}[/cyan]")

        # Initialize browser
        await self.browser.initialize()
        login_success = await self.browser.navigate_to_app(task_name=task)

        if not login_success:
            return {
                "success": False,
                "error": f"Failed to login to {self.app_config.name}"
            }

        # Get screenshots from navigation (currently just homepage)
        login_screenshots = self.browser.get_screenshot_summary()

        # Verify if we're already logged in using vision (check homepage screenshot)
        console.print("\n[cyan]Checking login state with vision LLM...[/cyan]")
        if login_screenshots:
            latest_screenshot = login_screenshots[-1]
            verification_prompt = f"""
            Analyze this screenshot and determine the page type.

            Look for these indicators:
            - LOGIN PAGE: email/password input fields, "Sign in" or "Login" buttons, authentication forms
            - WORKSPACE: navigation sidebar, project lists, issue lists, user profile menu, dashboard content
            - HOMEPAGE: promotional content, "Get Started" buttons, product marketing, pricing information

            Current URL: {self.browser.page.url}
            App: {self.app_config.name}

            YOU MUST output ONLY valid JSON in this EXACT format:
            {{
              "page_type": "login_page" or "workspace" or "homepage" or "unknown",
              "is_logged_in": true or false,
              "confidence": "high" or "medium" or "low",
              "reasoning": "brief explanation of what you see"
            }}

            CRITICAL: Output ONLY the JSON object. No other text.
            """

            try:
                vision_result = await self.llm.analyze_screenshot(
                    screenshot_path=latest_screenshot["path"],
                    prompt=verification_prompt
                )

                # Provide defaults in case JSON parsing failed
                page_type = vision_result.get("page_type", "unknown")
                is_logged_in = vision_result.get("is_logged_in", False)

                # If parsing failed (no page_type key), assume not logged in
                if "page_type" not in vision_result:
                    console.print("[yellow]Vision response parsing failed, assuming not logged in[/yellow]")
                    is_logged_in = False
                    page_type = "unknown"

                console.print(f"[cyan]Vision analysis: {page_type}, logged_in={is_logged_in}[/cyan]")
                console.print(f"[dim]Reasoning: {vision_result.get('reasoning', 'N/A')}[/dim]")

                if not is_logged_in or page_type in ["login_page", "homepage"]:
                    console.print("[red]⚠ Vision LLM detected you're NOT logged in![/red]")
                    console.print(f"[yellow]Detected page type: {page_type}[/yellow]")
                    console.print("[cyan]Cookies failed to auto-login. Navigating to login page...[/cyan]\n")

                    # Navigate to login page first
                    console.print(f"[cyan]Navigating to login page: {self.app_config.login_url}...[/cyan]")
                    await self.browser.page.goto(self.app_config.login_url, wait_until="domcontentloaded", timeout=60000)
                    await asyncio.sleep(3)

                    # Take screenshot of login page
                    login_page_screenshot = await self.browser.smart_screenshot(
                        reason="Login page",
                        task_name=task,
                        wait_for_stability=True
                    )
                    if login_page_screenshot:
                        login_page_screenshot["caption"] = f"{self.app_config.name} login page"
                        self.browser.screenshots[-1] = login_page_screenshot

                    # Call do_manual_login() to handle manual login flow
                    console.print("[cyan]Triggering manual login flow...[/cyan]\n")
                    manual_login_success = await self.browser.do_manual_login(task_name=task)

                    if not manual_login_success:
                        console.print("[red]Manual login failed![/red]")
                        raise Exception("Manual login failed")

                    # After manual login completes, verify with vision using 10-second polling
                    console.print("\n[cyan]Manual login completed. Verifying with vision (polling every 10s)...[/cyan]")

                    max_verification_attempts = 2
                    verification_success = False

                    for attempt in range(1, max_verification_attempts + 1):
                        console.print(f"\n[yellow]═══════════════════════════════════════════════════════════[/yellow]")
                        console.print(f"[bold yellow]Login Verification Attempt {attempt}/{max_verification_attempts}[/bold yellow]")
                        console.print(f"[yellow]═══════════════════════════════════════════════════════════[/yellow]")
                        console.print(f"[cyan]Checking login status every 10 seconds (max 60 seconds)...[/cyan]\n")

                        # Poll every 10 seconds for up to 60 seconds (6 checks)
                        for check_num in range(1, 7):  # 6 checks × 10 seconds = 60 seconds
                            console.print(f"[dim]Check {check_num}/6 - waiting 10 seconds...[/dim]")
                            await asyncio.sleep(10)

                            # Take new screenshot and verify
                            console.print(f"[cyan]Check {check_num}/6: Taking screenshot and checking with vision...[/cyan]")
                            retry_screenshot = await self.browser.smart_screenshot(
                                reason=f"Login verification attempt {attempt}, check {check_num}",
                                task_name=task,
                                wait_for_stability=True
                            )

                            if retry_screenshot:
                                retry_vision_result = await self.llm.analyze_screenshot(
                                    screenshot_path=retry_screenshot["path"],
                                    prompt=verification_prompt
                                )

                                retry_is_logged_in = retry_vision_result.get("is_logged_in", False)
                                retry_page_type = retry_vision_result.get("page_type", "unknown")

                                console.print(f"[cyan]Vision check {check_num}: {retry_page_type}, logged_in={retry_is_logged_in}[/cyan]")

                                if retry_is_logged_in and retry_page_type == "workspace":
                                    console.print(f"[green]✓ Vision confirmed: Successfully logged in! (after {check_num * 10}s)[/green]")
                                    verification_success = True
                                    break
                                else:
                                    console.print(f"[yellow]Not logged in yet, continuing polling...[/yellow]")

                        # If we found success in the polling loop, break outer loop
                        if verification_success:
                            break
                        else:
                            console.print(f"[red]Still not logged in after 60s (attempt {attempt}/{max_verification_attempts})[/red]")

                    # After all attempts, check if we succeeded
                    if not verification_success:
                        console.print("\n[red]═══════════════════════════════════════════════════════════[/red]")
                        console.print("[bold red]ABORT: Failed to login after 2 attempts (120s total)[/bold red]")
                        console.print("[red]═══════════════════════════════════════════════════════════[/red]")
                        console.print("[red]Real Problem: You need to complete the login manually in the browser[/red]")
                        console.print("[red]Vision LLM consistently detects login/homepage, not workspace[/red]")
                        console.print("[yellow]Proceeding anyway, but task will likely fail...[/yellow]\n")

                else:
                    console.print(f"[green]✓ Vision confirmed: Logged in to workspace[/green]")

            except Exception as e:
                console.print(f"[yellow]Vision verification failed: {e}[/yellow]")
                console.print("[yellow]Proceeding without vision verification...[/yellow]")

        # Wait a bit more to ensure we're fully on the workspace page
        await asyncio.sleep(3)
        console.print(f"[green]Ready to start task. Current page: {self.browser.page.url}[/green]")

        # Initial state
        initial_state: AgentState = {
            "task": task,
            "task_name": task,
            "plan": None,
            "steps": [],
            "current_step_index": 0,
            "current_step": None,
            "last_action": None,
            "last_action_result": None,
            "screenshots": login_screenshots,  # Include homepage and login page screenshots
            "last_screenshot_analysis": None,
            "decision": None,
            "should_continue": True,
            "error_message": None,
            "current_url": self.browser.page.url,
            "visible_elements": [],
            "iteration_count": 0,
            "max_iterations": 20,
            "retry_count": 0
        }

        # Run graph
        try:
            final_state = await self.graph.ainvoke(initial_state)

            # Export results to dataset
            await self._generate_dataset_summary(final_state)

            # Cleanup
            await self.browser.close()

            # Print summary
            self._print_summary(final_state)

            app_name = self.app_config.name.lower()
            safe_task_name = task.lower().replace(" ", "_").replace("/", "_").replace("\\", "_")
            task_dir = Config.DATASET_DIR / app_name / safe_task_name

            return {
                "success": not final_state.get("error_message"),
                "task": task,
                "screenshots": len(final_state.get("screenshots", [])),
                "iterations": final_state.get("iteration_count", 0),
                "error": final_state.get("error_message"),
                "task_dir": task_dir,
                "report_file": task_dir / "report.md"
            }

        except Exception as e:
            console.print(f"[red]Agent error: {e}[/red]")
            await self.browser.close()
            return {
                "success": False,
                "error": str(e)
            }

    async def _generate_markdown_summary(self, state: AgentState) -> None:
        """Generate markdown summary with screenshots"""
        task_name = state["task_name"]
        task_dir = Config.OUTPUT_DIR / task_name
        summary_file = task_dir / "SUMMARY.md"

        screenshots = state.get("screenshots", [])

        # Build markdown
        md_lines = [
            f"# {state['task']}\n",
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
            f"**Total Screenshots:** {len(screenshots)}\n",
            f"**Iterations:** {state.get('iteration_count', 0)}\n",
            "---\n"
        ]

        # Add plan
        plan = state.get("plan", {})
        if plan:
            md_lines.append("## Plan\n")
            for i, step in enumerate(plan.get("steps", []), 1):
                md_lines.append(f"{i}. **{step.get('action')}**: {step.get('target', '')} - {step.get('expected_change', '')}\n")
            md_lines.append("\n---\n")

        # Add screenshots
        md_lines.append("## Screenshots\n")
        for i, screenshot in enumerate(screenshots, 1):
            caption = screenshot.get("caption", f"Screenshot {i}")
            filename = screenshot.get("filename", "")
            url = screenshot.get("url", "")

            md_lines.append(f"### {i}. {caption}\n")
            md_lines.append(f"![{caption}](./{filename})\n")
            md_lines.append(f"**URL:** `{url}`\n")
            md_lines.append(f"**Timestamp:** {screenshot.get('timestamp', '')}\n\n")

        # Write file
        with open(summary_file, 'w') as f:
            f.writelines(md_lines)

        console.print(f"[green]Summary generated: {summary_file}[/green]")

    async def _generate_dataset_summary(self, state: AgentState) -> None:
        """Generate report.md file in dataset/{app}/{task_name}/"""
        app_name = self.app_config.name.lower()
        task = state['task']

        # Sanitize task name to create valid directory name
        safe_task_name = task.lower().replace(" ", "_").replace("/", "_").replace("\\", "_")
        task_dir = Config.DATASET_DIR / app_name / safe_task_name
        task_dir.mkdir(parents=True, exist_ok=True)

        report_file = task_dir / "report.md"
        screenshots = state.get("screenshots", [])

        # Build markdown with screenshot descriptions
        md_lines = [
            f"# Task Report: {task}\n\n",
            f"**Application:** {self.app_config.name}\n",
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
            f"**Total Screenshots:** {len(screenshots)}\n\n",
            "---\n\n"
        ]

        # Add each screenshot with description
        for i, screenshot in enumerate(screenshots, 1):
            filename = screenshot.get("filename", "")
            caption = screenshot.get("caption", f"Screenshot {i}")
            url = screenshot.get("url", "")
            timestamp = screenshot.get("timestamp", "")

            md_lines.append(f"## {i}. {filename}\n\n")
            md_lines.append(f"**Description:** {caption}\n\n")
            md_lines.append(f"**URL:** {url}\n\n")
            md_lines.append(f"**Timestamp:** {timestamp}\n\n")
            md_lines.append("---\n\n")

        # Write report file
        with open(report_file, 'w') as f:
            f.writelines(md_lines)

        console.print(f"[green]Report saved: {report_file}[/green]")

    def _cleanup_temp_screenshots(self) -> None:
        """Clean up temporary screenshots after task completion"""
        import shutil
        temp_dir = Config.DATASET_DIR / "temp"

        if temp_dir.exists():
            try:
                # Count files before deletion
                temp_files = list(temp_dir.glob("*.png"))
                file_count = len(temp_files)

                # Delete temp directory and all contents
                shutil.rmtree(temp_dir)

                console.print(f"[dim]✓ Cleaned up {file_count} temporary screenshot(s)[/dim]")
            except Exception as e:
                console.print(f"[yellow]Failed to cleanup temp screenshots: {e}[/yellow]")

    def _print_summary(self, state: AgentState) -> None:
        """Print execution summary"""
        console.print("\n[bold green]Agent Execution Complete[/bold green]")
        console.print(f"[cyan]Task: {state['task']}[/cyan]")
        console.print(f"[green]Screenshots: {len(state.get('screenshots', []))}[/green]")
        console.print(f"[green]Iterations: {state.get('iteration_count', 0)}[/green]")

        if state.get("error_message"):
            console.print(f"[red]Error: {state['error_message']}[/red]")
        else:
            console.print("[green]Status: Success[/green]")

        # LLM stats
        stats = self.llm.get_stats()
        console.print(f"[dim]LLM Calls: {stats['total_calls']}[/dim]")
        console.print(f"[dim]Total Tokens: {stats['total_tokens']}[/dim]")
