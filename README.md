 ![demo](.github/assets/image.png)    

# 🚀 Kepler CLI

A custom CLI tool to generate professional monthly work reports from your Git activity using AI.

---
## 📌 Description

Kepler CLI is a command-line tool designed to:

- Navigate your local file system safely
- Detect and work with Git repositories
- Extract commit history
- Transform commits into structured data (JSON) using AI
- Generate monthly reports in Word (`.docx`)
- Use AI to enhance and summarize development activity

---

## ⚙️ Features

### ✅ Implemented

- Interactive CLI interface
- Custom command system
- Safe terminal command execution
- Directory navigation (`cd`, `ls`, `pwd`, etc.)
- Permission control for system access
- Git commit extraction
- AI integration for commit analysis and summarizing
- **Monthly report generation in Word (`.docx`)**

### 🚧 In Progress

- Smart filtering of commits

---

## 🛠️ Environment Setup

The recommended way to set the report header is with `kepler config` (saved in `~/.kepler/config.json`, works from any folder):

```bash
kepler config --company "Your Company" --employee "Your Name"
```

If no company is configured, `kepler generate` asks for it once and saves it. You can also override it for a single report with `kepler generate --company "Other Company"`.

Alternatively, you can use environment variables in a `.env` file, either in the folder where you run Kepler or globally in `~/.kepler/.env`:

```env
# Google Gemini API Key (Required)
GEMINI_API_KEY=your_api_key_here

# AI Model Configuration (Optional, defaults to gemini-2.5-flash)
GEMINI_MODEL=gemini-2.5-flash

# Report Information (Optional)
COMPANY_NAME=Your Company
PROJECT_NAME=Project Name
EMPLOYEE_NAME=Your Name
```

---

## 📝 Configuration & Prompts

### ⚙️ System Config
The project uses a structured configuration system located in `config/`. It handles API authentication, model selection, and report settings. Environment variables are supported for development, and persistent configuration support is available through `config_impl.py`.

### 🧠 AI Prompts
The core logic for report generation relies on Markdown templates.
- **Custom Prompt:** If present, the CLI reads `~/.kepler/generate_summary.md` (recommended, survives updates) or `prompts/generate_summary.md`.
- **Fallback Template:** If that file does not exist, Kepler uses `prompts/generate_summary.example.md`.
- **Customization:** Create your own `prompts/generate_summary.md` following the structure of the example file.
- **Variables:** The prompt template supports placeholders like `{commits_data}`, `{period_month}`, `{company_name}`, `{employee_name}`, and `{project_name}`.

---

## 🖥️ CLI Commands

| Command  | Description                  |
| -------- | ---------------------------- |
| generate | Generate report from commits |
| send     | Email a report (To, CC, BCC) |
| config   | Show current configuration   |
| version  | Show CLI version             |
| help     | Show help menu               |
| uninstall | Remove local configuration and uninstall package |

---

## 📂 Project Structure

```
cli-kepler/
├── cli/                # CLI logic and interface
│   ├── app_info.py     # Version and app metadata
│   ├── commands.py     # Command definitions
│   ├── entrypoint.py   # Main CLI execution flow
│   └── welcome.py      # Welcome messages and UI
├── config/             # Configuration management
│   ├── config.py       # Config interfaces
│   ├── config_impl.py  # Implementation of persistent config
│   └── prompt_config.py # AI prompt loading logic
├── prompts/            # AI Prompt templates
│   ├── generate_summary.example.md
│   └── generate_summary.md (optional, user-defined)
├── service/            # Core business logic
│   ├── ai_service.py   # Gemini AI integration
│   └── word_service.py # Word report (.docx) generation
├── utils/              # Helper functions
│   ├── date_util.py
│   ├── git_util.py
│   └── write_markdown.py
├── main.py             # Entry point script
├── pyproject.toml      # Project dependencies and packaging
└── README.md
```

---

## 🧠 How It Works

1. User navigates to a project directory.
2. CLI detects Git repository.
3. Extracts commit history from the specified period.
4. Processes commits and sends them to Gemini AI using the template in `prompts/generate_summary.md`.
5. AI generates a structured summary (JSON).
6. CLI converts the data into a professional Word report (`.docx`) using the `word_service`.

---

## ⚡ Installation Guide (End User)

If you are not a developer and just want to use Kepler to generate reports, follow these steps:

### 1. Prerequisites
- **Python 3.10 or newer:** https://www.python.org/downloads/. IMPORTANT: On Windows, check "Add Python to PATH" during installation.
- **Git:** https://git-scm.com/downloads. Required for Kepler to read your commits.

### 2. Install Kepler
Open a terminal (PowerShell or CMD on Windows) and run:

```bash
pip install git+https://github.com/Froggap/kepler-cli.git
```

### 3. Initial Configuration (Required)
Kepler needs a Google Gemini API key to use the AI features:

1. Obtain an API Key from Google AI Studio: https://aistudio.google.com/app/apikey.
2. In your terminal run:
    ```bash
    kepler config --set-key
    ```
3. Paste your key when prompted (input is hidden for security).

### 4. Update
To update Kepler without losing your configuration, run:
```bash
kepler update
```

Kepler compares the installed commit with the latest commit published on GitHub (not just the version number), shows both dates and asks before installing. On Windows, Kepler closes and the update continues in a new window that stays open with the result (also logged to `~/.kepler/update.log`); close any other Kepler window first.

