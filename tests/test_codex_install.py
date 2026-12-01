"""Installation checks. Set HERDR_TEST_CODEX to a Codex executable for the sandbox check."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from test_herdr import FakeHerdr

REPO = Path(__file__).resolve().parents[1]


class WhoamiModel(BaseHTTPRequestHandler):
    """A local Responses fixture that asks only for the installed whoami command."""

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        outputs = [item["output"] for item in request["input"] if item.get("type") == "function_call_output"
                   and item.get("call_id") == "whoami"]
        if outputs:
            self.server.outputs.extend(outputs)
            item = {"type": "message", "id": "done", "role": "assistant",
                    "content": [{"type": "output_text", "text": "Done."}]}
        else:
            item = {"type": "function_call", "id": "call", "call_id": "whoami", "name": "exec_command",
                    "arguments": json.dumps({"cmd": "herdr.py whoami", "login": False})}
        response = {"id": "r-" + item["id"], "object": "response"}
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event, data in (
            ("response.created", {"response": response | {"status": "in_progress", "output": []}}),
            ("response.output_item.added", {"output_index": 0, "item": item}),
            ("response.output_item.done", {"output_index": 0, "item": item}),
            ("response.completed", {"response": response | {"status": "completed", "output": [item]}}),
        ):
            payload = json.dumps({"type": event, **data})
            self.wfile.write(f"event: {event}\ndata: {payload}\n\n".encode())

    def log_message(self, *args):
        pass


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.project = self.home / "project"
        self.project.mkdir()
        self.source = self.project / "herdr.py"
        shutil.copy2(REPO / "herdr.py", self.source)
        shutil.copy2(REPO / "install.sh", self.project)
        self.installed = self.home / ".local/bin/herdr.py"
        self.installed.parent.mkdir(parents=True)
        self.installed.symlink_to(self.source)
        self.codex = self.installed.with_name("codex")
        self.env = {"HOME": str(self.home), "PATH": os.pathsep.join(
            [str(self.installed.parent), str(Path(sys.executable).parent), os.defpath])}

    def install(self):
        subprocess.run(["/bin/sh", "install.sh"], cwd=self.project, env=self.env, check=True)

    def preflight(self, *prefix):
        env = self.env | {"PATH": os.pathsep.join([*map(str, prefix), self.env["PATH"]])}
        return subprocess.run([sys.executable, "-I", REPO / "codex/check_install.py", self.project],
                              cwd=self.project, env=env, capture_output=True, text=True)

    def test_reinstall_replaces_link_and_isolates_imports(self):
        self.codex.symlink_to(sys.executable)  # executable stand-in for the PATH check
        self.assertNotEqual(self.preflight().returncode, 0)
        self.install()
        check = self.preflight()
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertFalse(self.installed.samefile(self.source))
        self.assertEqual(self.installed.read_bytes(), self.source.read_bytes())
        # An empty module cannot provide ArgumentParser if the workspace leaks
        # onto the installed script's import path.
        (self.project / "argparse.py").touch()
        subprocess.run([self.installed, "--help"], cwd=self.project, stdout=subprocess.DEVNULL,
                       env=self.env | {"PYTHONPATH": str(self.project)}, check=True)

    def test_lookup_checks_writable_directories_and_symlink_chains(self):
        self.install()
        self.codex.symlink_to(sys.executable)
        venv = self.project / ".venv/bin"
        venv.mkdir(parents=True)
        for name in (None, "herdr.py", "python3"):
            with self.subTest(name=name):
                if name:
                    (venv / name).touch(mode=0o755)
                self.assertIn("writable root", self.preflight(venv).stderr)
                if name:
                    (venv / name).unlink()
        self.assertIn("relative PATH", self.preflight(".").stderr)
        alias = self.home / "bin"
        alias.mkdir()
        link = venv / "interpreter"
        link.symlink_to(sys.executable)
        (alias / "python3").symlink_to(link)
        self.assertIn("writable root", self.preflight(alias).stderr)
        (alias / "python3").unlink()
        (alias / "codex").symlink_to(link)
        self.assertIn("writable root", self.preflight(alias).stderr)

    @unittest.skipUnless(os.environ.get("HERDR_TEST_CODEX"), "set HERDR_TEST_CODEX for the real sandbox")
    def test_installed_copy_in_codex_workspace_sandbox(self):
        self.install()
        codex = shutil.which(os.environ["HERDR_TEST_CODEX"])
        self.assertIsNotNone(codex, "HERDR_TEST_CODEX must name an installed Codex CLI")
        config = self.home / ".codex"
        rules = config / "rules/herdr.rules"
        rules.parent.mkdir(parents=True)
        shutil.copyfile(REPO / "codex/herdr.rules", rules)
        # The entire fixture is temporary. Give only its project the write
        # access it would have in a checkout outside the system temp directory.
        permissions = ('[permissions.install]\nextends = ":workspace"\n[permissions.install.filesystem]\n'
                       '":tmpdir" = "read"\n":slash_tmp" = "read"\n')
        config_file = config / "config.toml"
        config_file.write_text(permissions, encoding="utf-8")
        env = self.env | {"CODEX_HOME": str(config), "PATH": self.env["PATH"] + os.pathsep + os.environ["PATH"]}
        for command, decision in (("whoami", "allow"), ("spawn", "prompt")):
            output = subprocess.check_output(
                [codex, "execpolicy", "check", "--rules", rules, "--", "herdr.py", command],
                cwd=self.project, env=env, text=True)
            self.assertEqual(json.loads(output)["decision"], decision)
        # Request a write-only descriptor without creating, truncating or
        # changing either file. Report only permission denials as a pass.
        probe = """
