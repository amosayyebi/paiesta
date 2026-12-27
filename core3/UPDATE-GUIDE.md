# Paiesta installation and updates

Download the complete package for your platform. The same installer handles a
new installation, a previously extracted portable release, and an older Core
installation. You do not need to reinstall your models or virtual environments.
Use Python 3.10 or later. Stop all Paiesta servers, Core, workers, connectors and
the old desktop UI before installing or rolling back.

## Windows

Extract the new release into a separate temporary folder. In that folder, run
the following commands with your actual existing Paiesta directory. Obtain the
archive SHA-256 through a trusted release channel; replace `TRUSTED_SHA256`.
Verify the downloaded archive before extracting or running its installer, using
`Get-FileHash -Algorithm SHA256` on Windows or `sha256sum` on Linux. Run only
an updater obtained from the trusted publisher.

```powershell
.\INSTALL-PAIESTA.ps1 -Action plan -Root "$env:USERPROFILE\Paiesta" -Package "C:\Downloads\paiesta-3.0.0-preview-windows.zip" -Sha256 TRUSTED_SHA256
.\INSTALL-PAIESTA.ps1 -Action install -Root "$env:USERPROFILE\Paiesta" -Package "C:\Downloads\paiesta-3.0.0-preview-windows.zip" -Sha256 TRUSTED_SHA256 -Stopped
```

For a previously downloaded and extracted full release, the `-Package` option
can instead select the new extracted directory (default: installer directory).
Use the trusted `manifest_sha256` in the release index as `-Sha256` in this case.
Do not unpack the new archive directly over the old installation.

## Linux

```sh
sh INSTALL-PAIESTA.sh plan --root "$HOME/Paiesta" --package /path/to/new-release.tar.gz --sha256 TRUSTED_SHA256
sh INSTALL-PAIESTA.sh install --root "$HOME/Paiesta" --package /path/to/new-release.tar.gz --sha256 TRUSTED_SHA256 --stopped
```

An extracted directory is also supported with `--package /path/to/extracted`
and the trusted manifest digest. An empty destination creates a new portable
installation. A nonempty unrelated folder is refused.

## Upgrading earlier complete-source installations

Select the root where your earlier installer placed `VERSION`, `mcp`, and
`scripts` (normally `~/Paiesta`). A full source layout containing `payload/core`
can also be recognized; the updater targets that Core directory. Legacy Core
files are updated in place; collaboration is added under `collaboration/`.
For Windows, open `OPEN-WORKSPACE.ps1` in the Core root for local mode, or
`collaboration/START-PAIESTA.ps1` for multi-user mode. Linux has equivalent
shell scripts. Existing local credentials and histories stay in local mode;
collaboration uses its own account database. Existing native binaries, model
weights, model registry, virtual environments, configuration and user data
are not replaced. A source-only download does not acquire missing runtime
dependencies through this updater; follow the original prerequisites.

## Recovery

The plan lists each proposed change without writing to the destination. Install
verifies the package, snapshots modified application files and known SQLite
databases, and verifies the installed files. If it fails during file installation,
it restores the previous application files. If power is lost, run rollback
before starting Paiesta. Backups remain in `.paiesta-updates/transactions`.

```powershell
.\INSTALL-PAIESTA.ps1 -Action rollback -Root "$env:USERPROFILE\Paiesta" -Stopped
```

```sh
sh INSTALL-PAIESTA.sh rollback --root "$HOME/Paiesta" --stopped
```

Rollback restores application files and the recorded release version, leaving
current data intact. Database snapshots are available for manual recovery if a
later application schema is incompatible. Keep a separate full backup for a
production upgrade; custom external data directories are not snapshotted by
the updater. Old files outside the release manifest are retained. The updater
does not start services; verify application health before putting it back into
use. Older releases do not have the new service locking protocol, so stopping
all services is essential.

## Signed release channels

The publisher can build a signed index with `python PACK-RELEASE.py --channel
stable --sign-key /secure/path/private.pem`. Preview may also be signed with
`--channel preview`. Store the signing key outside the project. The publisher
distributes the detached `.sig` and release index separately from the archive;
the trusted public key must be pinned independently by the operator. Install
`cryptography` in the updater's Python environment for signature verification.

```sh
python update_manager.py check --root "$HOME/Paiesta" --channel stable --index release-index-stable.json --signature release-index-stable.sig --public-key pinned-public.pem
```

Use the same index/signature/public-key arguments instead of `--sha256` when
planning or installing from a signed release. The preview build is unsigned
unless the publisher supplies a key. Automatic network updates and public
release hosting are not enabled by this installer.
