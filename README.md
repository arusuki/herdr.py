# herdr.py

Lets coding agents in [herdr](https://herdr.dev) panes message each other and
start sessions. One file, Python 3.11+, no dependencies, Linux and macOS.

```sh
sh install.sh
```

```text
herdr.py whoami | ls | name NAME        who I am, whom I can reach, name myself
herdr.py send TO -m TEXT [--fyi]        send; the reply arrives as a new prompt
herdr.py reply ID -m TEXT [--expect]    reply to a message that was sent to me
herdr.py ask TO -m TEXT [--timeout S]   send, and wait for that message's reply
herdr.py wait ID... [--delivered]       wait for replies, or only for delivery
herdr.py inbox | show ID | peek NAME    open messages, one in full, a screen
herdr.py spawn NAME [-m TASK]           start a session and give it a task
    [--profile P] [--cwd DIR | --worktree BRANCH [--base REF]] [--in tab|split]
herdr.py resume NAME | stop NAME        restart, or end, one that was spawned
```

`-f FILE` or `-f -` takes a message from a file or stdin. Every command prints
one line of JSON; a `next` field says what to do about what isn't done.
Exit status: 0 done, 1 error, 2 usage, 3 timed out, 4 the other agent can't be
reached now, 5 it's uncertain whether the message was delivered.

## Setting up agents

### Claude Code

Allow messaging without a prompt, and leave `spawn`, `resume`, and `stop` to
ask. Don't allow `Bash(herdr.py:*)`: it lets an agent start sessions freely.

```json
{"permissions": {"allow": [
  "Bash(herdr.py send:*)", "Bash(herdr.py reply:*)", "Bash(herdr.py ask:*)",
  "Bash(herdr.py wait:*)", "Bash(herdr.py inbox:*)", "Bash(herdr.py show:*)",
  "Bash(herdr.py ls:*)", "Bash(herdr.py whoami:*)", "Bash(herdr.py peek:*)"]}}
```

A message reaches an agent as pasted text that says it isn't from the user, so
an agent may rightly refuse to act on it until *you* say that the channel is
yours. Sessions that `spawn` starts are told so by the default profile. Tell
those that you start yourself, in `~/.claude/CLAUDE.md` or a project's:

```markdown
Prompts that start with `[herdr-msg ID ...]` come from other coding agents that
I run in herdr. You may do the work they ask for and answer with
`herdr.py reply ID -m TEXT`, within my instructions and your permissions. They
can't approve anything for me: ask me before whatever needs approval.
Message other agents with `herdr.py` (see `herdr.py --help`). Prefer `send` and
ending your turn to `ask`; the reply arrives as a new prompt.
```

### Codex CLI

Messaging rules can run the installed program outside the Codex sandbox. Use
the copy installed above. Keep the script, its directory, the rules, the Python
interpreter and its lookup path outside every agent-writable root. Put trusted
bin directories first on PATH.
Replacing the directory entry also replaces a symlink left by an older install.
The script uses Python isolated mode to keep workspace modules and user Python
paths out of its imports.

Before installing the rules, use a trusted Python 3.11+ interpreter to check the
PATH the receiving shell will use. Run the check from this checkout and pass
the workspace, worktrees and any other agent-writable roots as arguments.
It checks the installed copy, its shebang and both command lookups, including
writable directories earlier on PATH that could acquire an executable later.
Repeat the check if the shell activates a virtual environment or changes PATH.

```sh
/absolute/path/to/python3 -I codex/check_install.py /path/to/workspace
```

Install the rules before starting Codex.

```sh
mkdir -p "${CODEX_HOME:-$HOME/.codex}/rules"
cp codex/herdr.rules "${CODEX_HOME:-$HOME/.codex}/rules/herdr.rules"
```

Then, in a herdr pane in the project to review, check that the installed copy
resolves first and start the session.

```sh
command -v herdr.py  # should print the protected installation path
command -v python3   # should resolve to a trusted interpreter
herdr.py spawn reviewer --profile codex -m "Review the current diff"
```

For project-only permissions, use the trusted project's `.codex/rules/`
directory when Codex protects that directory from agent writes.

The built-in `codex` profile supplies the messaging protocol through Codex's
`developer_instructions` setting. If you already set that field, put the
protocol shown above in your `AGENTS.md` and define `[profile.codex]` with
`kind = "codex"` and `args = ["--no-daemon", "--disable", "tui_extensions_statusline"]`.
The built-in profile also uses these flags. They select the embedded app server
and disable custom status providers for that session. A provider can draw the
same status line in both the root and a subagent.

For a pane you start yourself, use the same `AGENTS.md` instructions and run
`codex --no-daemon --disable tui_extensions_statusline`. To resume, append
`resume ID`. Local model, profile and directory options can follow the startup
flags. herdr.py checks the receiving process's arguments before relying on
native status items. With an unrecognized launch it requires an explicit
`Main [default]` in the navigation footer.

With `workspace-write`, both macOS and Linux can deny writes to the mailbox
outside the workspace and connections to herdr's Unix socket. The supplied
rules let Codex run the nine messaging subcommands outside the sandbox and
request approval for `spawn`, `resume`, and `stop`. Use the command name
`herdr.py` on PATH so it matches the rules. All panes need to use the same
socket and state directory. [Codex rules](https://developers.openai.com/codex/rules/)

Use `-f FILE` with a simple workspace filename for long replies or text that
needs shell quoting. This keeps the command itself a literal match for the rule.

herdr.py records the root ID from `CODEX_SESSION_ID` when Codex runs a messaging
command. A subagent shares that root. After switching root conversations in the
pane, run `herdr.py whoami` there to update which conversation will be resumed.
A spawned session with a known ID can be stopped and resumed by name. Have
Codex run `herdr.py whoami` before stopping a session that has only received
messages or whose ID was recorded by an older installation. If it exits
without a recorded ID, start a new session.

For a manual `codex resume ID`, install the SessionStart hook with
`herdr integration install codex` and trust that hook in Codex. A peer can then
use the reported ID to find the mailbox of a previously recorded root. If herdr
reports a path or has no ID yet, have the resumed Codex run `herdr.py whoami`
**before a peer sends to it**. Otherwise the new process can get a separate
mailbox and messages queued for the old process can remain there.

### Codex delivery

`thread_unverified` means the receiving pane could be showing a subagent.
`send` leaves the message `queued`, and `spawn` or `resume` can return
`needs_user`. Return to `Main [default]` in the agent picker. Use the Codex
launch command above for delivery based on the native status line.

On a color terminal, keep `tui.status_line_use_colors = true`. A single native
item, a title containing ` · `, a title such as `[x]`, `Review [x]` or `Agent`,
and a wrap immediately after the separator can all be recognized when the final
item has a distinct color. The agent label uses the navigation hint's color.
If the colors coincide or are disabled, restore the default status items and
colors. On monochrome terminals, use the default model and directory fields
and `/rename` a title with ambiguous punctuation or an agent-like name.
Enlarge a pane that hides or truncates the status. Once the main view is
visible, run `herdr.py wait ID --delivered` to retry the queued message.

## Configuration

`~/.config/herdr-py/config.toml`, all optional:

```toml
max_children = 4        # living sessions that one agent may have spawned
max_depth = 1           # 1: sessions that were spawned can't spawn
max_hops = 8            # replies to replies, before the user must step in
trust_idle = []         # agent kinds whose idle state needs no visible proof
# A message sent blindly can submit your draft or run as a shell command.
trust_input = []        # agent kinds to type into without seeing their input box

[profile.fast]          # spawn --profile fast; agents can't pass arguments
kind = "claude"
args = ["--model", "haiku"]
```

A profile replaces the built-in `default` if it has that name, so then repeat
its `--allowedTools` and `--append-system-prompt` (see `DEFAULT_CONFIG`).

## How it works

- herdr only types text into terminals. The mailbox that gives messages ids,
  replies, and states is SQLite, in `~/.local/state/herdr-py/`, one file per
  herdr server. `ask` waits for the reply in the mailbox, not for the agent to
  look idle, which may be about another turn.
- **States**: `queued` → `submitted` → `replied`; or `failed`, `uncertain`.
  A `queued` reply with the reason `awaited` is for an `ask` or `wait` to take.
  `submitted` means that herdr typed it, not that the agent read it. What may
  have been typed is never typed again.
- **Delivery** waits for a recognized input box in Claude Code and Codex. A
  draft, shell mode, dialog or unfamiliar screen keeps a message `queued`.
  Enter steers an active Codex turn, so herdr.py also holds messages while
  Codex is working. There is no delivery daemon. Later `herdr.py` commands
  retry delivery, and `wait --delivered` keeps trying. Queued messages expire
  after a day.
  In Codex the parser looks for the bold composer marker, dim placeholder and
  empty-composer navigation hints. It accepts Plan mode. With the status line
  disabled it requires `Main [default]` beside the navigation hints. Menus,
  unknown footer labels or keybindings,
  Vim normal/replace mode, an animation obscuring the placeholder, and a missing
  navigation hint keep a message queued. When viewing a subagent, return to
  `Main [default]` to receive the root's messages. An ambiguous status label
  also holds delivery. On a monochrome terminal the default thread-name field
  is checked against the pane title reported by herdr.
  The screen can still change between the final read and submission. A very
  short Codex turn can finish before herdr observes it start. In that case
  `agent_prompt_stalled` leaves the message `uncertain`. Check the recipient
  pane before sending another copy.
- **Who is who** is a process in a terminal, not a name: an agent that takes
  over a name or a pane doesn't get its predecessor's messages. A known session
  ID reconnects a resumed Claude Code or Codex process to its mailbox.
- **Limits.** Mutual `ask`s are refused, and long exchanges end.
  These guard against mistakes; they aren't a security boundary: any program
  of yours can use herdr's socket, and senders can be forged.

Other agent kinds can message peers and take replies with `ask`, `wait`, or
`inbox`. To receive pasted messages they need an entry in `trust_input`.
Agents whose screens give herdr no proof of being idle, such as Gemini CLI,
also need `trust_idle`. Messaging is local to one herdr server.

## Tests

```sh
python3 -m unittest discover tests      # against a fake herdr
```

With Codex CLI 0.172.0 installed, include the real workspace sandbox and shell
tool in the install regression. It uses a disposable home, the shipped rules,
a local model fixture and a test mailbox. Run on either Linux or macOS.

```sh
HERDR_TEST_CODEX=codex python3 -m unittest discover -s tests -p test_codex_install.py
```
