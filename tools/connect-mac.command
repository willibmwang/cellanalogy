#!/usr/bin/python3 -I
"""Local macOS Keychain setup and optional launcher for the trusted API adapter."""

import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import warnings


ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = {
    "openai": ("OpenAI", "OPENAI_API_KEY"),
    "anthropic": ("Anthropic (Claude Console)", "ANTHROPIC_API_KEY"),
    "google": ("Google (Gemini Developer API)", "GEMINI_API_KEY"),
}
SECURITY = "/usr/bin/security"
# The original pilot remains read-only. The paired launcher checks its own stage approval.
BATCH_COMMANDS = {
    "batch": ("batch_pilot", ("status", "collect")),
    "paired-batch": ("paired_batch", ("submit", "status", "collect")),
}


def item(provider):
    return ["-a", "CellAnalogy", "-s", "CellAnalogy." + provider]


def read_key(provider):
    result = subprocess.run(
        [SECURITY, "find-generic-password", *item(provider), "-w"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    return result.stdout.rstrip(b"\r\n") if result.returncode == 0 else b""


def save_key(provider, key):
    # The interactive command stream avoids secrets in argv. Hex keeps input
    # out of the command syntax and avoids the system getpass length limit.
    command = " ".join(["add-generic-password", *item(provider), "-U", "-X", key.hex()])
    result = subprocess.run(
        [SECURITY, "-i"], input=(command + "\n").encode("ascii"),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0 and read_key(provider) == key


def matches_provider(provider, value):
    """Guard against sending a credential to the wrong service. Authentication is separate."""
    if not 20 <= len(value) <= 1024 or not value.isascii() or not value.isprintable() or " " in value:
        return False
    if provider == "google":
        return re.fullmatch(r"AIza[A-Za-z0-9_-]{35}|AQ\.[A-Za-z0-9_-]{40,}", value) is not None
    return (
        provider in ("openai", "anthropic")
        and value.startswith("sk-")
        and not value.startswith(("sk-admin-", "sk-ant-admin"))
        and value.startswith("sk-ant-") == (provider == "anthropic")
    )


def setup():
    if not sys.stdin.isatty():
        sys.exit("Open this file in Terminal to enter keys privately.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    print("CellAnalogy  •  Save or replace keys in macOS Keychain")
    print("Paste one key at a time. Input is hidden. Return with no key skips that provider.")
    for provider, (name, _) in PROVIDERS.items():
        while True:
            value = getpass.getpass(name + " API key > ").strip()
            if not value:
                print(name, "skipped.")
                break
            if not matches_provider(provider, value):
                print("Check the provider and paste the entire API key, or press Return to skip.")
                continue
            if not save_key(provider, value.encode("ascii")):
                sys.exit("Could not verify the saved key. Check macOS Keychain access and retry.")
            print(name, "saved and checked locally.")
            break
    print("Finished. No provider contacted. Account access has not been tested.")


def launch(provider, args, *, batch=None):
    if batch is not None:
        module, actions = BATCH_COMMANDS[batch]
        if (provider not in ("openai", "anthropic") or len(args) != 2
                or args[0] not in actions or not args[1] or args[1].startswith("-")):
            sys.exit("Expected a supported provider, batch action and stage directory.")
    key = read_key(provider)
    if not key:
        sys.exit("No readable Keychain entry. Run connect-mac.command first.")
    value = key.decode("ascii")
    if not matches_provider(provider, value):
        sys.exit("The stored key does not match this provider. Run connect-mac.command again.")
    env = os.environ.copy()
    env.pop("GOOGLE_API_KEY", None)
    for _, name in PROVIDERS.values():
        env.pop(name, None)
    env[PROVIDERS[provider][1]] = value
    python = str(ROOT / ".venv/bin/python")
    if batch is not None:
        entry = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
                 f"from evaluation.gateway.{module} import main; main()")
        os.execve(python, [python, "-I", "-c", entry, str(ROOT), args[0],
                           str(Path(args[1]).resolve()), "--provider", provider, "--live"], env)
        return
    adapter = str(ROOT / "evaluation/gateway/adapter.py")
    os.execve(python, [python, "-I", adapter, *args, "--provider", provider], env)


def main(args):
    if sys.platform != "darwin":
        sys.exit("This helper requires macOS Keychain.")
    if not args:
        setup()
    elif args == ["status"]:
        for provider, (name, _) in PROVIDERS.items():
            result = subprocess.run(
                [SECURITY, "find-generic-password", *item(provider)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            print(name, "entry found" if result.returncode == 0 else "missing or inaccessible")
    elif len(args) >= 2 and args[0] == "adapter" and args[1] in PROVIDERS:
        launch(args[1], args[2:])
    elif len(args) == 4 and args[0] in BATCH_COMMANDS:
        launch(args[1], args[2:], batch=args[0])
    else:
        sys.exit("Usage: connect-mac.command [status | adapter PROVIDER ADAPTER_OPTIONS | "
                 "batch {openai,anthropic} {status,collect} FOLDER | "
                 "paired-batch {openai,anthropic} {submit,status,collect} FOLDER]")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning, OSError, ValueError):
        sys.exit("Stopped. Check your terminal, Keychain access and project setup.")
