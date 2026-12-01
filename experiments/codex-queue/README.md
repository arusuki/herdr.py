# PR #5 · Codex queue experiment

On Codex CLI 0.172.0, herdr can deliver to a recorded root with `codex queue --thread ID --message TEXT`. The receiver can keep its existing embedded launch. This worked even with no daemon running. The sender must omit `--no-daemon` from the **queue command**.

Tested on macOS 15.7.3 arm64 and Ubuntu 24.04.3 arm64 in Docker with a non-root Linux user, using herdr 0.9.5. WSL remains untested. The CLI, TUI, app servers, shell tools, herdr processes and SQLite mailboxes were real. An isolated loopback Responses fixture produced known replies, held a turn open, and requested specific tool calls. A marker in the project's `AGENTS.md` appeared in the captured model requests. The results establish transport behavior. A live model's willingness to follow the registration prompt is a separate question.

## Launch and the first message

| Experiment | Observed on both systems |
| --- | --- |
| Plain TUI attached to a daemon started outside herdr | Delivery to a known root UUID worked. In a fresh herdr pane the shell tool ran the installed `herdr.py whoami` and got `not_in_herdr`, even with shell environment inheritance enabled. The mailbox had no root ID and its first task stayed queued. Moving the protocol to `AGENTS.md` alone did not solve registration. |
| TUI launched with `-c developer_instructions=…` | The thread was absent from the shared daemon's loaded list. The CLI accepted a message and the live embedded TUI displayed the reply after 9.55 s on macOS and 9.85 s on Linux in one timed trial per platform. |
| Fresh home, only a `codex --no-daemon` TUI | `codex app-server daemon version` found no socket before or after sending. Plain `codex queue` returned 0 and the reply appeared in the embedded TUI. Adding `--no-daemon` to the queue command itself returned 1 in a separate test. |
| `spawn -m` with an embedded receiver | herdr saved the task, then passed a short registration prompt as a single launch argument. The root ran the installed `herdr.py whoami`. With the resulting root ID, the prototype queued the original envelope. The receiver history contains one registration turn and one completed task turn. The existing spawn JSON initially reported a null session ID even though the mailbox subsequently contained the ID. |
| Another Codex sends from its shell tool | A second embedded TUI ran the installed `herdr.py send receiver -m RULE_MARK` under the repository's unmodified messaging rules and a workspace permission profile. The sender reported `submitted`. The intended receiver completed exactly one turn containing that message ID and body. |
| Closed receiver | The CLI accepted the message while the target was unloaded. The message remained in the queue. Running `codex resume ID` in a TUI dispatched it and displayed the reply. |

On macOS, `queue --resume` against a live embedded writer also returned **0** and a submission ID. Stderr reported that resuming failed because the thread already had an active writer. The original embedded TUI subsequently consumed the queue. Retrying on that warning would risk sending a second copy.

## Delivery and status

| Receiver state | Observed result |
| --- | --- |
| Idle | The root displayed the new user message and reply. |
| Working | Two new submission IDs were visible through `thread/queue/list` while only the original turn was active. One was withdrawn. The other started as a separate turn after the original completed. |
| Child view open | The child stayed selected and its history contained only its own turn. Switching back to the root showed the queued message and reply. |
| Unsent draft or shell-mode draft | The root handled the queued turn. The composer retained the draft in both modes. The shell command was never submitted. |
| Approval pending | The prompt stayed open and the message stayed queued. Approving the harmless command let the active turn complete and the next turn start. Canceling the command interrupted the active turn. The pending message was still listed after at least 15 s. An explicit `thread/queue/start` started it. |

**Queue acceptance and turn start can be distinguished.** The CLI prints a submission ID for both a busy and an idle target. The experimental list response includes that ID and a separate `clientUserMessageId`. For the busy test, the client ID then appeared as `userMessage.clientId` in the completed turn returned by `thread/read`. An application using `thread/queue/add` directly can supply its own client message ID before the queue drains. With the CLI alone, herdr's unique envelope ID also appears in the delivered content.

**Withdrawal is conditional.** While the target was busy, `thread/queue/delete` returned `deleted: true` for the pending ID. It disappeared from the list and never entered history. Deleting an already consumed ID returned `deleted: false`. The 0.172.0 experimental add schema contains no deadline or TTL. Once herdr hands a message over, its existing 24-hour mailbox sweep cannot guarantee expiration in Codex. [Upstream queue implementation](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/ext/queue/src/service.rs) · [CLI implementation](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/tui/src/session_queue_commands.rs)

## Prototype and evidence

[Prototype patch](prototype.patch) applies to PR head `880a836`. It keeps herdr's live-process checks and existing envelope, tries the queue for a recorded Codex UUID, and adds the registration prompt for a new Codex task. It uses CLI acceptance for the mailbox's `submitted` state. Receipt storage, withdrawal, deadlines, and reconciliation after an ambiguous failure were outside this patch. Rebinding after a manual root switch was not exercised.

For a manual rerun in a disposable checkout, apply the patch there and install that copy in the test environment. The tested herdr profile was named `embed`, with `kind = "codex"` and `args = ["-c", 'developer_instructions="Use the project messaging protocol."']`. Put the protocol in the project's `AGENTS.md`. With the existing messaging rules installed, run `herdr.py spawn receiver --profile embed -m "Reply with FIRST"`. From a second embedded Codex pane have its shell tool run `herdr.py send receiver -m SECOND`. Check both envelopes in the receiver's actual thread history. For the plain-launch control, define a herdr profile with `kind = "codex"` and `args = []`, put the messaging protocol in the project's `AGENTS.md`, and start the shared daemon outside herdr before spawning.

The JSONL files contain selected CLI output, experimental RPC responses, TUI captures and model-request excerpts. Each file contains only data from isolated test sessions. [macOS observations](macos.jsonl) · [Linux observations](linux.jsonl)
