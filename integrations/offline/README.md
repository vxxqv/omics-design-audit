# Install the released wheel on a disconnected machine

Use this workflow for a workstation or compute node that already has Python 3.11 or later with `venv` and bundled `pip`. The checkout supplies the lock, smoke check, and synthetic examples. The wheel supplies the command. There are no runtime dependencies to resolve.

On a connected machine, download the [v0.1.0 wheel](https://github.com/vxxqv/omics-design-audit/releases/download/v0.1.0/omics_design_audit-0.1.0-py3-none-any.whl) into a directory named `wheelhouse`. Transfer that directory and a source checkout containing this guide. The pinned SHA-256 is committed in [the requirements file](requirements-v0.1.0.txt) and agrees with the [release checksums](https://github.com/vxxqv/omics-design-audit/releases/download/v0.1.0/SHA256SUMS.txt).

## Install and verify locally

From the checkout root, use a fresh virtual environment. This makes pip check the local wheel even if another environment already has Omics Design Audit 0.1.0. Copy the wheel into `build/offline/wheelhouse` or pass your own local wheel directory. If `build/offline/venv` already exists, choose an unused environment path.

```sh
python -m venv build/offline/venv
PIP_CONFIG_FILE=/dev/null build/offline/venv/bin/python -I -m pip --isolated --disable-pip-version-check install \
  --no-index --find-links build/offline/wheelhouse --no-cache-dir --only-binary=:all: --no-deps \
  --require-hashes -r integrations/offline/requirements-v0.1.0.txt --report build/offline/install.json
build/offline/venv/bin/python -I integrations/offline/smoke.py
```

On Windows PowerShell, use the following commands.

```powershell
python -m venv build/offline/venv
$previousPipConfig = $env:PIP_CONFIG_FILE
try {
    $env:PIP_CONFIG_FILE = 'nul'
    .\build\offline\venv\Scripts\python.exe -I -m pip --isolated --disable-pip-version-check install `
      --no-index --find-links build/offline/wheelhouse --no-cache-dir --only-binary=:all: --no-deps `
      --require-hashes -r integrations/offline/requirements-v0.1.0.txt --report build/offline/install.json
    if ($LASTEXITCODE -ne 0) { throw 'Pinned wheel installation failed' }
} finally {
    $env:PIP_CONFIG_FILE = $previousPipConfig
}
.\build\offline\venv\Scripts\python.exe -I integrations/offline/smoke.py
```

The install fails if the wheel is missing or its bytes disagree with the lock. The pip `--report` option writes the installed version, local wheel path, and SHA-256 to `build/offline/install.json`. Keep it beside your workflow evidence if you need an installation record.

| Synthetic smoke case | Expected result |
| --- | --- |
| Paired design | `audit` exits `0` with one estimable contrast and rank 3. `verify` accepts the receipt. |
| Confounded design | `audit` exits `1` with one blocked and one estimable contrast and rank 2. `verify` accepts the receipt. |
| Incompatible contrast columns | `audit` exits `2` and creates no receipt. |

The smoke uses temporary output paths. Point your own workflow at this environment's Python and pass the original input files explicitly. [Installing local packages](https://pip.pypa.io/en/stable/user_guide/#installing-from-local-packages) · [Pip hash-checking mode](https://pip.pypa.io/en/stable/topics/secure-installs/) · [Pip installation report](https://pip.pypa.io/en/stable/reference/installation-report/)
