"""Run: python3 -I ~/.claude/skills/memguard/scripts/test_memguard.py"""
import importlib.util
import os

spec = importlib.util.spec_from_file_location("memguard", os.path.join(os.path.dirname(__file__), "memguard.py"))
mg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mg)

CLAUDE = "/home/u/.local/share/claude/versions/2.1.0"
CODEX = "/home/u/.codex/packages/app-server-daemon/current/bin/codex"

# Codex only as the binary of a Codex install.
assert mg.is_agent_path(CODEX)
assert mg.is_agent_path("/opt/homebrew/Caskroom/codex/0.9/codex-aarch64-apple-darwin")
assert mg.is_agent_path("/Applications/Codex.app/Contents/Resources/codex")
assert not mg.is_agent_path("/home/u/bin/codex")
assert not mg.is_agent_path("/tmp/codex")
assert not mg.is_agent_path("/usr/bin/git")

# Claude's own binary started again by Claude is a helper; Codex started by Claude is an agent.
assert mg.is_agent_path(CLAUDE)
assert not mg.is_agent_root(CLAUDE, CLAUDE)
assert mg.is_agent_root(CODEX, CLAUDE)
assert mg.is_agent_root(CLAUDE, "/bin/zsh")
assert not mg.is_agent_root("/home/u/bin/codex", "/bin/zsh")
print("ok")
