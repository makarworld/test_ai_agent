"""Tool definitions and execution for the browser agent."""

import time
import traceback
from playwright.sync_api import Page

from browser.extractor import extract_page_content
from agent.logger import log_tool_error


# --- Tool JSON schemas for Claude API ---

TOOLS_SCHEMA = [
    {
        "name": "navigate",
        "description": (
            "Navigate the browser to a specific URL. Use this to open websites. "
            "The page content (accessibility tree) will be returned after navigation."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL to navigate to (e.g. https://google.com)",
                }
            },
            "required": ["url"],
        },
    },
    {
        "name": "click",
        "description": (
            "Click on an element identified by its accessibility role and name from the page snapshot. "
            "For example, to click a link labeled 'About', use role='link', name='About'. "
            "To click a button labeled 'Submit', use role='button', name='Submit'. "
            "Use index parameter when there are multiple elements with the same role and name."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": (
                        "The ARIA role of the element (e.g. 'link', 'button', 'textbox', "
                        "'checkbox', 'menuitem', 'tab', 'heading', 'listitem')"
                    ),
                },
                "name": {
                    "type": "string",
                    "description": "The accessible name/label of the element (the text shown in the accessibility tree)",
                },
                "index": {
                    "type": "integer",
                    "description": "Zero-based index if multiple elements match (default: 0)",
                    "default": 0,
                },
            },
            "required": ["role", "name"],
        },
    },
    {
        "name": "fill",
        "description": (
            "Clear an input field and type new text into it. The field is identified by its role and name. "
            "For example, to type into an email field: role='textbox', name='Email', value='user@example.com'. "
            "This clears any existing text before typing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": "The ARIA role of the input (usually 'textbox', 'searchbox', or 'combobox')",
                },
                "name": {
                    "type": "string",
                    "description": "The accessible name/label of the input field",
                },
                "value": {
                    "type": "string",
                    "description": "The text to type into the field",
                },
            },
            "required": ["role", "name", "value"],
        },
    },
    {
        "name": "select_option",
        "description": (
            "Select an option from a dropdown/select element. "
            "The dropdown is identified by role and name, and you specify which option to select."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": "The ARIA role of the select element (usually 'combobox' or 'listbox')",
                },
                "name": {
                    "type": "string",
                    "description": "The accessible name/label of the dropdown",
                },
                "option": {
                    "type": "string",
                    "description": "The text label of the option to select",
                },
            },
            "required": ["role", "name", "option"],
        },
    },
    {
        "name": "hover",
        "description": (
            "Hover the mouse over an element to reveal hidden menus, tooltips, or dropdowns. "
            "Useful when content appears only on hover."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": "The ARIA role of the element to hover over",
                },
                "name": {
                    "type": "string",
                    "description": "The accessible name/label of the element",
                },
            },
            "required": ["role", "name"],
        },
    },
    {
        "name": "press_key",
        "description": (
            "Press a keyboard key. Common keys: 'Enter', 'Tab', 'Escape', 'Backspace', "
            "'ArrowDown', 'ArrowUp', 'ArrowLeft', 'ArrowRight', 'Space'. "
            "Use 'Enter' to submit forms, 'Escape' to close dialogs, 'Tab' to move focus."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {
                    "type": "string",
                    "description": "The key to press (e.g. 'Enter', 'Tab', 'Escape')",
                }
            },
            "required": ["key"],
        },
    },
    {
        "name": "scroll",
        "description": (
            "Scroll the page up or down to reveal more content. "
            "Use when needed elements might be below or above the visible area."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "enum": ["up", "down"],
                    "description": "Direction to scroll: 'up' or 'down'",
                }
            },
            "required": ["direction"],
        },
    },
    {
        "name": "go_back",
        "description": "Go back to the previous page in browser history, like clicking the Back button.",
        "input_schema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "get_page_content",
        "description": (
            "Get the current page content as an accessibility tree. "
            "Use this to see what's on the page right now. Returns the URL, title, "
            "and a structured representation of all interactive elements and text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "wait",
        "description": (
            "Wait for a specified number of seconds. Use when you expect the page is loading "
            "or content is updating dynamically. Typically 1-3 seconds is enough."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "seconds": {
                    "type": "integer",
                    "description": "Number of seconds to wait (1-10)",
                    "minimum": 1,
                    "maximum": 10,
                }
            },
            "required": ["seconds"],
        },
    },
    {
        "name": "ask_user",
        "description": (
            "Ask the user a question or request confirmation. "
            "MUST be used before any destructive action (payments, deletions, sending messages, etc.). "
            "Also use when you need clarification about the task."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "The question or confirmation request to show the user",
                }
            },
            "required": ["question"],
        },
    },
    {
        "name": "done",
        "description": (
            "Signal that the task is complete. Provide a summary of what was accomplished. "
            "Call this when you have finished the user's task successfully, "
            "or when you cannot proceed further."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "A clear summary of what was done and the result",
                }
            },
            "required": ["summary"],
        },
    },
]


