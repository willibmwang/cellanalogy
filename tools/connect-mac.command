#!/usr/bin/python3 -I
"""Local macOS Keychain setup and optional launcher for the trusted API adapter."""

import getpass
import os
from pathlib import Path
import subprocess
import sys
import warnings


ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = {"openai": "OpenAI", "anthropic": "Anthropic (Claude Console)"}
SECURITY = "/usr/bin/security"


def item(provider):
    return ["-a", "OmniGenoBench", "-s", "OmniGenoBench." + provider]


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


def setup():
    if not sys.stdin.isatty():
        sys.exit("Open this file in Terminal to enter keys privately.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    print("OmniGenoBench  •  Save or replace keys in macOS Keychain")
    print("Paste one key at a time. Input is hidden. Return with no key skips that provider.")
    for provider, name in PROVIDERS.items():
        while True:
            value = getpass.getpass(name + " API key > ").strip()
            if not value:
                print(name, "skipped.")
                break
            if (
                not 20 <= len(value) <= 1024
                or not value.isascii() or not value.isprintable() or " " in value
                or not value.startswith("sk-")
                or value.startswith(("sk-admin-", "sk-ant-admin"))
                or value.startswith("sk-ant-") != (provider == "anthropic")
            ):
                print("Check the provider and paste the entire API key, or press Return to skip.")
                continue
            if not save_key(provider, value.encode("ascii")):
                sys.exit("Could not verify the saved key. Check macOS Keychain access and retry.")
            print(name, "saved and checked locally.")
            break
    print("Finished. No provider contacted. Account access has not been tested.")


def launch(provider, args):
    key = read_key(provider)
    if not key:
        sys.exit("No readable Keychain entry. Run connect-mac.command first.")
    env = os.environ.copy()
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        env.pop(name, None)
    env[provider.upper() + "_API_KEY"] = key.decode("ascii")
    python = str(ROOT / ".venv/bin/python")
    adapter = str(ROOT / "evaluation/gateway/adapter.py")
    os.execve(python, [python, "-I", adapter, *args, "--provider", provider], env)


def main(args):
    if sys.platform != "darwin":
        sys.exit("This helper requires macOS Keychain.")
    if not args:
        setup()
    elif args == ["status"]:
        for provider, name in PROVIDERS.items():
            result = subprocess.run(
                [SECURITY, "find-generic-password", *item(provider)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            print(name, "entry found" if result.returncode == 0 else "missing or inaccessible")
    elif len(args) >= 2 and args[0] == "adapter" and args[1] in PROVIDERS:
        launch(args[1], args[2:])
    else:
        sys.exit("Usage: connect-mac.command [status | adapter {openai,anthropic} ADAPTER_OPTIONS]")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning, OSError, ValueError):
        sys.exit("Stopped. Check your terminal, Keychain access and project setup.")
