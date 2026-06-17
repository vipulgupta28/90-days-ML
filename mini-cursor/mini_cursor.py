"""
mini_cursor.py — a tiny terminal "Cursor" clone.

A chat loop where an OpenAI model can read your project, search it, write and
edit files, and run commands by calling the functions defined in tools.py.

Usage:
    pip install -r requirements.txt
    cp .env.example .env        # then paste YOUR key into .env
    python mini_cursor.py

By default every command / file write asks for your confirmation. Pass
--yolo to let the agent act without asking (use with care).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

import tools

console = Console()
load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

SYSTEM_PROMPT = """You are Mini-Cursor, a coding agent operating inside the user's project directory.
You can read files, search the codebase, generate and edit code, and run shell commands
through the provided tools. Work step by step:
1. Explore the project (list_files / read_file / search_code) before changing anything.
2. Make focused edits with write_file or edit_file.
3. Verify your work by running commands (tests, the program, linters).
Keep the user informed in plain language. Prefer small, correct changes."""

# --------------------------------------------------------------------------- #
# Tool schema advertised to the model + dispatch table
# --------------------------------------------------------------------------- #
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files/folders in the project to understand its structure.",
            "parameters": {
                "type": "object",
                "properties": {"directory": {"type": "string", "description": "Relative dir, default '.'"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file's full contents with line numbers.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "Substring search across the project.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "extension": {"type": "string", "description": "e.g. '.py' to limit by extension"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with the given content.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace the first exact occurrence of old_text with new_text in a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_text": {"type": "string"},
                    "new_text": {"type": "string"},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command in the project root and capture its output.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
]

DISPATCH = {
    "list_files": tools.list_files,
    "read_file": tools.read_file,
    "search_code": tools.search_code,
    "write_file": tools.write_file,
    "edit_file": tools.edit_file,
    "run_command": tools.run_command,
}

# Actions that change the world -> ask before running unless --yolo.
NEEDS_CONFIRMATION = {"write_file", "edit_file", "run_command"}


def confirm(name: str, args: dict, auto: bool) -> bool:
    if auto or name not in NEEDS_CONFIRMATION:
        return True
    preview = args.get("command") or args.get("path") or ""
    console.print(f"[yellow]Allow[/yellow] [bold]{name}[/bold] -> {preview} ? [y/N] ", end="")
    return input().strip().lower() in {"y", "yes"}


def run_tool(name: str, args: dict, auto: bool) -> str:
    if not confirm(name, args, auto):
        return "User declined this action."
    fn = DISPATCH.get(name)
    if fn is None:
        return f"Unknown tool: {name}"
    try:
        return fn(**args)
    except Exception as exc:  # surface errors back to the model
        return f"Tool {name} raised: {exc}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Mini Cursor — a terminal coding agent.")
    parser.add_argument("--yolo", action="store_true", help="Run tools without asking for confirmation.")
    cli_args = parser.parse_args()

    if not os.getenv("OPENAI_API_KEY"):
        console.print("[red]OPENAI_API_KEY is not set.[/red] Copy .env.example to .env and add your key.")
        sys.exit(1)

    client = OpenAI()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    console.print(Panel.fit(
        "[bold cyan]Mini-Cursor[/bold cyan]\n"
        f"Project: {tools.PROJECT_ROOT}\nModel: {MODEL}\n"
        "Type a request. 'exit' to quit.",
        border_style="cyan",
    ))

    while True:
        try:
            user_input = console.input("[bold green]you> [/bold green]").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user_input.lower() in {"exit", "quit"}:
            break
        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})

        # Let the model think + call tools until it produces a final answer.
        while True:
            response = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=TOOL_SCHEMAS,
            )
            msg = response.choices[0].message
            messages.append(msg.model_dump(exclude_none=True))

            if not msg.tool_calls:
                if msg.content:
                    console.print(Markdown(msg.content))
                break

            for call in msg.tool_calls:
                name = call.function.name
                try:
                    args = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                console.print(f"[dim]-> {name}({', '.join(f'{k}={str(v)[:40]}' for k, v in args.items())})[/dim]")
                result = run_tool(name, args, cli_args.yolo)
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": result,
                })

    console.print("\n[cyan]Bye![/cyan]")


if __name__ == "__main__":
    main()
