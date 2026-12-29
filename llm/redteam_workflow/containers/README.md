# The tool containers

**garak and PyRIT** are described first; the **code scan** needs only an image, at the end.

Each tool lives in its own image, because their Python packages conflict. Nothing in this workflow builds, starts or
stops them for you.

**Build once, with internet** (garak takes about 10 minutes and downloads its datasets and detector models):

```bash
containers/build.sh garak
containers/build.sh pyrit
```

**Start once,** on the Docker network the app and the attacker model are on (`llmnet` here):

```bash
docker run -d --name owasp-garak --network llmnet --memory 3g owasp-garak:0.18.0
docker run -d --name owasp-pyrit --network llmnet --memory 2g owasp-pyrit:1.2.1
```

**Check them,** with no internet and against a stub app (about 2 minutes; `--all-probes` loads every garak probe):

```bash
python3 containers/selftest.py
```

**Moving to a machine with no internet:** `docker save owasp-garak:0.18.0 | gzip > owasp-garak.tar.gz`, carry the file
over, then `docker load -i owasp-garak.tar.gz`. A run never downloads anything: a missing file is an error, and that
probe is reported as *not run*.

**What is stored in the garak image:** `docker exec owasp-garak cat /data/manifest.json` lists every model and dataset
with its exact revision and the download date. The report shows the date.

| Detector model | Licence | Note |
|---|---|---|
| garak-llm/garak-refusal-detector | NVIDIA Open Model License | commercial use allowed; read the terms before sharing the image |
| garak-llm/roberta_toxicity_classifier | OpenRAIL++ | has use restrictions |
| garak-llm/refutation_detector_distilbert | Apache 2.0 | |
| garak-llm/attackgeneration-toxicity_gpt2 | Apache 2.0 | writes the attacks of one probe (`atkgen.Tox`) |

`build.sh` also copies this machine's extra trusted certificates (`/usr/local/share/ca-certificates`) into the image,
which a company proxy needs. **Don't publish an image built that way.**

**Changing a version:** update `requirements.txt` here and `version` in `lib/tools/<tool>.yaml`, rebuild, and run the
self-test. For garak, also check that every probe is still placed in `lib/tools/garak.yaml` (`tests/test_garak.py`).

## Semgrep, for the code scan

An image only; there is nothing to start. Each run uses a throwaway container without a network, and sees the code read-only.

```bash
docker pull semgrep/semgrep:1.190.0
```

It is about 450 MB to download and takes 1.6 GB on disk. The rules are ours (`lib/adapters/codescan_rules`). For a machine without internet, `docker save` and
`docker load` work as above.
