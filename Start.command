#!/bin/zsh
cd "${0:A:h}" || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
unset PYTHONPATH PYTHONHOME
fail() {
  print "\n$1"
  print "See Troubleshooting in README.md. Press Return to close."
  read -r answer
  exit 1
}
if ! command -v python3.12 >/dev/null || ! python3.12 -c 'import tkinter' 2>/dev/null; then
  open 'https://www.python.org/downloads/release/python-31210/'
  fail "Install Python 3.12 using the macOS universal2 installer on the page just opened. Then double-click Start again."
fi
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install
  fail "Choose Install in the Apple developer tools window. When installation finishes, double-click Start again."
fi
if [[ ! -x .venv/bin/python ]]; then
  print "Setting up the solver in this folder…"
  python3.12 -m venv .venv || fail "Could not create the setup folder. Make sure the ZIP is unzipped and writable."
fi
py="$PWD/.venv/bin/python"
if ! cmp -s requirements.txt .venv/installed.txt || ! "$py" -c 'import continuous_runner' >/dev/null 2>&1; then
  print "Downloading the solver's tools. This may take several minutes. Leave this window open."
  "$py" -m pip install --disable-pip-version-check -r requirements.txt > .venv/install.log 2>&1 || {
    tail -12 .venv/install.log
    fail "Installation failed. Check your internet connection and try again."
  }
  "$py" -c 'import continuous_runner; from client.engine import cxx_engine; cxx_engine._ensure_loaded()' || fail "Could not start the solver. Check Python and Apple's developer tools."
  cp requirements.txt .venv/installed.txt
fi
if [[ "$1" == "--check" ]]; then
  "$py" -c 'import continuous_runner as app; from client.engine import cxx_engine; cxx_engine._ensure_loaded(); root=app.tk.Tk(); root.withdraw(); app.ContinuousRunner(root); root.update(); root.destroy(); print("Setup check passed. No phone input was sent.")'
  exit $?
fi
print "\nConnect just your test iPhone by cable. Unlock it and trust this Mac."
print "Prepare the iPhone for testing? This loads Apple's developer image and may download files."
print "Press Return to prepare it, or type S and press Return to skip if already prepared."
read -r answer || exit 1
if [[ -z "$answer" ]]; then
  "$py" -c 'import asyncio; from phone import discover; asyncio.run(discover())' || fail "Connect exactly one unlocked iPhone using a USB data cable."
  "$py" -m pymobiledevice3 mounter auto-mount || fail "Could not prepare your iPhone. Check Trust, Developer Mode and your internet connection."
fi
print "Open the test game in portrait. Click Start in the solver window when ready."
"$py" continuous_runner.py || fail "The solver closed unexpectedly."
