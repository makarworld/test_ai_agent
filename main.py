"""
AI Browser Agent — entry point.

An AI agent that controls a real browser using Playwright,
guided by Claude (Anthropic API) with tool use.
"""

import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from browser.manager import BrowserManager
from agent.core import AgentCore
from agent.logger import setup_logger

console = Console()


def print_banner():
    """Print a welcome banner."""
    banner = Text()
    banner.append("🌐 AI Browser Agent\n", style="bold bright_white")
    banner.append("Управляйте браузером с помощью ИИ\n\n", style="dim")
    banner.append("Команды:\n", style="bold")
    banner.append("  Введите задачу  ", style="green")
    banner.append("— агент выполнит её в браузере\n", style="dim")
    banner.append("  exit / quit     ", style="green")
    banner.append("— выход из программы\n", style="dim")
    console.print(Panel(banner, border_style="bright_blue"))


def main():
    """Main entry point: launch browser, start agent REPL."""
    # Load environment variables (.env file with ANTHROPIC_API_KEY)
    load_dotenv()

    # Check API key
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        console.print("[bold red]Ошибка: ANTHROPIC_API_KEY не найден![/bold red]")
        console.print("Создайте файл .env с содержимым: ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)

    # Initialize file logger
    log_file = setup_logger()

    print_banner()
    console.print(f"[dim]Логи: {log_file}[/dim]\n")

    # Start the browser
    console.print("[bold]Запуск браузера...[/bold]")
    browser_manager = BrowserManager()

    try:
        browser_manager.start()
        console.print("[bold green]Браузер запущен![/bold green]\n")

        # Initialize the agent
        agent = AgentCore(browser_manager)

        # Interactive REPL loop
        while True:
            try:
                task = console.input("[bold bright_blue]Задача > [/bold bright_blue]").strip()
            except (EOFError, KeyboardInterrupt):
                console.print("\n[dim]Выход...[/dim]")
                break

            if not task:
                continue

            if task.lower() in ("exit", "quit", "выход", "q"):
                console.print("[dim]Завершение работы...[/dim]")
                break

            # Run the agent on the task
            try:
                result = agent.run(task)
            except KeyboardInterrupt:
                console.print("\n[bold yellow]Задача прервана пользователем[/bold yellow]")
            except Exception as e:
                console.print(f"[bold red]Ошибка: {type(e).__name__}: {e}[/bold red]")

            console.print()  # blank line between tasks

    finally:
        console.print("[dim]Закрытие браузера...[/dim]")
        browser_manager.stop()
        console.print("[dim]Готово. До свидания![/dim]")


if __name__ == "__main__":
    main()
