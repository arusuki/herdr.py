# TODO

## Codex support

Verified on macOS and Ubuntu 22.04 with Codex CLI 0.172.0, herdr 0.9.5 and its bundled Codex
manifest 2026.10.11.1. The tests used separate herdr socket, configuration and
state paths. An authenticated Codex session answered a real `herdr.py ask`
with `herdr.py reply`. A local test model endpoint made the timing of working
turns and approval requests reproducible in the same CLI.

- [x] **Read the input box.** Captured visible ANSI screens for idle and working
  composers, a narrow split, drafts, shell mode and dialogs. Whitespace-only
  drafts lose the dim placeholder. A transcript prompt and a menu selection
  have different styling from the live composer. Unknown layouts stay queued.
  [Monochrome screens](tests/fixtures/codex-0.172.0.json), [dark terminal](tests/fixtures/codex-0.172.0-dark.json), [light terminal](tests/fixtures/codex-0.172.0-light.json)
- [x] **Check shell mode.** Pasting a harmless `printf` probe through
  `agent.prompt` at the `!` marker executed it and displayed its output.
- [x] **Profile.** The built-in `codex` profile supplies the messaging protocol.
  Codex rules allow messaging and prompt for session lifecycle commands.
  [Setup](README.md#codex-cli)
- [x] **Sandbox.** macOS Seatbelt denied the default socket connection and a
  write in `~/.local/state` under `workspace-write`. Allowing the exact socket
  in `codex sandbox` permitted the connection. The messaging rules worked for
  the real Codex shell tool. Seatbelt returned EPERM for a living pane process
  and its process group. An inconclusive probe keeps the actor alive.
- [x] **Resume.** A spawned Codex recorded its own thread ID through `whoami`.
  After `stop`, `resume` reopened that thread in a new pane. A session without a
  recorded ID gets no resume hint. On Linux a real subagent reported the same
  root ID as the parent. After `/new` and `/fork`, `whoami` recorded the new
  roots. Reopening the original thread through the agent picker restored its ID.
  With herdr's Codex integration installed, a peer sent immediately after a
  manual `codex resume ID`. The SessionStart report reconnected the original
  mailbox and both the previously queued and newly sent prompts reached Codex.
- [x] **Identity and readiness.** The shell tool identified itself as the
  spawned Codex and reported its parent. The manifest proved idle and detected
  trust, update and command approval dialogs. An initial task in a fresh
  directory stayed queued until the trust dialog was answered.
- [x] **Delivery during work.** Enter steered the active turn in the tested CLI.
  herdr.py queues in its mailbox while Codex works. `wait --delivered`
  submitted the message as a separate prompt once the pane became idle.
  With animations off, both `Working (0s • f12 to interrupt)` and
  `Working (0s)` were recognized in a real terminal. An open subagent accepted
  keyboard input. The peer's message stayed queued until the main view reopened.
  [Resume and subagent probe](https://github.com/arusuki/herdr.py/actions/runs/46627786499/job/142573981726)
- [x] **Long and multiline input.** A 90-line Unicode body reached the model in
  one prompt. A body above the inline limit arrived as an excerpt and `show`
  returned all 100 lines before the recipient replied.
- [x] **Ctrl+Z and fg.** Suspending Codex put the shell in the foreground.
  Sending to the suspended agent was refused. Bringing it back restored the
  foreground process group.

On Linux the default mailbox outside the workspace was read-only. Granting
write access to just the mailbox exposed the socket denial (EPERM).
With network access enabled, the mailbox still needed write access, and
`gone()` returned false for the hidden pane processes. With the messaging rules,
`whoami`, `send`, `ask` and `reply -f FILE` succeeded. A redirected `show`
left the protected test file untouched.
[Linux commands and raw output](https://github.com/arusuki/herdr.py/actions/runs/46606092162/job/142499113529)

With an immediately responding local model endpoint, 11 of 12 Linux sends and
16 of 20 macOS sends returned `uncertain` with `agent_prompt_stalled`. All 16
macOS messages marked uncertain appeared in the model input. The mailbox keeps
these messages from being submitted twice.
