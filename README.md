# Nova · JARVIS-Local

A Windows desktop assistant you can talk to, ask for a second opinion on your writing, or use to track a goal. Chat uses local Ollama. Nova needs no account, API key or subscription. Voice, planner, document tools and encrypted storage work locally. Once its model is installed, chat can run with Wi-Fi off.

## Install on your Windows 11 Home x64 laptop

1. Extract the complete release ZIP into a regular local folder. Double-click **Nova-Setup-x64.exe**. It installs for the current user. The installer is unsigned. If you prefer to inspect the source first, the same release includes it in the **source** folder.
2. In the setup console, approve the Python and library downloads. The installer uses an isolated virtual environment and validates wheel hashes. If a suitable 64-bit Python 3.13 installation already exists, setup can reuse it.
3. Answer **y** to the Ollama question. Press **Enter** at the model prompt to select **qwen3:1.7b**. The model is about 1.4 GB, plus the separate Ollama engine download and unpacking space. Allow several GB of free space and keep the console open. Quit any other Ollama tray app that owns port 11434. If the dedicated engine already exists from the earlier setup, Nova reuses it.
4. Answer **y** to the speech question for offline English dictation and **Hey Nova**. This adds the 40 MB Vosk small English model. You can rerun **JARVIS-Local → Configure models** in Start later.
5. Open **JARVIS-Local → Nova** from Start. Create and confirm a vault passphrase. Keep it somewhere safe. Select **Files → Choose workspace**. A folder such as a new local **Nova Documents** folder under your home directory works. Place one sample document directly inside it to try a review.
6. To use OCR, follow **setup/DOCUMENT-TOOLS.md**. Word, LibreOffice and Tesseract are optional for ordinary chat, planner and Word editing. Microsoft Word is already available on your laptop for final layout checks.

