# herdr.py

Lets coding agents in [herdr](https://herdr.dev) panes message each other and
start sessions. One file, Python 3.11+, no dependencies, Linux and macOS.

```sh
ln -s "$PWD/herdr.py" ~/.local/bin/herdr.py    # where herdr's panes find it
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

## Configuration

`~/.config/herdr-py/config.toml`, all optional:

```toml
max_children = 4        # living sessions that one agent may have spawned
max_depth = 1           # 1: sessions that were spawned can't spawn
max_hops = 8            # replies to replies, before the user must step in
trust_idle = []         # agent kinds whose idle state needs no visible proof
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
- **A message is typed only where it's safe**: not into dialogs, screens that
  herdr doesn't recognize, or a Claude Code input box that holds a draft or is
  in `!` shell mode. Until then it stays `queued`. There is no daemon: any
  later `herdr.py` command delivers what it can, and `wait --delivered` keeps
  trying. After a day, it fails.
- **Who is who** is a process in a terminal, not a name: an agent that takes
  over a name or a pane doesn't get its predecessor's messages. Claude Code
  sessions keep theirs when they are resumed.
- **Limits.** Mutual `ask`s are refused, and long exchanges end.
  These guard against mistakes; they aren't a security boundary: any program
  of yours can use herdr's socket, and senders can be forged.

Input boxes are only understood for Claude Code. Nothing is typed into other
agents, where a message could submit your draft or run in a shell mode, unless
you list them in `trust_input`. They can still message others, and take replies
with `ask`, `wait`, or `inbox`. Agents whose screens give herdr no proof of being
idle, such as Gemini CLI, also need `trust_idle`. Resuming works for Claude Code
only, and only Claude Code has been tested for real; [TODO.md](TODO.md) has what
Codex needs. Other machines' agents are out of reach.

## Tests

```sh
python3 -m unittest discover tests      # against a fake herdr
```
