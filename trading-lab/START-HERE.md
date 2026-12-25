# Pick up the Trading Analyzer project

Open this project from **trading-lab/TradingAnalyzer.code-workspace** or open the recovered Git root in VS Code. The workspace points to the parent repository. No second clone is required.

## First session

Open Codex in VS Code and sign in using ChatGPT if asked. Choose a local session for this checkout. If the panel is hidden, open the Command Palette with Shift+Command+P and choose **Codex: Open Codex Sidebar**. Start a new conversation after the project instructions are in place.

Use this first message.

> Read the repository instructions and trading-lab/PROJECT_CONTEXT.md. Check git status and run python3 -B trading-lab/doctor.py --test. Summarize the last EURUSD comparison and confirm what remains unverified. Look for existing EURUSDSkipped107 exports without printing any account details. If available, validate them. Otherwise explain the single next MT5 step. Preserve my work and keep both demo EAs unchanged.

AGENTS.md in the Git root carries the handoff. Existing instructions and Git deletions are preserved. If your root instructions already existed, compare them with trading-lab/PROJECT_CONTEXT.md and ask Codex to merge the nonconflicting parts for you. A local AGENTS.override.md can take precedence. PROJECT_CONTEXT.md is a snapshot of the initial handoff. Prefer verified current results and any later project updates.

## Terminal commands

Run one line at a time in the VS Code terminal. The default working directory is the project root.

```bash
cd "$HOME/Desktop/trading-analyzer-recovered"
python3 -B trading-lab/doctor.py --test
```

The setup already runs these offline checks. The tests need Python 3.9 or later and a recent Node.js. Node 22.23 was previously used on this Mac. No pnpm or database service is required for the dashboard tests. The version check for pnpm can report a shim without invoking it.

Open the optional dashboard with its local monitor.

```bash
python3 -B trading-lab/monitor.py
```

The loopback server uses an available port. Control+C stops it. The Demo monitor tab reads the matching local MT5 logs and the local API on port 3001. The research page also works offline by opening trading-lab/TradingAnalyzer.html directly. Existing demo EAs keep their own settings.

To install the optional model environment and run all model checks, use the following command. This step needs package downloads unless the dependencies are cached.

```bash
python3 -B trading-lab/ml_env.py --install
```

The helper uses Python 3.12 with venv, or Conda if Python 3.12 is unavailable. It installs the pinned packages into ~/.venvs/trading-analyzer-312. It does not change the base Python environment. If the Python extension is installed, select ~/.venvs/trading-analyzer-312/bin/python using **Python: Select Interpreter** for ML work. For later verification without installation, run the next command.

```bash
python3 -B trading-lab/ml_env.py --test
```

Use VS Code **Terminal → Run Task** for offline checks, opening the monitor, rebuilding the local dashboard, or verifying ML after environment setup. These tasks live in the included .code-workspace file. No task runs automatically when opening the workspace.

## Where to continue

1. The research files are in trading-lab/EURUSD_recall. Current results are in results/followthrough.json and the detailed scores in results/followthrough.csv. The main study is frozen.
2. Verify the missing EURUSD cases using the procedure in trading-lab/README.md. A new MT5 export is needed only if this has not been done yet. Do not run the old 46-case script for the 107 skipped cases.
3. Keep new, private data inside trading-lab/private/ or a separate non-repository folder. This starter ignores local captures, bundled data, generated HTML and readers containing broker history in trading-lab. Standalone copies of the project need separate access to the frozen data. Review every change before staging.
4. Treat the original Git repository as the canonical backend. Its working copy may be newer than this handoff. No backend installs, migrations, changes to trading accounts, git add, commits or pushes are performed by setup.

## Reopen or troubleshoot

On macOS you can reopen the workspace through Terminal.

```bash
open -a "Visual Studio Code" "$HOME/Desktop/trading-analyzer-recovered/trading-lab/TradingAnalyzer.code-workspace"
```

If the extension is missing, search the VS Code Extensions panel for **@id:openai.chatgpt** and confirm the publisher is OpenAI. If the project is elsewhere, run the original setup with --repo "/path/to/project". The --check option verifies the bundle and project without making changes. The --skip-editor option places the files without running the extension installer or opening VS Code. Setup preserves existing files. If a previous trading-lab folder differs, review it in place before merging.

The local project includes a copy of the December research snapshot. Shortened file paths and dates in the research reports refer to that snapshot. The project does not import a full ChatGPT transcript, contact a broker for history automatically, or make any trading decision for your account.