- `kepler update --check`: only check, without installing.
- `kepler update --force`: reinstall the latest version even if you already have it.
- If Kepler is installed in development mode (`pip install -e .`), `update` warns you instead of overwriting it: use `git pull` in that folder.

---

## 🛠️ Troubleshooting & Important Notes

### 1. "kepler" is not recognized as an internal command
If the `kepler` command is not found after installation, the Python Scripts folder might not be in your system PATH.
- **Solution:** Locate where Python installed scripts (usually `C:\Users\YOUR_USER\AppData\Roaming\Python\Python3x\Scripts`) and add that folder to your PATH environment variable.

### 2. Conflicts with OneDrive and synced folders
If you work inside OneDrive, Dropbox, or Google Drive folders:
- **File locking:** These services can lock the `.docx` file while syncing, causing Kepler to fail saving the report.
- **Long paths:** OneDrive can create very long paths that exceed Windows path limits (260 characters).
- **Recommendation:** Run Kepler on projects located in local paths such as `C:\Projects\my-repo`.

### 3. Secure Storage Error (Keyring)
Kepler stores your API key in the Windows Credential Manager so you don't need to re-enter it each time.
- If you get an error related to `keyring` or backend issues, ensure you have the proper permissions or set the key directly in a local `.env` file in the folder where you run the command:
    ```env
    GEMINI_API_KEY=your_key_here
    ```

### 4. Running Inside Git Repositories
Kepler must be executed inside a Git repository. If the current folder does not contain a `.git` folder, the `generate` command will fail because there is no commit history to analyze.

---

## 🛠️ For Developers (Local Installation)
If you want to contribute or customize the behavior:

```bash
git clone https://github.com/Froggap/kepler-cli.git
cd kepler-cli
python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -e .
```

---

## ▶️ Usage

```bash
kepler
```

Then use commands like:

```bash
cd your-project
generate
```

In the interactive menu, use ↑/↓ to browse your command history (it is kept between sessions in `~/.kepler/history`). Type the start of a command and press ↑ to only see matching entries, and press → to accept the grey suggestion.

The permission to run system commands (`dir`, `cd`, `tree`...) is asked only once and saved in `~/.kepler/config.json`. To revoke it, run `kepler config --reset-permissions`.

You can also run configuration directly:

```bash
kepler config --set-key
kepler config --company "Your Company" --employee "Your Name"
kepler config --output-path C:\Users\YourUser\Documents\Reports
```

Header priority: `generate` options (`--company`, `--employee`, `--project`) > `kepler config` > `.env` > defaults. The project name defaults to the Git repository name.

### 📧 Sending reports by email

1. Set up the sender account once (address, display name and password; the server is detected for Gmail and Outlook/Office 365, or you can enter your own):

    ```bash
    kepler config --email-setup
    ```

    The password is stored in the system's secure storage and the connection is verified without sending any email. **Gmail** requires an [App Password](https://myaccount.google.com/apppasswords) (2-Step Verification must be enabled).

2. Send the latest generated report:

    ```bash
    kepler send --to boss@company.com --cc team@company.com --bcc me@company.com
    ```

    - `--to`, `--cc`, `--bcc` (alias `--cco`) accept several addresses separated by commas or repeating the option. BCC recipients are never visible to the others.
    - Without `--to`, Kepler asks for To, CC and BCC.
    - If there are several reports, Kepler lists them (period and date) so you can pick one by number; it defaults to the last one you generated. Use `--file` to pass a specific one.
    - The chosen report is always attached. To add other documents, such as an invoice/receipt, use `--attach` (repeatable) or, in interactive mode, drag the file into the terminal when Kepler asks.
    - `--subject` and `--message` replace the template's subject and text, and `--yes` skips the confirmation.

3. **Email template.** The default template (in Spanish) is `prompts/email_template.example.md`. `{greeting}` adapts to the time of day and the month/year come from the attached report. Run `kepler config --email-template` to create and open your own copy at `~/.kepler/email_template.md` (kept across updates); the available variables are documented inside the file.

After `kepler generate`, Kepler also offers to send the new report right away. Use `kepler config --email-clear` to remove the sender account.

Generated artifacts:

```bash
commits.json
report_<month>_<year>.docx
```

Current additions related to report generation:

- `config/config_impl.py`
- `service/word_service.py`

---

## 🔧 Uninstall
If you want to remove local configuration and uninstall the package, you have two options:

1. Use the interactive command inside the CLI:

```bash
kepler uninstall
```

This command offers options to remove the stored API key, the commits cache (`~/.kepler/commits.json`), generated reports and, optionally, run `pip uninstall kepler-cli`.

2. Manual uninstall:

```bash
pip uninstall kepler-cli
# and, if you want to clear local configuration:
rm -rf ~/.kepler
```

Be careful deleting `~/.kepler` as it contains persistent settings and the commits cache.

## 📌 Notes

- The CLI only executes **safe read-only commands**
- No source files are modified
- Works best inside a Git repository

---

## 🔮 Future Plans

- Multi-language support
- Better terminal UX (autocomplete, history)
- Switch AI models
- Generate and send reports by email

---

## 👨‍💻 Author

Built by Froggap 🚀

---

## 📄 License

MIT License © 2026 Froggap

Free to use, modify and distribute with attribution.
