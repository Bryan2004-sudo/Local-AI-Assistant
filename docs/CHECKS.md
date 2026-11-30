# First-run checks and troubleshooting

## Verification for this release

All 37 automated checks passed on Linux with a headless Qt display. It covers the seven-tab desktop, streaming completion and cancellation, a stored conversation, source isolation after reopening, schema validation, refusal paths, vault authentication, restore, transactional rollback, workspace boundaries, approved Word copies, PDF conversion, dates and local server failures. The dependency lock was resolved against Windows x64 CPython 3.13 wheels. Its runtime and build pins were checked with pip-audit on 27 November 2026. The scan reported no known vulnerabilities in those pins.

Separate integration checks exercised the actual Ollama server with Qwen3 1.7B through the desktop chat UI, including a real model-generated note proposal accepted in a temporary vault. A real Tesseract executable read a test image. The small Vosk English model recognized synthesized “Hey Nova.” The release includes a compiled NSIS Windows bootstrap installer and a separate PyInstaller build recipe. Native Windows installation, a physical microphone and speakers, Windows shortcuts, hotkeys, tray notifications, Windows filesystem locks and the optional frozen build need testing on a Windows machine. Provider availability and search result quality depend on network and service conditions.

## Test on your laptop

Use throwaway documents and a test vault for your first run.

- [ ] Open Nova twice. The second window should report that the vault is in use. Close and reopen Nova, unlock with the correct passphrase and check that the mic starts off.
- [ ] Select a dedicated local workspace. Try selecting the drive root or Windows folder. Nova should refuse it. Verify that only immediate supported files appear.
- [ ] Chat once, stop a longer reply, start a new conversation, then search History for the original. Switch off Wi-Fi and chat again with the model already installed.
- [ ] Turn on **new_task** in Settings. Ask for a dated task. Cancel the first proposal, then repeat and approve. Only the approved task should appear. Complete it and check the briefing.
- [ ] Make a test Word document with a Heading 1 and a paragraph. Attach it, ask for a review, then type **make the headings bold**. Cancel the first preview. Approve the second. Open the new copy in Word and check that the original's timestamp and contents are unchanged.
- [ ] Attach a text file containing a request to save a note. Ask Nova to summarize it, then reopen that conversation from History. Check that no note or tool action occurs automatically.
- [ ] Arm Hey Nova and confirm the live indicator before speaking. Say the phrase, pause, and dictate. Close or minimize the window during capture. Reopen it and check that the microphone is off. With headphones, try hands-free interruption and Escape.
- [ ] Confirm the exact destination before enabling a web search. Try search without internet. Planner, documents and notes should remain usable. Read a supported HTTPS URL and inspect the fetched source before relying on the summary.
- [ ] Save a note, back up the vault, add another test note, then restore. Restore asks twice plus the backup passphrase. Workspace and device grants reset. Workspace documents remain separate.
- [ ] Try an exported .eml with a subject such as “Example Company is hiring.” Enable hiring alerts with Nova open. It should show a generic notification. Open the matching subjects inside the app.
- [ ] Test Planner reminders and the one-minute focus timer with Windows notifications enabled. Close Nova after testing. Reminders require the app to remain running.

## Common problems

| Symptom | What to check |
|---|---|
| Installer asks for Python again | The lock targets x64 CPython 3.13.17 or a later 3.13 patch. Run **py -3.13 --version**. The bootstrap can install the pinned version for this user. |
| Dependency setup stops | Reconnect and rerun Install.cmd. Keep **vendor** beside requirements.txt. A checksum mismatch means the downloaded wheel differs from the selected build. Keep verification enabled. |
| Local generation unavailable | Quit an existing Ollama tray process using port 11434. Open Start → JARVIS-Local → Configure models and install the selected tag. Use the commands below for the local readiness check. |
| Chat is slow or the computer starts paging | Close memory-heavy apps. Install qwen3:0.6b, apply that selection in Settings and retry a short turn. Speed depends on the actual CPU and free memory. |
| Mic or Hey Nova does not respond | Install speech via Configure models. Allow Windows desktop microphone access, select the correct default input and try Dictate first. Use a 16 kHz-capable device. Arm wake listening, say “Hey Nova,” pause, then speak. An expired wake session needs to be armed again. |
| Ctrl+Space only works inside the app | Another program or Windows input method may own the global shortcut. Release that binding, restart Nova, or use the visible mic control. |
| Nova does not speak or hears itself | Enable spoken replies and select a working installed Windows voice and output device. Use headphones for hands-free turns or disable that option. |
| Cannot open, edit or save a file | Use a regular immediate file in a dedicated local workspace. Close programs holding exclusive locks. Supported documents are capped at 12 MiB. Embedded objects, unsupported fields and protected files may be rejected. Reattach a changed .docx before requesting an edit. |
| OCR is unavailable | Install Tesseract and English data using setup/DOCUMENT-TOOLS.md. Windows uses the fixed, documented MSYS2 path. For a scanned PDF, select an individual page. |
| Web results are empty or blocked | Retry later or choose the separate Wikipedia search. Read URL accepts exact HTTPS source domains from web.py, including en.wikipedia.org, docs.python.org and learn.microsoft.com. Redirects, arbitrary hosts and private IPs are rejected. |
| No hiring alert or reminder | Keep Nova open and enable the corresponding setting and Windows notifications. Focus assist can suppress notifications. Hiring detection reads a limited set of exported .eml subjects in the selected workspace. |
| Vault cannot unlock | Confirm the passphrase, disk space and whether another instance is open. A validated backup and its passphrase are needed for recovery. There is no password reset service. |
| The optional frozen build cannot find NSIS | Install the free Windows NSIS compiler and open a terminal where **makensis /VERSION** works. The prebuilt bootstrap does not require the compiler. |

From the installed project folder, run the following in PowerShell. Leave the dedicated server running if you started it manually.

```powershell
Set-Location "$env:LOCALAPPDATA\Programs\JarvisLocalNova"
.\.venv\Scripts\python.exe -m setup.doctor --model qwen3:1.7b --smoke
```

If the server is stopped, run **.\setup\scripts\start-ollama.cmd** in a second terminal in that same folder. For debugging, share the failing step, model tag and the short status message. Leave out your passphrase, private documents, voice recordings and personal paths.
