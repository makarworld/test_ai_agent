"""
File-based logging for the AI browser agent.

Writes detailed logs to logs/agent_YYYYMMDD_HHMMSS.log including:
- Full aria snapshots (before truncation)
- All Claude API requests and responses
- All tool calls with full parameters and results
- Full error tracebacks
"""

import logging
import os
from datetime import datetime

# Module-level logger instance
_logger: logging.Logger | None = None
_log_file_path: str | None = None


def setup_logger() -> str:
    """
    Initialize the file logger. Creates logs/ directory and a timestamped log file.

    Returns:
        The path to the created log file.
    """
    global _logger, _log_file_path

    # Create logs directory
    logs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(logs_dir, exist_ok=True)

    # Timestamped log file name
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    _log_file_path = os.path.join(logs_dir, f"agent_{timestamp}.log")

    # Configure logger
    _logger = logging.getLogger("ai_agent")
    _logger.setLevel(logging.DEBUG)

    # Remove any existing handlers (in case of re-init)
    _logger.handlers.clear()

    # File handler with UTF-8 encoding
    file_handler = logging.FileHandler(_log_file_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)

    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    file_handler.setFormatter(formatter)

    _logger.addHandler(file_handler)

    _logger.info("=== Logger initialized ===")
    _logger.info(f"Log file: {_log_file_path}")

    return _log_file_path


def get_log_file_path() -> str | None:
    """Return the current log file path, or None if not initialized."""
    return _log_file_path


def _get_logger() -> logging.Logger:
    """Get the logger instance, initializing if needed."""
    global _logger
    if _logger is None:
        setup_logger()
    return _logger


# --- Logging functions ---

def log_task(task: str) -> None:
    """Log a new task from the user."""
    logger = _get_logger()
    logger.info(f"{'=' * 60}")
    logger.info(f"NEW TASK: {task}")
    logger.info(f"{'=' * 60}")


def log_snapshot(url: str, title: str, snapshot: str) -> None:
    """Log the full page snapshot BEFORE truncation."""
    logger = _get_logger()
    logger.info(f"[SNAPSHOT] URL: {url} | Title: {title}")
    logger.info(f"[SNAPSHOT] Full content ({len(snapshot)} chars):")
    logger.info(snapshot)


def log_api_request(messages_count: int, tools_count: int, model: str) -> None:
    """Log an API request to Claude."""
    logger = _get_logger()
    logger.info(f"[API REQUEST] Model: {model}, Messages: {messages_count}, Tools: {tools_count}")


def log_api_response(stop_reason: str, content_blocks: list) -> None:
    """Log Claude's API response."""
    logger = _get_logger()
    block_types = [block.type for block in content_blocks]
    logger.info(f"[API RESPONSE] stop_reason={stop_reason}, blocks: {block_types}")
    for block in content_blocks:
        if block.type == "text":
            logger.info(f"[API RESPONSE TEXT] {block.text}")
        elif block.type == "tool_use":
            logger.info(f"[API RESPONSE TOOL_USE] {block.name}({block.input})")


def log_tool_call(name: str, params: dict) -> None:
    """Log a tool call with its parameters."""
    logger = _get_logger()
    logger.info(f"[TOOL CALL] {name}({params})")


def log_tool_result(name: str, result: str, is_done: bool) -> None:
    """Log the full result of a tool execution."""
    logger = _get_logger()
    logger.info(f"[TOOL RESULT] {name} (is_done={is_done}, {len(result)} chars):")
    logger.info(result)


def log_tool_error(name: str, error: str, traceback_str: str) -> None:
    """Log a tool execution error with full traceback."""
    logger = _get_logger()
    logger.error(f"[TOOL ERROR] {name}: {error}")
    logger.error(f"[TOOL TRACEBACK]\n{traceback_str}")


def log_step(step: int, max_steps: int) -> None:
    """Log the current step number."""
    logger = _get_logger()
    logger.info(f"--- Step {step}/{max_steps} ---")


def log_info(message: str) -> None:
    """Log a general info message."""
    logger = _get_logger()
    logger.info(message)


def log_error(message: str) -> None:
    """Log a general error message."""
    logger = _get_logger()
    logger.error(message)
