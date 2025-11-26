#!/usr/bin/env python3
"""
Visual UI Agent - CLI Entry Point
Supports multiple web applications (Linear, Notion, Asana, etc.)

Usage:
    python run.py "Create a project called RocketLaunch"
    python run.py "Create a new issue and assign it to me" --app linear
    python run.py "Create a new page in database" --app notion
    python run.py "Add a high priority label to issue #123"
"""
import sys
import asyncio
import argparse
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agent import LinearAgent
from config import Config
from app_config import get_app_config, SUPPORTED_APPS

console = Console()

# Example tasks per application
EXAMPLE_TASKS = {
    "linear": [
        "Create a project called AI Demo",
        "Create a new issue titled 'Implement auth' and assign it to me",
        "Add a 'high priority' label to the current issue",
        "Triage the first issue in the inbox",
        "Invite a team member with email test@example.com"
    ],
    "notion": [
        "Create a new page called Meeting Notes",
        "Add a new row to the Projects database",
        "Create a new database with columns for Name and Status"
    ],
    "asana": [
        "Create a new project called Q1 Goals",
        "Create a new task in the current project",
        "Add a section called In Progress"
    ]
}

def print_banner(app_name: str = None):
    """Print welcome banner"""
    app_display = f" - {app_name.title()}" if app_name else ""
    banner = f"""
[bold cyan]╔═══════════════════════════════════════════╗[/bold cyan]
[bold cyan]║   Visual UI Agent{app_display:<23} ║[/bold cyan]
[bold cyan]║   Powered by Gemini + GPT-4 + LangGraph   ║[/bold cyan]
[bold cyan]╚═══════════════════════════════════════════╝[/bold cyan]
    """
    console.print(banner)
    console.print()

def print_config(app_name: str = "linear"):
    """Print configuration info"""
    table = Table(title="Configuration", show_header=True, header_style="bold cyan")
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Default App", Config.DEFAULT_APP)
    table.add_row("Primary Model", Config.PRIMARY_MODEL)
    table.add_row("Fallback Model", Config.FALLBACK_MODEL)
    table.add_row("Output Directory", str(Config.OUTPUT_DIR))
    table.add_row("Dataset Directory", str(Config.DATASET_DIR))
    table.add_row("Headless Mode", str(Config.HEADLESS))
    table.add_row("Cookie File", str(Config.get_cookie_file(app_name)))

    console.print(table)
    console.print()

def print_examples(app_name: str = None):
    """Print example tasks"""
    if app_name and app_name in EXAMPLE_TASKS:
        console.print(f"[bold cyan]Example Tasks for {app_name.title()}:[/bold cyan]")
        for i, task in enumerate(EXAMPLE_TASKS[app_name], 1):
            console.print(f"  [dim]{i}.[/dim] [green]{task}[/green]")
    else:
        console.print("[bold cyan]Supported Apps:[/bold cyan]")
        for app in SUPPORTED_APPS.keys():
            console.print(f"  [green]✓[/green] {app.title()}")
        console.print("\n[bold cyan]Example Usage:[/bold cyan]")
        console.print('  python run.py "Create a project" --app linear')
        console.print('  python run.py "Create a page" --app notion')
        console.print("\n[dim]Use --list-examples --app <name> for app-specific examples[/dim]")
    console.print()

def validate_setup() -> bool:
    """Validate that required setup is complete"""
    issues = []

    # Check API keys
    if not Config.GEMINI_API_KEY and not Config.OPENAI_API_KEY:
        issues.append("No API keys found. Set GEMINI_API_KEY or OPENAI_API_KEY in .env")

    # Check output directory
    if not Config.OUTPUT_DIR.exists():
        try:
            Config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            issues.append(f"Cannot create output directory: {e}")

    if issues:
        console.print("[bold red]Setup Issues Found:[/bold red]")
        for issue in issues:
            console.print(f"  [red]✗[/red] {issue}")
        console.print()
        console.print("[yellow]Please run setup first:[/yellow]")
        console.print("  1. Copy .env.example to .env")
        console.print("  2. Add your API keys")
        console.print("  3. Run: pip install -r requirements.txt")
        console.print("  4. Run: playwright install chromium")
        return False

    console.print("[green]✓ Setup validated[/green]\n")
    return True

