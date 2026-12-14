"""Static checks for the Python scripts that the WinUI services run over SSH.

The Windows app cannot be built on Linux, so these tests read the C# sources,
rebuild each embedded Python script with sample values and check it.
Run with: python3 -m unittest discover -s tests
"""
import ast
import pathlib
import re
import unittest

SERVICES = pathlib.Path(__file__).resolve().parent.parent / "src" / "HermesDesktop.WinUI" / "Services"
SCRIPT_RE = re.compile(r'var pythonScript = @"(.*?)(?<!")";\s*$', re.S | re.M)
CONCAT_RE = re.compile(r'" \+ (\w+) \+ @"')


def scripts(name):
    source = (SERVICES / name).read_text(encoding="utf-8")
    out = []
    for body in SCRIPT_RE.findall(source):
        body = CONCAT_RE.sub(lambda m: '"sample"' if not m.group(1).startswith(("has", "pyYolo")) and m.group(1) != "pyTimeout"
                             else ("300" if m.group(1) == "pyTimeout" else "False"), body)
        out.append(body.replace('""', '"'))
    return source, out


def undefined_names(script):
    tree = ast.parse(script)
    defined = set(dir(__builtins__)) if isinstance(__builtins__, dict) is False else set(__builtins__)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            defined.update((a.asname or a.name).split(".")[0] for a in node.names)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            defined.add(node.name)
            defined.update(a.arg for a in node.args.args) if isinstance(node, ast.FunctionDef) else None
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            defined.add(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            defined.add(node.name)
        elif isinstance(node, ast.arg):
            defined.add(node.arg)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    return used - defined


class RemoteScriptTests(unittest.TestCase):
    def test_python_scripts_are_never_sent_to_the_shell(self):
        for path in SERVICES.glob("*.cs"):
            self.assertNotIn("ExecuteAsync(pythonScript", path.read_text(encoding="utf-8"),
                             f"{path.name} runs a Python script as a shell command")

    def test_kanban_scripts_compile(self):
        _, found = scripts("KanbanService.cs")
        self.assertEqual(len(found), 4)
        for script in found:
            compile(script, "kanban", "exec")

    def test_chat_script_has_no_undefined_names(self):
        _, found = scripts("HermesChatService.cs")
        self.assertEqual(len(found), 1)
        self.assertEqual(undefined_names(found[0]), set())

    def test_chat_session_id_regex_matches_common_forms(self):
        _, found = scripts("HermesChatService.cs")
        pattern = ast.literal_eval(re.search(r"re\.search\((r'[^']*')", found[0]).group(1))
        for text in ("session_id: abc-123", "Session ID abc-123", "session-id=abc-123"):
            m = re.search(pattern, text, re.IGNORECASE)
            self.assertIsNotNone(m, text)
            self.assertEqual(m.group(1), "abc-123")

    def test_chat_reports_failure_on_non_zero_exit(self):
        _, found = scripts("HermesChatService.cs")
        self.assertIn("'ok': exit_code == 0 and not timed_out", found[0])


if __name__ == "__main__":
    unittest.main()