The first launch can take longer while Ollama loads the model. CPU inference is selected because the Radeon model and dedicated VRAM are unspecified. If Windows slows down, add **qwen3:0.6b** with Configure models, choose it in **Settings → Installed Ollama model**, then click **Apply settings**. The app also recognizes the pinned 4B and 8B tags for larger PCs. [Official model sizes and IDs](https://ollama.com/library/qwen3/tags) · [Local-only Ollama settings](https://docs.ollama.com/faq) · [Vosk models](https://alphacephei.com/vosk/models)

## First things to try

| I want to… | How |
|---|---|
| Chat privately | In Chat, ask “Give me three ways to improve a CS portfolio.” Enter sends, Shift+Enter adds a line, Escape stops generation and speech. Copy reply asks before writing to the clipboard. Double-click a result in History to reopen it. |
| Get a work review | Use Files → Read and discuss, choose a Word document and approve its local excerpt. Ask “Which claim needs better evidence?” or “Rewrite this paragraph in a professional tone.” The source label distinguishes document, web and ordinary local chat. |
| Edit a Word document in conversation | Attach a .docx, then type **make the headings bold** or **add a table of contents**. Nova previews the change and destination. For grammar changes, request a rewritten paragraph, then type **apply the rewrite**. Select the paragraph, edit the draft, use Ctrl+Z or Cancel, and approve the new copy. A changed source must be attached again. |
| Talk to Nova | Click Dictate, hold the push-to-talk button, or press Ctrl+Space. Click **Listen for “Hey Nova”**, say the phrase, pause, then speak. The default shows the transcript for review. Settings can automatically send finished dictation and speak replies with a local voice. Mic starts off every launch. Esc or activating the mic interrupts speech. With hands-free turns enabled, arm the mic once and use headphones. Recognized speech interrupts a spoken reply while the live indicator is visible. |
| Plan through chat | Under Settings enable **new_goal** and **new_task**, then Apply. In a new chat, say “My goal is to finish my portfolio by 15 December 2026. Propose three dated milestones and save the goal.” Check the names and deadlines in the approval. If the small model only describes a plan, Planner → Goal lets you enter it directly. |
| Track progress | Planner displays due or overdue tasks, milestone counts, check-ins and daily streaks. Click a task and Mark complete. Set a daily or Monday check-in in Settings. Focus timer accepts 1–180 minutes. Reminders run while Nova is open. Due dates use your computer's local date. |
| Search the web | Use Web → Search web or Search Wikipedia. Review the query and provider, then type **SEND** to confirm. Results display source URLs. Read URL fetches text from allowed domains. Discuss result locally starts an isolated source conversation. Headlines and weather run only on request. |
| Know when a company mentions hiring | Export the email as an .eml file into the workspace. Enable hiring notifications in Settings. Nova checks up to 60 local email files per scan for common English hiring phrases in the subject. Files → Hiring emails displays matching subjects. There is no Gmail or Outlook inbox login or live mailbox subscription. |
| Manage memory | Enable **remember** for chat proposals, or use Planner → Memory. Only explicitly approved facts become long-term memory. View and delete them in Planner. Conversation history is searchable and can be deleted separately. |
| Convert or export | Files includes Word ↔ PDF, PDF merge/split/compress, OCR, templates, conversation/planner export and backup/restore. Review each output filename. Each saved version is an ordinary file in the workspace. |

## Scope and tradeoffs

- The benefit of the 1.7B model is low memory use, offline operation and no per-message fees. It can miss instructions or give an incorrect review. Larger models need more RAM and can be slower. Use the preview as the authority for what Nova will actually do.
- Document discussion uses bounded excerpts. PDF reading samples up to eight pages. Sheet reading samples up to five sheets, 100 rows and 20 columns each. The model receives a shorter excerpt for its context window. Split a long document or supply the relevant section. PDF-to-Word extracts editable text. Word-to-PDF handles paragraphs, headings and tables. Images, complex layouts, tracked changes and exact pagination need manual review. Replacing a Word paragraph keeps its first run's style. Update a new contents field in Word.
- Local speech recognition uses English and a phrase grammar. Listening must be armed each session and stops after the command or timeout. The ordinary dictation limit is 35 seconds, wake listening 120 seconds. Hands-free interruptions use Vosk speech detection and can pick up speaker echo. Use headphones. Online recognition and saving raw audio are outside this build.
- The planner and file operations work with Ollama offline or stopped. Search providers can rate-limit or block automated queries. Wikipedia is a separate explicit fallback. Web results are references, and model-generated claims still need checking.
- The pinned tools and system helpers are built in. You can extend the registry and its dispatcher in source. Native apps are restricted to Calculator, Notepad and the approved workspace folder in Explorer. Supported files can be opened and read in Nova. Generic launchers and external plugin installers would widen the security boundary.
- All file writes create new versions. Undo before saving means reversing edits in the draft or canceling its preview. Existing originals are preserved. Vault encryption covers personal app data. Plaintext exports, workspace files and the clipboard have their ordinary Windows protections.

## Exact source install, run and test commands

Open PowerShell **in the extracted source folder**. The shortest source install uses the same setup flow as the installer.

```powershell
.\Install.cmd
```

For an existing 64-bit Python 3.13.17+ within the 3.13 series, the equivalent commands are below. Python 3.11+ is the source baseline. The Windows binary dependency lock is specifically for CPython 3.13 x64.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r setup\requirements-bootstrap.txt
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --find-links vendor --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe provision.py
.\.venv\Scripts\python.exe desktop.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

To audit, use a separate environment. It sends package names and versions to an advisory service. These commands also capture build-only dependencies in the scan.

```powershell
py -3.13 -m venv .audit-venv
.\.audit-venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r setup\requirements-audit.txt
.\.audit-venv\Scripts\python.exe -m pip_audit --strict --disable-pip --require-hashes -r requirements-build.txt
```

The supplied EXE is an NSIS bootstrap installer. Building a separate frozen executable on Windows uses PyInstaller. Install the free NSIS compiler, make its **makensis** command available on PATH, then run the following in the source folder. The standalone desktop bundle uses the same separately provisioned Ollama, Vosk and Tesseract assets. PyInstaller requires a Windows build host for a Windows binary. [PyInstaller documentation](https://pyinstaller.org/en/stable/) · [NSIS](https://nsis.sourceforge.io/Main_Page)

```powershell
.\Build-Windows.cmd
```

The frozen installer appears at **packaging/Nova-Desktop-x64.exe**. The recipe for the supplied bootstrap is **packaging/install.nsi**. Rebuild that installer from a clean source tree with **makensis packaging\install.nsi**.

## Where the code lives

| File or directory | In plain English |
|---|---|
| desktop.py, jarvis_local/ui/window.py | Start the desktop app, unlock the vault, build the tabs, handle device controls and apply approved settings. |
| ui/chat.py, ui/common.py, ui/productivity.py, ui/actions.py under jarvis_local | Manage chat turns and history, reusable dialogs, approved actions, planner and document previews. |
| brain/client.py, brain/engine.py | Check the local server, send messages, stream replies and cancel. The Windows engine helper verifies who owns the loopback port. |
| voice/listener.py | Hold short chunks of microphone audio in memory and transcribe them locally. |
| plugins/registry.py, security/permissions.py | Define the tool names and JSON argument schemas, check permission and execute one reviewed request. |
| security/workspace.py | Open only approved files and create new copies without overwriting an existing path. |
| tools/documents.py, tools/formats.py, tools/planner.py, tools/web.py, tools/system.py | Handle the supported file formats, planner records, source fetching and fixed Windows actions. |
| storage/vault.py | Manage the in-memory SQLite database and encrypted snapshots. |
| tests/ | Run repeatable checks for failures as well as successful actions. |
| provision.py, Install.cmd, Configure-models.cmd | Install pinned prerequisites with human consent and let you add a different local model later. |
| setup/doctor.py, setup/scripts/start-ollama.cmd | Diagnose model installation or start the dedicated server manually. |
| requirements*.txt, vendor/, DEPENDENCIES.md | Pin runtime and build wheels. The license inventory covers the direct and transitive dependencies. |
| docs/SECURITY.md, docs/CHECKS.md | Explain the data flow, threat model, verification results, troubleshooting and first-run checklist. |
| Build-Windows.cmd, packaging/ | Build the optional PyInstaller desktop and the NSIS installers. |

To remove Nova, first disable **Open Nova at Windows sign-in** in Settings, then close the app. Remove its Start menu shortcuts and the installed Programs/JarvisLocalNova application folder. Personal data, workspace documents and the encrypted vault are separate. Keep any files and backups you need.
