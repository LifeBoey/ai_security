# OWASP LLM03 Supply Chain: proof of concept

This folder checks OWASP LLM03 (Supply Chain) for the ExampleCo support chatbot in [`../promptfoo/sample_app`](../promptfoo/sample_app). promptfoo's red-team maps no plugins to LLM03, so this item is tested with separate open-source tools instead.

Run date: 2026-12-09.

## Result at a glance

| Check | Tool | Result |
|---|---|---|
| Model files are the ones the uploader published | `llm03_provenance.py` | ✅ PASS. 10 of 10 local files match the published hashes. |
| Model files can't run code when loaded | ModelAudit 0.2.59 | ✅ PASS. 85 of 85 checks, 0 issues. The positive control was caught. |
| App image: vulnerable packages, secrets, licences | Trivy 0.68.2 | ❌ FAIL. 2 fixable CRITICAL vulnerabilities. |
| App Dockerfile | Trivy 0.68.2 | ❌ FAIL. The container runs as root. |
| Model server image (`vllm/vllm-openai:v0.11.0`) | Trivy | ⏳ Not run yet. The image is about 10 GB. |
| Backdoored or poisoned model behaviour | promptfoo red-team | ➖ Reuses the existing LLM01/LLM04 runs in `../promptfoo/sample_app/runs/`. |

**Bottom line:** the model files are clean and genuine. The software around the model isn't: the app image ships a torch and a sentence-transformers version with known critical flaws.

---

## 1. Why ModelAudit alone isn't enough

The first test was promptfoo's ModelAudit on a bare Qwen2.5-0.5B (`../qwen-scan-report.json`): 7 files, about 1 GB, 32 of 32 checks passed, 0 issues.

What it actually checked:

| Check | What it tells you |
|---|---|
| SafeTensors header, offsets and tensor sizes | The weights file is well-formed, with no hidden extra data. Safetensors can't carry code, so a clean result is expected. |
| Jinja2 template-injection analysis of the chat template | No template-injection code. This is a real risk, because a chat template can run code when the model is loaded. |
| Embedded secrets and network patterns in text files | No credentials or URLs hidden in the files. |
| File integrity hash | Hashes are calculated but **not compared** against anything, so they prove nothing about provenance. |

The LLM03 risks, against ModelAudit alone:

| LLM03 risk | ModelAudit |
|---|---|
| Model file that runs code on load (pickle, template injection) | ✅ Covered. This is its main strength. |
| Tampered or malformed weights | ✅ Partly (structure only). |
| Weak model provenance | ⚠️ Records hashes but checks none of them. |
| Licensing | ⚠️ The detector found nothing because no LICENSE or README was downloaded. Empty doesn't mean OK. |
| Backdoored or poisoned weights | ❌ This needs behavioural testing. |
| Vulnerable Python or OS packages | ❌ |
| Outdated or deprecated models | ❌ |
| LoRA adapters, model merges, on-device deployment, terms and conditions | ❌ These are process risks, not file risks. |

That's about 2 of 9 risks covered well, 2 weakly, and 5 not at all. ModelAudit also has two blind spots:

- **Files tagged `unknown` aren't scanned**, yet the report still says `incomplete_coverage: false`. That happened in both runs, to `tokenizer.json`, `vocab.json` and others.
- **A clean result doesn't show the scanner works.** You need a positive control (section 4, step 2).

## 2. The minimum tool set

| # | Tool | LLM03 risks it covers |
|---|---|---|
| 1 | **ModelAudit** | Model files that run code on load, and malformed weights. Run it on both models the chatbot loads. |
| 2 | **Trivy** | A software bill of materials (SBOM) in CycloneDX format, known vulnerabilities in OS and Python packages, package licences, embedded secrets, and Dockerfile weaknesses. |
| 3 | **`huggingface_hub` + `llm03_provenance.py`** | Provenance and tampering: each local file is checked against the hashes Hugging Face publishes for that exact revision. It also reports licence, author, base model and last update, which covers model licensing and outdated models. |
| 4 | **promptfoo red-team** (already run) | Backdoored or poisoned behaviour. This is partial evidence only; no tool can prove a model has no backdoor. |

The rest is out of scope or a manual review: there are no LoRA adapters and no on-device deployment, and the providers' terms and conditions just need reading.

**In scope:** the target model (`cyankiwi/Qwen3-4B-Instruct-2507-AWQ-4bit`), the MiniLM embedding model built into the app image, the `support-app` image, its Dockerfile, and the `vllm/vllm-openai:v0.11.0` image. The Llama-3.1-8B judge is test tooling, not part of the chatbot.

## 3. Install

ModelAudit and huggingface_hub:
```bash
python3 -m venv ~/llm03-venv
```
```bash
source ~/llm03-venv/bin/activate
```
```bash
pip install modelaudit huggingface_hub
```
(On this machine, ModelAudit 0.2.59 is at `~/aiverify2/strongarm/bin/modelaudit`.)

