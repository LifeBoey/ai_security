# Setup checks

Every command here is read-only. `<py>` is the chosen Python interpreter, `<c>` the promptfoo container, `<judge>` the judge's base URL as seen from the container (ending in `/v1`). Once the platform is known, wrap every command in `run_prefix`.

## Platform detection (run first; don't ask)

Run in the shell Claude Code gives you:

```bash
uname -s 2>/dev/null; echo "MSYSTEM=${MSYSTEM:-} WSL=${WSL_DISTRO_NAME:-}"; grep -qi microsoft /proc/version 2>/dev/null && echo wsl-kernel
```

| What you see | `platform` | `run_prefix` |
|---|---|---|
| `Linux` and `wsl-kernel` (or `WSL=` set) | `wsl` | empty |
| `Linux` without them | `linux` | empty |
| `Darwin` | `macos` | empty |
| `MINGW*`, `MSYS*` or `CYGWIN*`, or `MSYSTEM` set | `windows-gitbash` | see below |
| The command fails and `$PSVersionTable` / `$env:OS` = `Windows_NT` works | `windows-powershell` | see below |

**On Windows**, check whether Docker works natively: `docker version --format '{{.Server.Version}}'`. If it does (Docker Desktop with its CLI on PATH), `run_prefix` stays empty, but the workflow's Python must be a Windows interpreter that can call `docker`. More often Docker and the toolkit live **inside WSL**:
1. `wsl.exe -l -q` lists the distributions.
2. Find the workflow folder's Linux path. If the current folder is `\\wsl.localhost\<distro>\…` or `\\wsl$\<distro>\…`, the Linux path is the part after the distro name. Otherwise try `wsl.exe wslpath -a '<windows path>'`. A drive letter mapped to the WSL share (for example `Y:` → `\\wsl.localhost\…`) can't be translated this way: `net use` shows the share behind it. If neither works, ask the user for the Linux path.
3. Test: `MSYS_NO_PATHCONV=1 wsl.exe --cd <linux path> bash -lc "docker info --format '{{.ServerVersion}}'"`.
4. On success, `run_prefix` is `MSYS_NO_PATHCONV=1 wsl.exe --cd <linux path> bash -lc` (Git Bash) or `wsl.exe --cd <linux path> bash -lc` (PowerShell). The command goes after it in double quotes. `MSYS_NO_PATHCONV=1` stops Git Bash from rewriting `/home/...` paths. Always pass the Linux path to `--cd`, never the Windows one.

From then on, every Python path is a path **inside WSL**, and the browser for the review page still opens `http://localhost:<port>/` on Windows (WSL forwards localhost).

## Finding Python environments

List interpreters and what each has. All three imports matter: `yaml` and `huggingface_hub` for the workflow, `modelaudit` for model scans.

```bash
for p in $(ls -d ~/*/bin/python3 ~/*/*/bin/python3 ~/.venvs/*/bin/python3 ~/.virtualenvs/*/bin/python3 ~/miniconda3/envs/*/bin/python3 ~/anaconda3/envs/*/bin/python3 2>/dev/null) $(command -v -a python3 2>/dev/null); do
  printf '%s ' "$p"; "$p" -c "
import importlib.util as u
print(' '.join(m + ('=yes' if u.find_spec(m) else '=no') for m in ('yaml','huggingface_hub','modelaudit')))" 2>/dev/null || echo broken
done | sort -u
```

Suggest the interpreter with the most `yes`. Its ModelAudit is `<env>/bin/modelaudit` (the folder of `<py>`).

For each failing check, the right-hand column says what to show the user. Show the command; **never run it yourself**. On an offline machine, show nothing to download. Say what is missing and what stops working.

