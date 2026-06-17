# Mini-Cursor 🖱️

A tiny terminal clone of Cursor / an AI coding agent, in ~300 lines of Python.
It can **read your project files, understand the codebase, generate code, edit
files automatically, and run commands** — driven by an OpenAI model using tool
calling.

## How it works

```
mini_cursor.py   <- chat loop + OpenAI tool-calling glue
tools.py         <- the actual capabilities (read/write/edit/search/run)
```

The model is given six tools:

| Tool          | What it does                                  |
|---------------|-----------------------------------------------|
| `list_files`  | Understand project structure                  |
| `read_file`   | Read a file's contents                        |
| `search_code` | Grep-style substring search                   |
| `write_file`  | Generate / overwrite a file                   |
| `edit_file`   | Patch one snippet inside a file               |
| `run_command` | Execute shell commands (tests, run program…)  |

It loops — calling tools, reading results, calling more tools — until it has an
answer for you.

## Setup

```bash
cd mini-cursor
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # then paste YOUR OpenAI key into .env
```

## Run

```bash
python mini_cursor.py          # asks before writing files / running commands
python mini_cursor.py --yolo   # acts without confirmation (careful!)
```

Then just talk to it:

```
you> create a fizzbuzz.py and run it
you> read tools.py and explain what _safe_path does
you> add a docstring to every function in mini_cursor.py
```

## Safety notes

- All file access is **sandboxed to the folder you launch it from** (`_safe_path`).
- Writes and commands **ask for confirmation** unless you pass `--yolo`.
- **Never commit your `.env`.** If a key is ever exposed, rotate it immediately
  at <https://platform.openai.com/api-keys>.
