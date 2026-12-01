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
the copy installed above. Keep the script, its directory, the rules, Python,
the Codex CLI and their runtimes outside every agent-writable root. Put trusted
bin directories first on PATH.
Replacing the directory entry also replaces a symlink left by an older install.
The script uses Python isolated mode to keep workspace modules and user Python
paths out of its imports.

Before installing the rules, use a trusted Python 3.11+ interpreter to check the
PATH the receiving shell will use. Run the check from this checkout and pass
the workspace, worktrees and any other agent-writable roots as arguments.
It checks the installed copy, its shebang and the PATH lookups for `herdr.py`,
`python3` and `codex`, including earlier directories where a writable copy
could take precedence.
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
command -v codex     # trusted CLI with the queue subcommand (tested with 0.172.0)
herdr.py spawn reviewer --profile codex -m "Review the current diff"
```

For project-only permissions, use the trusted project's `.codex/rules/`
directory when Codex protects that directory from agent writes.

The built-in `codex` profile supplies the messaging protocol through
`-c developer_instructions=…`. This also keeps the Codex shell tools in the
pane's environment so they can identify their herdr mailbox. For a manually
started pane, put the protocol above in the project's `AGENTS.md` and start
`codex --no-daemon` (or `codex --no-daemon resume ID`). A shared daemon can
inherit the pane ID of the first Codex that starts it. herdr.py checks the
shell tool's parent processes against the pane's foreground job and shell
before using its identity. An unrelated or hidden process tree (for example,
in a separate PID namespace) gives `codex_pane_unverified`. The foreground
job must contain the Codex process that runs the tool. A daemon started
outside herdr can give `not_in_herdr`. Use an embedded session in the pane
and run `herdr.py whoami` with the pane's parent processes visible.
Senders and receivers must use the same local Codex home. To keep your own
`developer_instructions` when spawning, use the project protocol and set
`kind = "codex"` in your herdr profile. A Codex profile with no arguments
defaults to `--no-daemon`. Include that flag when supplying your own launch
arguments for an embedded session.

With `workspace-write`, both macOS and Linux can deny writes to the mailbox
outside the workspace and connections to herdr's Unix socket. The supplied
rules let Codex run the nine messaging subcommands outside the sandbox and
request approval for `spawn`, `resume`, and `stop`. Use the command name
`herdr.py` on PATH so it matches the rules. All panes need to use the same
socket and state directory. [Codex rules](https://developers.openai.com/codex/rules/)

Use `-f FILE` with a simple workspace filename for long replies or text that
needs shell quoting. This keeps the command itself a literal match for the rule.

### Codex delivery

herdr.py submits each envelope with `codex queue --thread ROOT_UUID --message TEXT`.
Other local users who can inspect process arguments can read the envelope while the CLI runs.
Codex starts a new turn when the root is available. You can keep editing a draft,
viewing a subagent or answering an approval in the TUI. An embedded session may
take about ten seconds to pick up a queued message.

`spawn -m` saves the task, then starts Codex with a short prompt to run
`herdr.py whoami`. That command records `CODEX_SESSION_ID` and releases the
first task. For a manually started pane, a session spawned without a task, or
an older mailbox, have Codex run `herdr.py whoami` once. Until then messages
stay in herdr's mailbox with reason `root_unknown`. After `/new` or another
root switch, messages still go to the previously registered thread until
the new root runs `herdr.py whoami`. If the previous thread has unloaded,
Codex can accept messages for it and leave them pending there. herdr reports
those messages as `submitted`.

For a manual resume, herdr's trusted Codex SessionStart hook can reconnect an
already registered root to its mailbox. Install it with
`herdr integration install codex`. If the hook is absent or reports a rollout
path, run `herdr.py whoami` in the resumed pane before a peer sends to it.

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

- The SQLite mailbox stores message IDs, replies and delivery states in
  `~/.local/state/herdr-py/`, one file per herdr server. `ask` waits for
  a reply to the specific message.
- A message moves from `queued` to `submitted` and then to `replied`.
  For Codex, `submitted` and `wait --delivered` mean the CLI accepted the
  envelope. A busy or interrupted thread can still have that envelope pending.
  For terminal input, `submitted` means herdr typed the envelope. A waiting
  caller can also collect a reply directly from the mailbox.
- Claude Code delivery waits for a recognized input box. A draft, shell mode
  or dialog keeps the message queued. Later herdr.py commands retry pending
  delivery. Messages still in herdr's queue expire after one day. Once Codex
  accepts an envelope, Codex owns its lifetime. If submission may have succeeded
  before an error, herdr records `uncertain` and skips automatic retries.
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
tool in the install regression. The shell tool checks that it cannot create a
marker outside the checkout or open the installed copy for writing. It then
empties the disposable checkout's script and runs `herdr.py whoami` through the
shipped rules against a test mailbox. Run on either Linux or macOS.

```sh
HERDR_TEST_CODEX=codex python3 -m unittest discover -s tests -p test_codex_install.py
```