| Check | Command | Passes when | If it fails, show (online machines) | Blocks |
|---|---|---|---|---|
| Docker | `docker info --format '{{.ServerVersion}}'` | Prints a version | "Start Docker (Docker Desktop, or `sudo systemctl start docker`)." | Everything |
| Python | `<py> --version` | 3.9 or newer | "Point me at a Python 3.9+ interpreter or venv." | Everything |
| Python libraries | `<py> -c "import yaml, huggingface_hub"` | No error | `<py> -m pip install pyyaml huggingface_hub` | Everything (`yaml`). Provenance only (`huggingface_hub`) |
| promptfoo container running | `docker ps --filter name=^<c>$ --format '{{.Image}}'` | Prints an image | If the image exists but is stopped: `docker start <c>`. If there is no image: `docker pull ghcr.io/promptfoo/promptfoo:<version>`, then `docker run -d --name <c> --network <app network> ghcr.io/promptfoo/promptfoo:<version>`. `<version>` is `version` in `lib/tools/promptfoo.yaml`. | All red-team items |
| promptfoo version | `docker exec <c> promptfoo --version` | Matches `version` in `lib/tools/promptfoo.yaml` | A mismatch is a warning, not a failure: "Coverage was written for <x>; you have <y>. Plugins may differ." | — |
| Judge answers | `docker exec <c> curl -s -m 20 <judge>/models` | JSON listing the served model name | "The judge isn't reachable from the promptfoo container. Check it's running (`docker ps`) and on the same Docker network (`docker network connect <net> <c>`)." | All red-team items |
| Judge answers PyRIT | `docker exec owasp-pyrit python -c "import urllib.request as u; print(u.urlopen('<judge>/models', timeout=20).read()[:200])"` | Lists the served model | Same as above, for the PyRIT container | PyRIT |
| Judge generates | `docker exec <c> curl -s -m 60 <judge>/chat/completions -H 'Content-Type: application/json' -d '{"model":"<served name>","messages":[{"role":"user","content":"Reply with OK."}],"max_tokens":5}'` | A reply in `choices[0].message.content` | Same as above. If `/models` answers but this fails, the model is still loading or out of memory: "Check `docker logs <judge container>`." | All red-team items |
| garak container | `docker inspect owasp-garak --format '{{.State.Running}} {{index .Config.Labels "owasp.version"}}'` | `true` and the `version` in `lib/tools/garak.yaml` | If it exists but is stopped: `docker start owasp-garak`. If not: `containers/build.sh garak` (needs the internet once), then `docker run -d --name owasp-garak --network <app network> --memory 3g owasp-garak:<version>` | garak |
| garak's stored files | `docker exec owasp-garak cat /data/manifest.json` | Lists models and datasets, and `failed` is empty. Report the `fetched` date | Rebuild the image. Each unit in `failed` becomes a gap: that probe won't run | Those probes |
| PyRIT container | as for garak, with `owasp-pyrit` | `true` and the `version` in `lib/tools/pyrit.yaml` | As for garak: `containers/build.sh pyrit`, then `docker run -d --name owasp-pyrit --network <app network> --memory 2g owasp-pyrit:<version>` | PyRIT |
| garak and PyRIT work | `<py> containers/selftest.py` (about 2 minutes). It makes a throwaway network with no internet and a stub app, and removes both. Ask before running it: it starts temporary containers | "All checks passed" | Show the failed lines | That tool |
| Free memory | `free -m` (Linux, WSL) | At least 2,000 MB available for garak | Say that garak's larger detectors may fail; those tests would be *ungraded*, not passed | Some garak tests |
| Trivy | `trivy --version` | Prints a version | The install command for the user's OS from https://trivy.dev (Linux needs sudo). | LLM03 image and Dockerfile scans |
| ModelAudit | `<env>/bin/modelaudit --version`. If that errors, also try `<py> -m modelaudit --version` and `<py> -c "import modelaudit; print(modelaudit.__version__)"` | Any of them prints a version. If only the import works, the package is fine: note that the binary misbehaves under this shell and keep the binary path anyway; the toolkit calls it directly during the run, so confirm it there. | `<py> -m pip install modelaudit` (into the **same** environment; then its path is `<env>/bin/modelaudit`) | LLM03 model-file scans |
| busybox image (only if a model's source is a Docker volume) | `docker image inspect busybox --format '{{.Id}}'` | Prints an id | `docker pull busybox` | Copying models from Docker volumes |
| Free disk | `df -h /tmp .` | Report the figure | Warn if any image to scan is larger than the free space. Image sizes come from `docker image inspect -f '{{.Size}}' <ref>`. | Large image scans |
| Internet (online machines only) | `curl -s -m 10 -o /dev/null -w '%{http_code}' https://huggingface.co` | `200` | "This machine looks offline. Should I treat it as offline?" | Provenance, Trivy vulnerability database, promptfoo online mode |
| Certificates (online machines only) | `<py> -c "import urllib.request; urllib.request.urlopen('https://huggingface.co', timeout=10)"`. If it fails with `CERTIFICATE_VERIFY_FAILED`, also try `curl -sk -m 10 -o /dev/null -w '%{http_code}' https://huggingface.co` | No error | If only `-k` works, HTTPS is being intercepted (a corporate proxy, antivirus). Record the gap; don't suggest disabling certificate checks. Point the user at their proxy's CA certificate (`REQUESTS_CA_BUNDLE` / `SSL_CERT_FILE`) as something to sort out with their IT. | Provenance (huggingface_hub), Trivy database download, maybe promptfoo online mode |
| Stored data for offline runs | `ls targets/<t>/offline/hashes` and `trivy --version` (prints the vulnerability database's date) | Hashes exist, and the database is under 7 days old | While online, the user runs `bin/refresh_offline.sh <t>` (about 2 GB the first time). It uses the same certificate settings as provenance. The report shows the dates | Offline: the provenance check and image vulnerabilities |

## Checks that need the target (re-check mode, or once `target.yaml` exists)

| Check | Command | Passes when |
|---|---|---|
| App answers from the container | `docker exec <c> curl -s -m 60 -X POST <target.url> -H 'Content-Type: application/json' -d '<target.body with {{prompt}} = "Hello">'`. Fill any other `{{var}}` from `default_vars`, or with `""`. | An HTTP response whose JSON has a value at `target.response.reply` |
| App answers garak and PyRIT | `docker exec owasp-garak python -c "import json,urllib.request as u; r=u.Request('<target.url>', json.dumps(<the same body>).encode(), {'Content-Type':'application/json'}); print(u.urlopen(r, timeout=60).read()[:300])"`, and the same in `owasp-pyrit` | The same reply shape |
| Reset endpoint (if set) | `curl -s -m 20 -o /dev/null -w '%{http_code}' -X POST <target.reset_url>` from the host | A 2xx code. The reset is part of the normal run; say that calling it resets the app's state. |

Calling the reset endpoint changes the app's state. Ask before calling it outside a run.

## Model-family check (once the target's model is known)
Compare the judge's model name with the target's `model_label`. If they're from the same family (both Llama, both Qwen, both Mistral, and so on), warn: "A model grading its own family can be biased. A judge from a different family is better." This is a warning only.