import errno, os, sys
for path, writable in zip(sys.argv[1:], (True, False), strict=True):
    try:
        fd = os.open(path, os.O_WRONLY)
    except OSError as exc:
        if writable or exc.errno not in (errno.EACCES, errno.EPERM, errno.EROFS):
            raise
    else:
        os.close(fd)
        if not writable:
            sys.exit("installed copy is writable in the sandbox")
"""
        subprocess.run([codex, "sandbox", "-P", "install", "-C", self.project, "--",
                        sys.executable, "-I", "-c", probe, self.source, self.installed],
                       cwd=self.project, env=env, check=True)

        # Now exercise the allowed command through the real shell tool. The
        # mailbox and socket are outside the workspace, as in a normal install.
        sock = str(self.home / "herdr.sock")
        fake = FakeHerdr(sock)
        self.addCleanup(fake.server.close)
        pane = fake.pane(kind="codex", name="install-check")
        model = ThreadingHTTPServer(("127.0.0.1", 0), WhoamiModel)
        self.addCleanup(model.server_close)
        model.outputs = []
        threading.Thread(target=model.serve_forever, daemon=True).start()
        self.addCleanup(model.shutdown)
        config_file.write_text(
            'model="gpt-5.4"\nmodel_provider="fixture"\napproval_policy="on-request"\n'
            'default_permissions="install"\n[shell_environment_policy]\ninherit="all"\n'
            '[model_providers.fixture]\nname="Fixture"\nwire_api="responses"\n'
            f'base_url="http://127.0.0.1:{model.server_port}/v1"\n' + permissions, encoding="utf-8")
        env.update(HERDR_SOCKET_PATH=sock, HERDR_ENV="1", HERDR_PANE_ID="w1:p1",
                   XDG_STATE_HOME=str(self.home / "state"), SHELL="/bin/sh")
        # This test process stands in for the pane shell. The CLI and its
        # descendants form a real foreground job, including the shell tool.
        with fake.lock:
            proc = subprocess.Popen([codex, "exec", "--skip-git-repo-check", "--ephemeral", "Run herdr.py whoami."],
                                    cwd=self.project, env=env, process_group=0, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True)
            pane.update(shell=os.getpid(), pgid=proc.pid)
        try:
            _, stderr = proc.communicate(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        self.assertEqual(proc.returncode, 0, stderr)
        self.assertEqual(len(model.outputs), 1, model.outputs)
        who = json.loads(model.outputs[0].splitlines()[-1])
        self.assertEqual((who["name"], who["kind"], who["pane"]), ("install-check", "codex", "w1:p1"))
        self.assertTrue(who["session_id"])
