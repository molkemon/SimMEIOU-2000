# Making a release

1. Set `VERSION` and the same number in `web/` (`npm version X.Y.Z --no-git-tag-version`; `tests/test_version.py` compares them), write `CHANGELOG.md`, commit.
   Server, engine, launcher and packages read `VERSION`. `VERSION` is also what a git clone uses to find its engine and web app, so the release has to follow soon.
2. `python tools/check_public.py --history` must say "clean".
3. Tag and push the tag: `git tag v$(cat VERSION) && git push origin v$(cat VERSION)`.
4. `.github/workflows/release.yml` builds everything and makes a **draft**: it fails when the tag is not `VERSION`, when the engine is missing or is the mock engine, when Linux and Windows
   compute different numbers, or when an unpacked package does not get through the smoke test.
5. Read the draft, try a package, publish it.

By hand: `python packaging/build_release.py --help`, then `python tests/smoke/smoke.py <package>`. The working files of a build go to the system's temporary folder, downloads are kept in
`build/cache` and used again.

## What a package contains
Its own Python (python-build-standalone), the packages of `server/requirements.txt`, the engine, `web/dist`, the licences of all of it, and `release.json`, which tells the launcher that this is
a release and not a clone. `server/mock_engine.py` is only in packages with MOCK in their name.

## Renewing pinned things
| what | where | how |
|---|---|---|
| Python packages | `server/requirements.txt` | edit, then `packaging/lock_requirements.sh` |
| Python runtime | `packaging/pins.json` | new release of python-build-standalone: names and SHA-256 of the two `install_only_stripped` files; licence texts of the `full` archive go to `packaging/licenses-python` |
| portable git | `MINGIT` in `launcher/git.py` | newest Git for Windows release: `MinGit-<version>-64-bit.zip`, its address, size and the SHA-256 GitHub shows. Do this for every security release of git |
| actions | `.github/workflows` | full commit SHA, version as comment |
| build container | `build.yml` | digest of `quay.io/pypa/manylinux_2_28_x86_64` |
| app icon | `packaging/make_icon.py` | edit, run, commit the images |
