# Linux 5.3 isolated-suite overlay (draft)

This opt-in overlay adds Linux launchers to an isolated Blender 5.3 workspace. The installation below uses the published standalone R3 base for scene and model jobs.

| Path | Role |
| --- | --- |
| bin/blenderctl, bin/linux-flow | Named public dispatch for an already-provisioned isolated suite |
| source/linux-flow | Bounded background jobs, execution-session keeper and no-replace local publication of a checked candidate |
| source/camera_cli | Non-rendering camera CHECK/APPLY and read-only native/legacy shot inspection |
| source/legacy_cli | Compatibility entry for the older private Linux suite layout |

## Required layout and dependencies

The launchers target an existing isolated Linux workspace with sibling directories named `af-exterior-linux-suite`, `af-exterior-linux-dev`, and `af-exterior-blender53`. These are literal directory names in the qualified launchers. They do not select arbitrary interpreters or worker programs from the user's environment. The overlay mirrors the first directory. The legacy launcher targets the old suite; do not install by overwriting production code.

## Stage the public R3 base

Use Linux x86_64 with `/usr/bin/python3.13`. Obtain the [R3 ZIP at the pinned revision](https://github.com/tsist/blenderctl/blob/7d7951a7b92e14861a275381cbeaef9844199342/blenderctl-linux-x64-5.3.0-standalone-reconstruction-r3.zip) and the [official Blender 5.3.0 Linux archive](https://download.blender.org/release/Blender5.3/blender-5.3.0-linux-x64.tar.xz). Set `R3_ZIP` and `BLENDER_ARCHIVE` to their absolute paths. Run the following from this Git checkout. The R3 installer checks the Blender archive and executable hashes and creates a private prefix.

```sh
set -eu
printf '%s  %s\n' 7fc26b97df0b50901b5714074017747196096c3b469456464736477c19319b3d "$R3_ZIP" | sha256sum -c -
stage=$(mktemp -d)
prefix="$stage/install"
unzip -q "$R3_ZIP" -d "$stage/source"
/usr/bin/python3.13 -IB "$stage/source/blenderctl-linux/install.py" \
  --prefix "$prefix" --blender-archive "$BLENDER_ARCHIVE"
suite="$prefix/af-exterior-linux-suite"
cp -a tools/linux_suite_overlay/bin/. "$suite/bin/"
cp -a tools/linux_suite_overlay/source/. "$suite/source/"
cli="$suite/bin/blenderctl"
"$cli" job submit-and-wait --domain scene \
  --manifest "$stage/source/blenderctl-linux/smoke-scene.json"
```

The scene job should finish with `state=succeeded` and `reopen=pass`. Keep the private staging directory while inspecting or publishing its results. Keep the submitting shell alive on hosts that terminate its process namespace when it exits. The [job and transaction commands](CLI-LINUX.zh.md) cover result lookup, cancellation and publication.

The public R3 pairing covers scene and model prepare jobs. The tested build is `02f0899d78e3`. The original private base workers and the geo-light, exchange, legacy and other domain adapters advertised by the launcher require their own compatible installations.

## Static camera editing

For the camera transaction, use a [Camera Workflow checkout at the tested revision](https://github.com/tsist/blender-camera-workflow/tree/89bb84cd9d422d0a8e3b3c04c4eb2294b63324a7). Set `CAMERA_ROOT` to the absolute path of that checkout and use the fresh suite from the preceding commands. The camera worker requires bubblewrap and libseccomp.

```sh
mkdir -p "$suite/profile/scripts/addons"
cp -a "$CAMERA_ROOT/addons/camera_windows_static" "$suite/profile/scripts/addons/"
"$cli" camera-advanced check --help
```

Use [CHECK and APPLY](CAMERA.zh.md) on a disposable, self-contained work copy. Retain the plan SHA from CHECK and check the candidate receipt after APPLY.
