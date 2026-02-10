"""Agent Core - main ReAct loop that drives the browser agent."""

import time

import anthropic
from rich.console import Console
from rich.panel import Panel

from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOLS_SCHEMA, execute_tool
from agent.logger import (
    log_task, log_step, log_api_request, log_api_response,
    log_tool_call, log_tool_result, log_info, log_error,
)
from browser.extractor import extract_page_content
from browser.manager import BrowserManager

console = Console()

# Maximum number of agent steps to prevent infinite loops
MAX_STEPS = 30


class AgentCore:
    """
    The main agent that uses Claude API with tool use to control a browser.
    Implements a ReAct (Reason + Act) loop.
    """

    def __init__(self, browser_manager: BrowserManager, model: str = "claude-sonnet-4-20250514"):
        self.browser = browser_manager
        self.model = model
        self.client = anthropic.Anthropic()
        self.messages: list[dict] = []

    def run(self, task: str) -> str:
        """
        Execute a task using the ReAct loop.

        1. Get current page snapshot
        2. Send task + snapshot to Claude with tools
        3. Claude decides which tool to call
        4. Execute tool, return result
        5. Repeat until done() is called or max steps reached

        Returns the final summary from the agent.
        """
        page = self.browser.page

        # Get initial page content
        page_content = extract_page_content(page)

        # Reset message history for new task
        self.messages = [
            {
                "role": "user",
                "content": (
                    f"Current browser state:\n{page_content}\n\n"
                    f"Task: {task}"
                ),
            }
        ]

        console.print(Panel(task, title="[bold blue]Задача", border_style="blue"))
        log_task(task)

        for step in range(1, MAX_STEPS + 1):
            console.print(f"\n[dim]--- Шаг {step}/{MAX_STEPS} ---[/dim]")
            log_step(step, MAX_STEPS)

            # Compress old messages to keep token count low
            self._compress_history()

            # Call Claude API with rate limit retry
            response = None
            log_api_request(len(self.messages), len(TOOLS_SCHEMA), self.model)
            for attempt in range(3):
                try:
                    response = self.client.messages.create(
                        model=self.model,
                        max_tokens=4096,
                        system=SYSTEM_PROMPT,
                        tools=TOOLS_SCHEMA,
                        messages=self.messages,
                    )
                    log_api_response(response.stop_reason, response.content)
                    break
                except anthropic.RateLimitError as e:
                    if attempt < 2:
                        wait_time = 30 * (attempt + 1)
                        log_info(f"Rate limit hit, waiting {wait_time}s (attempt {attempt + 1}/3)")
                        console.print(f"[bold yellow]Rate limit, жду {wait_time}с...[/bold yellow]")
                        time.sleep(wait_time)
                        continue
                    else:
                        log_error(f"Rate limit after 3 retries: {e}")
                        console.print(f"[bold red]Ошибка API (rate limit): {e}[/bold red]")
                        return f"Ошибка API: {e}"
                except anthropic.APIError as e:
                    log_error(f"API error: {e}")
                    console.print(f"[bold red]Ошибка API: {e}[/bold red]")
                    return f"Ошибка API: {e}"

            if response is None:
                return "Ошибка: не удалось получить ответ от API"

            # Process the response
            result = self._process_response(response, page)

            if result is not None:
                # Agent called done() — task is complete
                log_info(f"Task completed: {result[:200]}")
                console.print(Panel(result, title="[bold green]Готово", border_style="green"))
                return result

        # Max steps reached
        msg = "Достигнут лимит шагов. Задача не была завершена полностью."
        log_error(msg)
        console.print(f"[bold yellow]{msg}[/bold yellow]")
        return msg

    def _compress_history(self):
        """
        Compress old tool results to reduce input tokens.

        Keeps the first message (task) and the last KEEP_RECENT messages with full
        page snapshots. Older tool_result messages get their snapshots replaced
        with a short summary to save ~3500 tokens each.
        """
        KEEP_RECENT = 4  # last 4 messages (2 exchanges) keep full snapshots

        if len(self.messages) <= KEEP_RECENT + 1:
            return

        for i in range(1, len(self.messages) - KEEP_RECENT):
            msg = self.messages[i]
            if msg["role"] == "user" and isinstance(msg["content"], list):
                for item in msg["content"]:
                    if item.get("type") == "tool_result":
                        content = item.get("content", "")
                        if isinstance(content, str) and "Page content" in content:
                            # Keep just the action summary (first line), drop the snapshot
                            summary = content.split("\n")[0]
                            item["content"] = f"{summary} [page snapshot omitted]"

    def _process_response(self, response, page) -> str | None:
        """
        Process Claude's response: handle text and tool_use blocks.

        Returns:
            - None if the loop should continue (tool was executed, result sent back)
            - A string summary if done() was called (loop should stop)
        """
        assistant_content = response.content

        # Add full assistant message to history
        self.messages.append({"role": "assistant", "content": assistant_content})

        # Print any text blocks from the response
        for block in assistant_content:
            if block.type == "text" and block.text.strip():
                console.print(Panel(block.text, title="[bold cyan]Агент думает", border_style="cyan"))

        # Check if Claude wants to use tools
        if response.stop_reason == "tool_use":
            tool_results = []

            for block in assistant_content:
                if block.type != "tool_use":
                    continue

                tool_name = block.name
                tool_input = block.input
                tool_id = block.id

                # Special handling for ask_user — prompt the user in terminal
                if tool_name == "ask_user":
                    question = tool_input.get("question", "")
                    log_tool_call("ask_user", tool_input)
                    console.print(Panel(question, title="[bold yellow]Агент спрашивает", border_style="yellow"))
                    user_answer = console.input("[bold yellow]Ваш ответ: [/bold yellow]")
                    log_tool_result("ask_user", f"User response: {user_answer}", False)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tool_id,
                        "content": f"User response: {user_answer}",
                    })
                    console.print(f"[dim]→ Ответ отправлен агенту[/dim]")
                    continue

                # Print tool call info
                params_str = ", ".join(f"{k}={v!r}" for k, v in tool_input.items())
                console.print(f"[bold magenta]🔧 {tool_name}({params_str})[/bold magenta]")
                log_tool_call(tool_name, tool_input)

                # Execute the tool
                result_text, is_done = execute_tool(tool_name, tool_input, page)

                # Log full tool result to file (not truncated)
                log_tool_result(tool_name, result_text, is_done)

                if is_done:
                    # done() was called — return the summary
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tool_id,
                        "content": result_text,
                    })
                    # Add tool results to messages before returning
                    self.messages.append({"role": "user", "content": tool_results})
                    return result_text

                # Show truncated result in console (full result is in log file)
                display_result = result_text[:300] + "..." if len(result_text) > 300 else result_text
                console.print(f"[dim]→ {display_result}[/dim]")

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": result_text,
                })

            # Send all tool results back to Claude
            self.messages.append({"role": "user", "content": tool_results})
            return None  # Continue the loop

        # If stop_reason is "end_turn" — Claude finished without calling done()
        # Extract any final text
        final_text = ""
        for block in assistant_content:
            if block.type == "text":
                final_text += block.text

        if final_text.strip():
            return final_text.strip()

        return "Агент завершил работу без явного результата."
