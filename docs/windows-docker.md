# Start Lecture-to-Life with Docker Desktop on Windows 11

Docker Desktop runs the database, queue, API and worker in separate Linux containers. The website runs in a PowerShell window. This walkthrough uses a separate project named `ltl-demo`, a separate database, separate uploads and alternate ports. It needs no cloud AI key. Use only the [sample course](../examples/water-cycle/) in this local demo.

## 1. Check the computer before installing

Press **Ctrl + Shift + Esc**, select **Performance → CPU** and find **Virtualization**. If it says **Enabled**, skip to step 2. If disabled, save your work and have your device encryption recovery key available in case Windows asks for it after a firmware change.

1. Open **Settings → System → Recovery → Advanced startup → Restart now**.
2. Choose **Troubleshoot → Advanced options → UEFI Firmware Settings → Restart**.
3. Look under Configuration, Advanced or Security for **Intel Virtualization Technology** (sometimes **VT-x**) or **SVM Mode** on AMD. Change only that setting to **Enabled**, then select **Save and Exit**. Leave boot order, Secure Boot and TPM alone. If the option is missing or locked, exit without saving and consult the manufacturer or administrator.
4. Check Task Manager again after Windows starts. See [Microsoft's illustrated virtualization guide](https://support.microsoft.com/en-gb/windows/experience/enable-virtualization-on-windows?nochrome=true).

## 2. Prepare Windows Subsystem for Linux (WSL)

Right-click Start → **Terminal (Admin)** → Yes. Use a PowerShell tab. Run each line separately. Skip the first command if WSL 2 is already working. If Windows asks for a reboot, restart and reopen the terminal before continuing.

```powershell
wsl.exe --install --no-distribution
wsl.exe --update
wsl.exe --version
wsl.exe --status
```

If Windows still reports missing virtual machine support, open **Turn Windows features on or off**, check **Virtual Machine Platform** and **Windows Subsystem for Linux**, click OK and restart. Check again. See [Microsoft's WSL instructions](https://learn.microsoft.com/en-us/windows/wsl/install). This demo does not require opening an Ubuntu terminal.

## 3. Install Docker Desktop once

Download **Docker Desktop for Windows x86_64** for an Intel or AMD PC from the [official Windows installer page](https://docs.docker.com/desktop/setup/install/windows-install/). Run the installer and use the WSL 2 engine with Linux containers. Follow any sign-out or restart prompt. Launch Docker Desktop from Start, review its terms and wait until the engine is running. Close the administrator window. Open a new ordinary PowerShell window and run each command.

```powershell
docker version
docker compose version
docker info --format '{{.OSType}}'
docker run --rm hello-world
node --version
npm.cmd --version
```

Expect client and server sections, a Compose version, `linux` and the hello-world message. If the server is missing, launch Desktop and wait. If the engine says `windows`, switch to Linux containers from Docker Desktop's tray menu. If Node is missing, install [Node.js](https://nodejs.org/) and open a fresh terminal. The CI browser check uses Node 22.

## 4. Start the demo

**Quick start for this laptop.** Open ordinary PowerShell and run each line. The project already has frontend dependencies on this computer. On a fresh checkout, if the check asks you to install them, run `npm.cmd --prefix frontend ci` before starting.

```powershell
Set-Location C:\project\lecture-to-life
node scripts/demo.cjs check
node scripts/demo.cjs start
```

When Next.js says **Ready**, leave that terminal running and open [Register](http://localhost:3000/register). Use a fictional account and a new test password. Follow the [sample course](../examples/water-cycle/README.md). In a second terminal at the project root, run `node scripts/demo.cjs status` to see the four Docker services. Each should show **healthy**. The worker check sends a ping addressed to that worker through Redis.

Press Ctrl+C in the website terminal to stop the website, then run `node scripts/demo.cjs stop` in the same folder. The launcher keeps the demo database and uploaded files. To resume, open Docker Desktop and run `node scripts/demo.cjs start` once.

### Reading handwritten PDFs

The demo can use a vision model on this computer. For the first setup, install [Ollama](https://ollama.com/download/windows), open it and run the following command in PowerShell. The [instruction model](https://ollama.com/library/qwen3-vl:4b-instruct) takes about 3.3 GB to download. The exact tag matters.

```powershell
ollama pull qwen3-vl:4b-instruct
```

Leave Ollama running. The demo worker contacts it through Docker Desktop on port 11434. It sends a rendered image for a scanned page or text for a digital page to the local model. Keep Ollama on your own machine. There is no need to open an inbound firewall port. The demo has no Gemini key. Outside the demo, set `LOCAL_PDF_VISION=true` for both the API and worker to enable this reader. Direct Python runs use loopback. Compose uses `host.docker.internal`. Existing cloud settings and the account's local-only preference still apply to Gemini.

Choose Summary when uploading the PDF. The first page may take longer while the model loads. You can keep studying while the worker reads the pages. Open **Page summaries** and check the indicated pages against the original, especially handwriting, mathematical notation and diagrams. If the local model is unavailable, the demo can still use selectable text and high-confidence printed OCR. Blank or unreliable pages have a notice. If no pages are readable, try a clearer scan or provide a transcript.

For an earlier upload with bad text, choose **Reprocess** on the lecture, compare the draft, then publish the corrected summary. **Regenerate** uses the saved text and does not reread the PDF. Reprocessing preserves existing notebooks, quizzes and card reviews. Select new study items in the draft if you want updated copies.

### Manual commands if you want to see each step

Stop any frontend using port 3000 with Ctrl+C in its terminal. Change the first path below if you cloned elsewhere. These environment changes apply only to the current terminal. The demo file replaces the project's default Compose environment file. The commands also clear cloud and mail settings inherited from Windows in this window.

```powershell
Set-Location C:\project\lecture-to-life
$env:GEMINI_API_KEY = ''
$env:SMTP_HOST = ''
$env:CELERY_ENABLED = 'true'
docker compose --env-file examples/water-cycle/demo.env -p ltl-demo config --quiet
docker compose --env-file examples/water-cycle/demo.env -p ltl-demo up -d --build --wait --wait-timeout 240
docker compose --env-file examples/water-cycle/demo.env -p ltl-demo ps
Invoke-RestMethod http://localhost:18000/health
```

The first build downloads packages and may take several minutes. Expect db, redis, backend and worker to become healthy. If the worker fails its check, inspect the recent log.

```powershell
docker compose --env-file examples/water-cycle/demo.env -p ltl-demo logs --tail 50 worker
```

In the same terminal install frontend packages on the first run, then start the site. Keep this window open.

```powershell
Set-Location frontend
npm.cmd ci
$env:NEXT_PUBLIC_API_URL = 'http://localhost:18000'
$env:NEXT_PUBLIC_USE_MOCK_DATA = 'false'
npm.cmd run dev -- --hostname localhost --port 3000
```

Open [the registration page](http://localhost:3000/register). Use a fictional account and a unique test password. Accounts from your usual database will be absent. Follow the [water-cycle exercise](../examples/water-cycle/README.md). If processing stalls, open a second terminal in the project root and repeat the worker logs command. If startup fails, replace `worker` with `backend` to inspect migration errors. Share only redacted error lines. Never send passwords, tokens, private links, recovery keys or environment files.

## 5. Stop and resume

Press Ctrl+C in the website terminal, then run these commands.

```powershell
Set-Location C:\project\lecture-to-life
docker compose --env-file examples/water-cycle/demo.env -p ltl-demo stop
```

To resume later, start Docker Desktop, repeat step 4 and skip `npm.cmd ci` if dependencies have not changed. Stopping keeps the demo database and uploaded files. Avoid volume deletion, factory resets and cleanup commands when troubleshooting. The demo uses local development credentials. Keep its ports private.
