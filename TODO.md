# TODO

## Codex support

Codex can use herdr.py to message others and take replies with `ask`, `wait`,
and `inbox`. Nothing is typed into Codex unless the user lists it in
`trust_input`, because its input box isn't read. None of this has run against a
real Codex: the paths are only covered by the fake herdr in `tests/`.

Needs a machine with Codex installed and logged in. Work in an isolated herdr
server (its own `HERDR_SOCKET_PATH`, `XDG_CONFIG_HOME`, and `XDG_STATE_HOME`).

- [ ] **Read the input box.** Write `codex_box_problem(screen)` beside
  `claude_box_problem`: tell an empty box from a draft, a placeholder, and shell
  mode, in idle and working screens, and queue whatever it doesn't recognize.
  Capture real ANSI screens first and keep them as test fixtures. Then drop
  Codex from what `reads_input` refuses.
- [ ] **Check the shell-mode danger.** Find out whether a prompt pasted while
  the box is in `!` mode runs as a command, as it does in Claude Code.
- [ ] **Profile.** Ship `[profile.codex]` with Codex's own means of
  - telling the session what it may do for other agents (the equivalent of
    `--append-system-prompt PROTOCOL`; without it, Claude refused to reply), and
  - running the messaging commands without approval (the equivalent of
    `--allowedTools`), but not `spawn`, `resume`, and `stop`.
- [ ] **Sandbox.** With `workspace-write`, check whether herdr.py can connect to
  herdr's Unix socket and write the mailbox in `~/.local/state/herdr-py`.
  Document the settings that it needs, and name the sandbox in the error when it
  is in the way. Check `gone()` there too: it must not take a process that the
  sandbox hides for one that ended.
- [ ] **Resume.** A spawned Codex records its `CODEX_THREAD_ID` as its session
  when it first runs herdr.py. Use it with `codex resume ID`: make the resume
  arguments depend on the kind, and drop the `claude` conditions in `resumable`
  and `cmd_resume`. Decide what to do if it never ran herdr.py.
- [ ] **Verify against a real Codex:**
  - [ ] `me()`: its commands run outside the pane's foreground process group.
    Its source uses `setsid`/`setpgid`, so they should; otherwise they are taken
    for the user's own shell (`pgid == os.getpgrp()`).
  - [ ] herdr's manifest proves idle (`visible_idle`), so that `trust_idle`
    isn't needed, and recognizes trust, update, and approval dialogs.
  - [ ] `spawn`: readiness signals, and a first start in an untrusted directory.
  - [ ] Delivery while it works: queued by Codex, not merged into the turn's
    input or lost.
  - [ ] Long and multi-line messages arrive whole, as one prompt.
  - [ ] Ctrl+Z and `fg`.