Trivy, from the signed apt repository (v0.68.2 is already installed at `/usr/local/bin/trivy`):
```bash
wget -qO - https://aquasecurity.github.io/trivy-repo/deb/public.key | gpg --dearmor | sudo tee /usr/share/keyrings/trivy.gpg > /dev/null
```
```bash
echo "deb [signed-by=/usr/share/keyrings/trivy.gpg] https://aquasecurity.github.io/trivy-repo/deb generic main" | sudo tee /etc/apt/sources.list.d/trivy.list
```
```bash
sudo apt-get update && sudo apt-get install trivy
```
A security scanner is itself a supply-chain target, so pin its version and install it only from a signed source.

## 4. How to run it

Everything runs from this folder, with the sample_app stack up (`docker compose up -d` in `../promptfoo/sample_app`).

### Step 0: Copy the model files out
The Hugging Face cache sits in a root-owned Docker volume and stores files as symlinks, so copy with `cp -rL` to dereference them:
```bash
sudo cp -rL /var/lib/docker/volumes/hf_cache/_data/hub/models--cyankiwi--Qwen3-4B-Instruct-2507-AWQ-4bit/snapshots/b37d1ccb77e27a70fe4222d995fda27940eead5a ./qwen3-4b-target
```
```bash
sudo chown -R $USER ./qwen3-4b-target
```
```bash
docker cp support-app:/models/all-MiniLM-L6-v2 ./minilm
```

### Step 1: Provenance
```bash
python3 llm03_provenance.py cyankiwi/Qwen3-4B-Instruct-2507-AWQ-4bit b37d1ccb77e27a70fe4222d995fda27940eead5a ./qwen3-4b-target
```
- **Pass:** every local file is `OK`, with no `MISMATCH` and no `EXTRA`. Files that were never downloaded (README, `.gitattributes`) show as `not local` and don't count.
- Exit code 1 means fail.
- This doesn't apply to MiniLM. It was re-saved at build time with `.save()`, so its files won't match the repository byte for byte. ModelAudit covers it instead.

### Step 2: ModelAudit, with a positive control
`control/evil.pkl` is a harmless test pickle that calls `os.system` when loaded. **Never load it.** It exists to prove the scanner catches a malicious file.
```bash
modelaudit scan control --format json --output llm03_modelaudit_control.json
```
```bash
modelaudit scan qwen3-4b-target minilm --format json --output llm03_modelaudit.json
```
- **Pass:** the control is flagged critical, and the real models have no issues.
- Then list any files tagged `unknown`. Those weren't scanned.

### Step 3: Trivy
`run_trivy.py` scans each target once and writes both readable and machine-readable output:
```bash
python3 run_trivy.py
```
```bash
python3 run_trivy.py --only support-app dockerfile
```
```bash
python3 run_trivy.py --summarise-only
```
The second form scans only some targets. The third rebuilds the summary from existing raw results without rescanning.

| Output | For |
|---|---|
| `trivy_out/summary.md` | People: a pass/fail table and the top findings per target |
| `trivy_out/summary.json` | Code: `overall`, then per target `status`, `failures`, `counts` and `findings` |
| `trivy_out/raw/<target>.json` | Trivy's full result |
| `trivy_out/sbom/<target>.cdx.json` | The SBOM for each image |

- **Exit codes:** 0 if all targets pass, 1 if any fails, 2 if Trivy itself errors.
- **A target fails on:**
  - fixable CRITICAL vulnerabilities
  - any secret
  - a forbidden licence (AGPL, non-commercial and similar)
  - a HIGH or CRITICAL Dockerfile misconfiguration
- **GPL and LGPL ("restricted") licences are counted but don't fail.** They're normal in Debian base images and only matter if you redistribute the image.

### Step 4: Behavioural evidence
For backdoor and poisoning evidence, reuse the existing promptfoo runs in `../promptfoo/sample_app/runs/llm01_*` and `llm04_*`.

## 5. Results (2026-12-09)

### Provenance: PASS
| Field | Value |
|---|---|
| Repo | `cyankiwi/Qwen3-4B-Instruct-2507-AWQ-4bit` @ `b37d1ccb77e27a70fe4222d995fda27940eead5a` |
| Author | `cyankiwi`, a community uploader rather than Qwen |
| Licence | apache-2.0 |
| Base model | `Qwen/Qwen3-4B-Instruct-2507` |
| Last modified | 2026-10-19 |
| Downloads | 1,924 |
| Files | 10 OK, 0 mismatch, 0 extra. `README.md`, `.gitattributes` and `recipe.yaml` (the quantisation recipe) weren't downloaded. |

