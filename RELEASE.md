# Releasing

The same process and script as Trainyard. For rolling a release out, see [DEPLOYMENT.md](DEPLOYMENT.md).

```bash
./release patch            # 0.1.0 -> 0.1.1
./release minor            # 0.1.1 -> 0.2.0
./release major            # 0.2.0 -> 1.0.0
./release patch --dry-run  # run the tests and show what would happen
```

**Needs:** `gh` signed in, Docker with buildx, and `DOCKER_REGISTRY` (plus `_USERNAME` and `_PASSWORD` if it needs
a login) in `.env`. Run it on `develop` with a clean working tree.

## What it does

1. Checks the branch and working tree, then runs the test suite. A failure stops here with nothing changed.
2. Bumps `.VERSION` and adds a `CHANGELOG.md` entry from the commit subjects since the last tag, sorted by keyword
   (fix, add, update...).
3. Builds the `linux/amd64` image and pushes `three-arrows:v<version>` and `:latest`. If that fails, step 2 is undone.
4. Trims the shared buildx cache to 5 GB.
5. Commits "Release v<version>" on `develop`, fast-forwards `release` to it, tags it, pushes everything, and creates the
   GitHub release.

If it stops after the "Release" commit, fix the cause and run it again: it finishes that version.

**Major** needs manual steps on the server, **minor** adds a feature, **patch** is everything else.