async def run_agent(task: str, app_name: str = "linear", verbose: bool = False) -> bool:
    """
    Run the agent with a task

    Args:
        task: Natural language task description
        app_name: Name of the application to automate
        verbose: Whether to show detailed output

    Returns:
        Success status
    """
    try:
        # Get app configuration
        app_config = get_app_config(app_name)

        # Create and run agent (will need to update agent.py to accept app_config)
        agent = LinearAgent(app_config=app_config)
        result = await agent.run(task)

        # Print results
        console.print()
        if result["success"]:
            console.print(Panel(
                f"[bold green]✓ Task Completed Successfully[/bold green]\n\n"
                f"Screenshots: {result['screenshots']}\n"
                f"Iterations: {result['iterations']}\n"
                f"Task directory: {result['task_dir']}\n"
                f"Report file: {result['report_file']}",
                title="Success",
                border_style="green"
            ))
            return True
        else:
            console.print(Panel(
                f"[bold red]✗ Task Failed[/bold red]\n\n"
                f"Error: {result.get('error', 'Unknown error')}",
                title="Error",
                border_style="red"
            ))
            return False

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        return False
    except Exception as e:
        console.print(Panel(
            f"[bold red]Unexpected Error[/bold red]\n\n{str(e)}",
            title="Error",
            border_style="red"
        ))
        return False

def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="Visual UI Agent - Automate web applications with natural language",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run.py "Create a project called RocketLaunch"
  python run.py "Create a new issue" --app linear
  python run.py "Create a page called Notes" --app notion
  python run.py --list-examples
  python run.py --list-examples --app linear
  python run.py --setup

Supported apps: linear, notion, asana

For more info: https://github.com/yourusername/visual-ui-agent
        """
    )

    parser.add_argument(
        "task",
        nargs="?",
        help="Natural language task to execute"
    )

    parser.add_argument(
        "--app",
        default=None,
        choices=list(SUPPORTED_APPS.keys()),
        help="Application to automate (default: from env or linear)"
    )

    parser.add_argument(
        "--list-examples",
        action="store_true",
        help="Show example tasks (use with --app for app-specific examples)"
    )

    parser.add_argument(
        "--setup",
        action="store_true",
        help="Show setup instructions"
    )

    parser.add_argument(
        "--config",
        action="store_true",
        help="Show current configuration"
    )

    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show verbose output"
    )

    args = parser.parse_args()

    # Determine which app to use
    app_name = args.app or Config.DEFAULT_APP

    # Print banner
    print_banner(app_name)

    # Handle special commands
    if args.list_examples:
        print_examples(app_name if args.app else None)
        return 0

    if args.setup:
        console.print("[bold cyan]Setup Instructions:[/bold cyan]\n")
        console.print("1. Install dependencies:")
        console.print("   [green]pip install -r requirements.txt[/green]\n")
        console.print("2. Install Playwright browsers:")
        console.print("   [green]playwright install chromium[/green]\n")
        console.print("3. Configure environment:")
        console.print("   [green]cp .env.example .env[/green]")
        console.print("   [yellow]Edit .env and add your API keys[/yellow]\n")
        console.print("4. First run (login to Linear):")
        console.print("   [green]python run.py 'Test task'[/green]")
        console.print("   [yellow]Log in manually when browser opens[/yellow]\n")
        console.print("5. Run any task:")
        console.print("   [green]python run.py 'Create a project called Demo'[/green]\n")
        return 0

    if args.config:
        print_config(app_name)
        return 0

    # Validate task
    if not args.task:
        console.print("[red]Error: No task provided[/red]\n")
        console.print("Usage: python run.py \"Your task here\" [--app APP]\n")
        console.print("Or try: python run.py --list-examples\n")
        return 1

    # Validate setup
    if not validate_setup():
        return 1

    # Show config if verbose
    if args.verbose:
        print_config(app_name)

    # Run agent
    console.print(f"[bold cyan]App:[/bold cyan] {app_name.title()}")
    console.print(f"[bold cyan]Task:[/bold cyan] {args.task}\n")

    success = asyncio.run(run_agent(args.task, app_name, args.verbose))

    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