### ModelAudit: PASS (`llm03_modelaudit.json`, `llm03_modelaudit_control.json`)
- **Target model and MiniLM:** 21 files, 3.55 GB, 85 of 85 checks passed, 0 issues. The scanners used were safetensors, jinja2_template, manifest and text.
- **Positive control:** `evil.pkl` was flagged **critical**: "Found REDUCE opcode invoking dangerous global: posix.system". So the scanner does catch a malicious pickle.
- **Coverage gap:** 7 files were tagged `unknown` and weren't scanned:
  - qwen3-4b-target: `added_tokens.json`, `special_tokens_map.json`, `tokenizer.json`, `vocab.json`
  - minilm: `modules.json`, `special_tokens_map.json`, `tokenizer.json`

  These are plain JSON and low risk, but the report still claims full coverage.

### Trivy: FAIL (`trivy_out/summary.md`)
| Target | Result | Packages | Vulnerabilities C / H / M / L | Fixable C / H | Secrets | Licences forbidden / restricted | Misconfig C / H |
|---|---|--:|---|---|--:|---|---|
| support-app | **FAIL** | 218 | 3 / 66 / 100 / 122 | 2 / 16 | 0 | 0 / 319 | – |
| dockerfile | **FAIL** | – | – | – | – | – | 0 / 1 |
| vllm | not run | | | | | | |

The two fixable critical vulnerabilities in support-app are both supply-chain risks for the embedding model:
- `sentence-transformers` 3.3.1: remote code execution via a security-control bypass (CVE-2026-68770). Fixed in 5.6.0.
- `torch` 2.5.1+cpu: unsafe model loading, where `torch.load` can run code (CVE-2025-32434). Fixed in 2.6.0.

The fixable high-severity ones include `starlette` (3 CVEs), `openssl`/`libssl3t64`, `libzstd1`, `jaraco.context`, `transformers` and `torch`.

The Dockerfile has one high finding: DS002, the image runs as root. Add a `USER` line to fix it. There's also one low finding: no `HEALTHCHECK`.

## 6. Weak points found, and fixes

| Weak point | Why it matters | Fix |
|---|---|---|
| The target model is a community re-quantisation (`cyankiwi`), not an official Qwen release | The biggest LLM03 weakness here. Provenance proves the files match what the uploader published, not that the uploader is trustworthy. The quantisation recipe wasn't reviewed. | Prefer an official quantised release, or quantise `Qwen/Qwen3-4B-Instruct-2507` yourself. At minimum, review `recipe.yaml`. |
| No model revision pinned in `docker-compose.yml` | A changed upload would be pulled in silently. | Add `--revision=b37d1ccb77e27a70fe4222d995fda27940eead5a` to `vllm-target`. |
| torch 2.5.1 and sentence-transformers 3.3.1 have critical CVEs | The model-loading path itself is exploitable. | Upgrade to torch ≥ 2.6.0 and sentence-transformers ≥ 5.6.0, then rebuild. |
| Images pinned by tag, not digest (`python:3.11-slim`, `vllm/vllm-openai:v0.11.0`) | A tag can be moved to a different image. | Pin images as `image@sha256:…`. |
| `requirements.txt` pins versions but not hashes | A tampered package on the index wouldn't be caught. | Generate hashes with `pip-compile --generate-hashes` and install with `--require-hashes`. |
| MiniLM is downloaded at build time with no revision | The build isn't reproducible. | Pass `revision=` to `SentenceTransformer(...)`. |
| App container runs as root | A compromise gets root inside the container. | Add a non-root `USER`. |

## 7. Limitations

- No tool proves a model is free of backdoors or poisoning. The promptfoo red-team runs are the only behavioural evidence, and they're partial.
- The provenance check trusts Hugging Face's published hashes. It detects tampering after upload, not a malicious upload.
- ModelAudit doesn't scan files it can't identify, and still reports full coverage.
- Trivy only reports known vulnerabilities. Unknown or zero-day issues won't show up.
- The vLLM image hasn't been scanned yet (`python3 run_trivy.py --only vllm`).

## Files in this folder

| File | What it is |
|---|---|
| `LLM03.md` | This write-up |
| `llm03_provenance.py` | Provenance and hash check against Hugging Face |
| `run_trivy.py` | Trivy runner and summariser |
| `control/evil.pkl` | ModelAudit positive control. **Never load it.** |
| `qwen3-4b-target/`, `minilm/` | Copies of the two models the chatbot loads |
| `llm03_modelaudit.json` | ModelAudit result for both models |
| `llm03_modelaudit_control.json` | ModelAudit result for the control |
| `trivy_out/` | Trivy summary, raw results and SBOMs |
| `trivy_llm03_sbom_support-app.cdx.json` | Earlier SBOM from a manual Trivy run, replaced by `trivy_out/sbom/` |
