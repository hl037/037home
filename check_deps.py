#!/usr/bin/env python3
"""Check the external dependencies of the Neovim configuration.

Prints each dependency with its status, then the commands installing the
missing ones. The exit status is the number of missing required dependencies
(capped at 255).

Each dependency has a Detect (how to know it is present) and an Add (how to
install it). An Add names a command symbol and the class building that
command: the first missing dependency of a symbol creates the command object,
the following ones extend it, so packages of the same manager end up in a
single command line.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


# ─── Detection ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Detect:
  """Presence check of a dependency. `what` is the displayed checked item."""
  check: Callable[[], bool]
  what: str


def exe(name: str) -> Detect:
  return Detect(lambda: shutil.which(name) is not None, name)


def pkg(name: str) -> Detect:
  def check() -> bool:
    return subprocess.run(["pacman", "-Q", name], capture_output=True).returncode == 0
  return Detect(check, f"pacman -Q {name}")


def module(name: str, python: str = "python") -> Detect:
  def check() -> bool:
    if shutil.which(python) is None:
      return False
    return subprocess.run([python, "-c", f"import {name}"], capture_output=True).returncode == 0
  return Detect(check, f"{python}: import {name}")


def path(p: str) -> Detect:
  return Detect(lambda: Path(p).expanduser().exists(), p)


def all_of(*detects: Detect) -> Detect:
  return Detect(lambda: all(d.check() for d in detects), " + ".join(d.what for d in detects))


def any_of(*detects: Detect) -> Detect:
  return Detect(lambda: any(d.check() for d in detects), " | ".join(d.what for d in detects))


# ─── Commands ───────────────────────────────────────────────────────────────

class Pacman:
  """`pacman -S --needed` command accumulating packages."""
  header = "pacman"

  def __init__(self) -> None:
    self.packages: list[str] = []

  def add(self, *packages: str) -> None:
    for p in packages:
      if p not in self.packages:
        self.packages.append(p)

  def __str__(self) -> str:
    return "sudo pacman -S --needed " + " ".join(self.packages)


class PacmanOptional(Pacman):
  header = "pacman (optional)"


class Manual:
  """Free-form instructions, one per line."""
  header = "manual"

  def __init__(self) -> None:
    self.lines: list[str] = []

  def add(self, line: str) -> None:
    if line not in self.lines:
      self.lines.append(line)

  def __str__(self) -> str:
    return "\n".join(self.lines)


@dataclass(frozen=True)
class Add:
  """Contribution of a missing dependency to the command named `symbol`.

  `factory` builds the command object when the symbol has none yet; `apply`
  then modifies that object.
  """
  symbol: str
  factory: Callable[[], Any]
  apply: Callable[[Any], None]


def pacman(*packages: str) -> Add:
  return Add("pacman", Pacman, lambda c: c.add(*packages))


def pacman_opt(*packages: str) -> Add:
  return Add("pacman-opt", PacmanOptional, lambda c: c.add(*packages))


def manual(line: str) -> Add:
  return Add("manual", Manual, lambda c: c.add(line))


# ─── Dependencies ───────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Dependency:
  name: str
  why: str
  detect: Detect
  add: Add
  optional: bool = False


VIMRC = Path(__file__).resolve().parent / "vimrc"

# blink.cmp is built with cargo unless HOST_ENV is "bnpp" (.vimrc).
BLINK_LUA = os.environ.get("HOST_ENV") == "bnpp"

# Required: needed by :PlugInstall (clones and build hooks), or by the first
# start of nvim once the plugins are installed, including the dependencies
# whose absence prints an error at startup. Optional: only used by commands,
# LSP/DAP sessions or specific filetypes.
DEPENDENCIES: list[Dependency] = [
  # Startup
  Dependency("neovim", "editor", exe("nvim"), pacman("neovim")),
  Dependency("python", "UltiSnips at startup, vimSum hook", exe("python"), pacman("python")),
  Dependency("python-pynvim", "UltiSnips at startup, vimSum hook (:UpdateRemotePlugins)", module("pynvim"), pacman("python-pynvim")),

  # :PlugInstall
  Dependency("git", "vim-plug clones", exe("git"), pacman("git")),
  Dependency("base-devel", "vimproc (make), fzf-native and treesitter parser (cc) hooks", all_of(exe("make"), exe("cc")), pacman("base-devel")),
  Dependency("cmake", "telescope-fzf-native hook (load_extension('fzf') at startup)", exe("cmake"), pacman("cmake")),
  Dependency("tree-sitter-cli", ":TSUpdate hook (nvim-treesitter main)", exe("tree-sitter"), pacman("tree-sitter-cli")),
  Dependency("curl / tar", ":TSUpdate hook (parser downloads)", all_of(exe("curl"), exe("tar")), pacman("curl", "tar")),
  Dependency("rust", "blink.cmp hook (cargo build), unless HOST_ENV=bnpp", exe("cargo"),
             pacman_opt("rust") if BLINK_LUA else pacman("rust"), optional=BLINK_LUA),

  # First start: Mason installs the ensure_installed servers and adapters
  # and reports an error for each failure.
  Dependency("curl | wget", "Mason (downloads)", any_of(exe("curl"), exe("wget")), pacman("curl")),
  Dependency("unzip / gzip", "Mason (codelldb, cppdbg, rust_analyzer, lua_ls)", all_of(exe("unzip"), exe("gzip")), pacman("unzip", "gzip")),
  Dependency("nodejs / npm", "Mason: pyright, vtsls, vue_ls", all_of(exe("node"), exe("npm")), pacman("nodejs", "npm")),
  Dependency("go", "Mason: gopls", exe("go"), pacman("go")),

  # Commands, LSP, DAP
  Dependency("clangd", "C/C++ LSP (outside Mason)", exe("clangd"), pacman_opt("clang"), optional=True),
  Dependency("gdb", "cppdbg", exe("gdb"), pacman_opt("gdb"), optional=True),
  Dependency("lldb", "debugging outside codelldb", exe("lldb"), pacman_opt("lldb"), optional=True),
  Dependency("python-debugpy", "nvim-dap-python", module("debugpy"), pacman_opt("python-debugpy"), optional=True),
  Dependency("coreutils", "filetreeasy (cp, ln)", all_of(exe("cp"), exe("ln")), pacman_opt("coreutils"), optional=True),
  Dependency("ripgrep", "telescope live_grep, :TelescopeRG", exe("rg"), pacman_opt("ripgrep"), optional=True),
  Dependency("fd", "telescope find_files, venv-selector", exe("fd"), pacman_opt("fd"), optional=True),
  Dependency("grammalecte", "vim-Grammalecte",
             any_of(path("~/.vim/g/grammalecte-cli.py"), path(str(VIMRC / "g/grammalecte-cli.py"))),
             manual("Grammalecte: extract grammalecte-cli.py and its modules into ~/.vim/g/"), optional=True),
  Dependency("languagetool", "vim-LanguageTool", exe("languagetool"), pacman_opt("languagetool"), optional=True),
  Dependency("clipboard", "+ register", any_of(exe("wl-copy"), exe("xclip")), pacman_opt("wl-clipboard"), optional=True),
  Dependency("dolphin", "me.lua: file manager in the cwd", exe("dolphin"), pacman_opt("dolphin"), optional=True),
  Dependency("konsole", "me.lua: terminal in the cwd", exe("konsole"), pacman_opt("konsole"), optional=True),
  Dependency("latexmk", "vimtex", exe("latexmk"),
             pacman_opt("texlive-basic", "texlive-latexextra", "texlive-binextra"), optional=True),
  Dependency("xdg-open", "vimtex (PDF opening)", exe("xdg-open"), pacman_opt("xdg-utils"), optional=True),
]


# ─── Engine ─────────────────────────────────────────────────────────────────

@dataclass
class Style:
  enabled: bool
  codes: dict[str, str] = field(default_factory=lambda: {
    "green": "32", "red": "31", "yellow": "33", "dim": "2", "bold": "1",
  })

  def __call__(self, color: str, text: str) -> str:
    if not self.enabled:
      return text
    return f"\033[{self.codes[color]}m{text}\033[0m"


def run(deps: list[Dependency]) -> int:
  s = Style(sys.stdout.isatty())
  commands: dict[str, Any] = {}
  missing = 0
  width = max(len(d.name) for d in deps)

  for d in deps:
    ok = d.detect.check()
    if ok:
      mark = s("green", "✓")
    elif d.optional:
      mark = s("yellow", "✗")
    else:
      mark = s("red", "✗")
      missing += 1
    print(f"{mark} {d.name:<{width}}  {s('dim', d.why)}")
    if not ok:
      cmd = commands.get(d.add.symbol)
      if cmd is None:
        cmd = commands[d.add.symbol] = d.add.factory()
      d.add.apply(cmd)

  if commands:
    print()
    for cmd in commands.values():
      print(s("bold", f"# {getattr(cmd, 'header', type(cmd).__name__)}"))
      print(cmd)
  return min(missing, 255)


if __name__ == "__main__":
  sys.exit(run(DEPENDENCIES))