def execute_tool(name: str, params: dict, page: Page) -> tuple[str, bool]:
    """
    Execute a tool by name with given parameters on the Playwright page.

    Returns:
        tuple of (result_string, is_done) where is_done=True means the agent loop should stop.
    """
    try:
        if name == "navigate":
            url = params["url"]
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1000)
            content = extract_page_content(page)
            return f"Navigated to {url}\n\n{content}", False

        elif name == "click":
            role = params["role"]
            elem_name = params["name"]
            index = params.get("index", 0)
            locator = page.get_by_role(role, name=elem_name).nth(index)
            locator.click(timeout=5000)
            page.wait_for_timeout(1000)
            content = extract_page_content(page)
            return f"Clicked {role} \"{elem_name}\"\n\n{content}", False

        elif name == "fill":
            role = params["role"]
            elem_name = params["name"]
            value = params["value"]
            locator = page.get_by_role(role, name=elem_name)
            locator.fill(value, timeout=5000)
            content = extract_page_content(page)
            return f"Filled {role} \"{elem_name}\" with \"{value}\"\n\n{content}", False

        elif name == "select_option":
            role = params["role"]
            elem_name = params["name"]
            option = params["option"]
            locator = page.get_by_role(role, name=elem_name)
            locator.select_option(label=option, timeout=5000)
            content = extract_page_content(page)
            return f"Selected \"{option}\" in {role} \"{elem_name}\"\n\n{content}", False

        elif name == "hover":
            role = params["role"]
            elem_name = params["name"]
            locator = page.get_by_role(role, name=elem_name)
            locator.hover(timeout=5000)
            page.wait_for_timeout(500)
            content = extract_page_content(page)
            return f"Hovered over {role} \"{elem_name}\"\n\n{content}", False

        elif name == "press_key":
            key = params["key"]
            page.keyboard.press(key)
            page.wait_for_timeout(500)
            content = extract_page_content(page)
            return f"Pressed key \"{key}\"\n\n{content}", False

        elif name == "scroll":
            direction = params["direction"]
            delta = -500 if direction == "up" else 500
            page.evaluate(f"window.scrollBy(0, {delta})")
            page.wait_for_timeout(500)
            content = extract_page_content(page)
            return f"Scrolled {direction}\n\n{content}", False

        elif name == "go_back":
            page.go_back(wait_until="domcontentloaded", timeout=10000)
            page.wait_for_timeout(1000)
            content = extract_page_content(page)
            return f"Went back\n\n{content}", False

        elif name == "get_page_content":
            content = extract_page_content(page)
            return content, False

        elif name == "wait":
            seconds = params["seconds"]
            page.wait_for_timeout(seconds * 1000)
            content = extract_page_content(page)
            return f"Waited {seconds} seconds\n\n{content}", False

        elif name == "ask_user":
            question = params["question"]
            # This is handled specially in the agent core
            return question, False

        elif name == "done":
            summary = params["summary"]
            return summary, True

        else:
            return f"Unknown tool: {name}", False

    except Exception as e:
        error_msg = f"Error executing {name}: {type(e).__name__}: {str(e)}"
        tb_str = traceback.format_exc()
        log_tool_error(name, error_msg, tb_str)
        # Try to get current page content even after an error
        try:
            content = extract_page_content(page)
            return f"{error_msg}\n\nCurrent page:\n{content}", False
        except Exception:
            return error_msg, False
