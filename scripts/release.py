#!/usr/bin/env python3
"""Cuts a release: bump version, run tests, build+push a multi-arch image,
merge develop -> release, tag, push, create a GitHub release.

Invoked via the `./release` wrapper at the repo root. See RELEASE.md for the
full mechanics and troubleshooting.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

from run_tests import run_tests as _run_test_suite

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / ".VERSION"
CHANGELOG_FILE = ROOT / "CHANGELOG.md"
ENV_FILE = ROOT / ".env"
IMAGE_NAME = "three-arrows"
RELEASE_BRANCH = "release"
DEVELOP_BRANCH = "develop"
# Only the amd64 server pulls the image; the arm64 dev Mac builds its own
# via docker-compose.override.yml.
PLATFORMS = "linux/amd64"
# Build cache kept after each release: the most recently used layers, so
# the next build is still fast. Everything older is pruned.
BUILDER_CACHE_KEEP = "5gb"
VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
RELEASE_COMMIT_RE = re.compile(r"^Release v\d+\.\d+\.\d+$")

FEATURE_KEYWORDS = ("feat", "feature", "add ", "add:", "new ")
FIX_KEYWORDS = ("fix", "bug", "hotfix", "patch:")
IMPROVEMENT_KEYWORDS = ("improve", "refactor", "perf", "update", "clean", "optimi")


class ReleaseError(RuntimeError):
    pass


def run(cmd, check=True, capture=False, input_text=None, cwd=ROOT):
    kwargs = {"cwd": cwd, "text": True}
    if capture:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    if input_text is not None:
        kwargs["input"] = input_text
    result = subprocess.run(cmd, **kwargs)
    if check and result.returncode != 0:
        raise ReleaseError(f"command failed ({result.returncode}): {' '.join(cmd)}")
    return result


def git_current_branch() -> str:
    return run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture=True).stdout.strip()


def git_status_porcelain() -> str:
    return run(["git", "status", "--porcelain"], capture=True).stdout


def ensure_clean_working_tree():
    status = git_status_porcelain()
    if not status.strip():
        return

    modified = [line[3:] for line in status.splitlines() if line[:2].strip() and line[:2].strip() != "??"]
    untracked = [line[3:] for line in status.splitlines() if line.startswith("??")]

    if untracked or not modified:
        raise ReleaseError("Working directory is dirty:\n" + status + "\nCommit or stash your changes first.")

    whitespace_only = run(
        ["git", "diff", "--ignore-all-space", "--name-only"] + modified, capture=True
    ).stdout.strip()
    if whitespace_only:
        raise ReleaseError(
            "Working directory is dirty (not just line-ending noise):\n"
            + status
            + "\nCommit or stash your changes first."
        )

    print("Working tree diff is line-ending noise only - auto-committing before release.")
    run(["git", "add"] + modified)
    run(["git", "commit", "-m", "Normalize line endings before release"])


def read_version() -> str:
    if not VERSION_FILE.exists():
        raise ReleaseError(f"{VERSION_FILE} does not exist")
    text = VERSION_FILE.read_text().strip()
    if not VERSION_RE.match(text):
        raise ReleaseError(f"{VERSION_FILE} contains {text!r}, expected X.Y.Z")
    return text


def bump_version(current: str, bump_type: str) -> str:
    major, minor, patch = (int(part) for part in VERSION_RE.match(current).groups())
    if bump_type == "major":
        major, minor, patch = major + 1, 0, 0
    elif bump_type == "minor":
        minor, patch = minor + 1, 0
    elif bump_type == "patch":
        patch += 1
    else:
        raise ReleaseError(f"unknown bump type {bump_type!r}")
    return f"{major}.{minor}.{patch}"


def get_last_tag() -> str | None:
    result = run(["git", "describe", "--tags", "--abbrev=0"], check=False, capture=True)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def collect_commit_subjects(last_tag: str | None) -> list[str]:
    range_spec = f"{last_tag}..HEAD" if last_tag else "HEAD"
    output = run(["git", "log", range_spec, "--pretty=format:%s"], capture=True).stdout
    # An earlier run's own "Release vX" commit isn't a change worth listing.
    return [line for line in output.splitlines() if line.strip() and not RELEASE_COMMIT_RE.match(line)]


def tag_exists(tag: str) -> bool:
    return (
        run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"], check=False, capture=True).returncode
        == 0
    )


def unfinished_release(current: str) -> bool:
    """True when `.VERSION` was committed by a run that stopped before
    tagging (e.g. `git checkout release` failed): that version's image is
    already pushed and its "Release vX" commit is on develop, so a re-run
    finishes it instead of bumping again."""
    if tag_exists(f"v{current}"):
        return False
    subject = run(["git", "log", "-1", "--format=%s", "--", str(VERSION_FILE)], capture=True).stdout.strip()
    return subject == f"Release v{current}"


def changelog_entry_for(version: str) -> str:
    """The entry an earlier run already wrote to CHANGELOG.md."""
    text = CHANGELOG_FILE.read_text()
    start = text.find(f"## v{version} ")
    if start == -1:
        raise ReleaseError(f"{CHANGELOG_FILE.name} has no entry for v{version}")
    end = text.find("\n## v", start + 1)
    return text[start:] if end == -1 else text[start : end + 1]


def categorize_commits(subjects: list[str]) -> dict[str, list[str]]:
    buckets = {"Features": [], "Fixes": [], "Improvements": [], "Other": []}
    for subject in subjects:
        lowered = subject.lower()
        if any(keyword in lowered for keyword in FIX_KEYWORDS):
            buckets["Fixes"].append(subject)
        elif any(keyword in lowered for keyword in FEATURE_KEYWORDS):
            buckets["Features"].append(subject)
        elif any(keyword in lowered for keyword in IMPROVEMENT_KEYWORDS):
            buckets["Improvements"].append(subject)
        else:
            buckets["Other"].append(subject)
    return buckets


def build_changelog_entry(version: str, categorized: dict[str, list[str]]) -> str:
    lines = [f"## v{version} - {date.today().isoformat()}", ""]
    any_commits = False
    for category, subjects in categorized.items():
        if not subjects:
            continue
        any_commits = True
        lines.append(f"### {category}")
        lines.extend(f"- {subject}" for subject in subjects)
        lines.append("")
    if not any_commits:
        lines.append("_No commits since the last release._")
        lines.append("")
    return "\n".join(lines)


def run_tests():
    # Same command the standalone `./test` runs (scripts/run_tests.py) -
    # shared, not duplicated, so the two can't silently diverge.
    if _run_test_suite() != 0:
        raise ReleaseError("Test suite failed - aborting before touching any release files.")


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def ensure_buildx_builder():
    result = run(["docker", "buildx", "inspect"], check=False, capture=True)
    if result.returncode != 0:
        print("No active buildx builder - creating one for multi-arch builds.")
        run(["docker", "buildx", "create", "--use", "--name", "three-arrows-builder"])


def docker_login(env: dict[str, str], registry: str):
    username = env.get("DOCKER_REGISTRY_USERNAME")
    password = env.get("DOCKER_REGISTRY_PASSWORD")
    if not username or not password:
        return
    print(f"Logging in to {registry} as {username}...")
    run(
        ["docker", "login", registry, "-u", username, "--password-stdin"],
        input_text=password,
    )


def buildx_build(registry: str, version: str):
    tag_version = f"{registry}/{IMAGE_NAME}:v{version}"
    tag_latest = f"{registry}/{IMAGE_NAME}:latest"
    print(f"Building and pushing {tag_version} and {tag_latest} ({PLATFORMS})...")
    run(
        [
            "docker",
            "buildx",
            "build",
            "--platform",
            PLATFORMS,
            "--tag",
            tag_version,
            "--tag",
            tag_latest,
            "--push",
            ".",
        ]
    )


def prune_builder_cache():
    """Keeps the active buildx builder's cache from growing without bound.
    The builder may be shared with other projects; pruning only drops the
    least recently used layers beyond BUILDER_CACHE_KEEP. A failure here
    never fails the release - the image is already pushed."""
    result = run(
        ["docker", "buildx", "prune", "--force", "--keep-storage", BUILDER_CACHE_KEEP],
        check=False,
        capture=True,
    )
    if result.returncode != 0:
        print(f"Builder cache prune failed (ignored): {result.stderr.strip()}")
        return
    usage = run(["docker", "buildx", "du"], check=False, capture=True).stdout.strip().splitlines()
    print("Builder cache after prune: " + " / ".join(line.split(None, 1)[-1].strip() for line in usage[-2:]))


def restore_release_files():
    run(["git", "checkout", "--", str(VERSION_FILE), str(CHANGELOG_FILE)], check=False)


def branch_exists_locally(branch: str) -> bool:
    return run(["git", "rev-parse", "--verify", branch], check=False, capture=True).returncode == 0


def remote_branch_exists(branch: str) -> bool:
    return (
        run(
            ["git", "ls-remote", "--exit-code", "--heads", "origin", branch],
            check=False,
            capture=True,
        ).returncode
        == 0
    )


def merge_to_release(commit: str):
    if branch_exists_locally(RELEASE_BRANCH):
        run(["git", "checkout", RELEASE_BRANCH])
    elif remote_branch_exists(RELEASE_BRANCH):
        run(["git", "checkout", "-b", RELEASE_BRANCH, f"origin/{RELEASE_BRANCH}"])
    else:
        print(f"'{RELEASE_BRANCH}' branch does not exist yet - creating it from {DEVELOP_BRANCH}.")
        run(["git", "checkout", "-b", RELEASE_BRANCH])

    run(["git", "merge", "--ff-only", commit])
    run(["git", "push", "origin", RELEASE_BRANCH])


def tag_release(version: str, commit: str):
    tag = f"v{version}"
    run(["git", "tag", "-d", tag], check=False, capture=True)
    run(["git", "push", "origin", f":refs/tags/{tag}"], check=False, capture=True)
    run(["git", "tag", "-a", tag, "-m", tag, commit])
    run(["git", "push", "origin", tag])


def gh_release_create(version: str, notes: str):
    tag = f"v{version}"
    if run(["gh", "release", "view", tag], check=False, capture=True).returncode == 0:
        print(f"GitHub release {tag} already exists - leaving it.")
        return
    run(
        [
            "gh",
            "release",
            "create",
            tag,
            "--target",
            RELEASE_BRANCH,
            "--title",
            tag,
            "--notes",
            notes,
        ]
    )


def dry_run_report(bump_type: str, current: str, new_version: str, categorized: dict[str, list[str]]):
    print()
    print("=== DRY RUN - no files written, nothing pushed or built ===")
    print(f"Bump type:        {bump_type}")
    print(f"Current version:  {current}")
    print(f"New version:      {new_version}")
    print()
    print("Changelog entry that would be generated:")
    print("-" * 60)
    print(build_changelog_entry(new_version, categorized))
    print("-" * 60)
    print()
    print("Steps that would follow:")
    print(f"  - write {VERSION_FILE.name} = {new_version}")
    print(f"  - prepend entry to {CHANGELOG_FILE.name}")
    print(f"  - docker buildx build --platform {PLATFORMS} --push .")
    print(f"  - prune the builder cache to {BUILDER_CACHE_KEEP}")
    print(f"  - commit version/changelog on {DEVELOP_BRANCH}, push")
    print(f"  - fast-forward merge the release commit -> {RELEASE_BRANCH}, push")
    print(f"  - tag v{new_version} (replacing existing tag if present), push")
    print(f"  - gh release create v{new_version} --target {RELEASE_BRANCH}")


def release_commit() -> str:
    """The commit that last changed `.VERSION` - the "Release vX" commit."""
    return run(["git", "log", "-1", "--format=%H", "--", str(VERSION_FILE)], capture=True).stdout.strip()


def publish(version: str, changelog_entry: str):
    """Everything after the "Release vX" commit. Each step is safe to
    repeat, so a re-run can finish a release that stopped partway; it
    always ends back on develop. `release` and the tag get the release
    commit itself, not develop's HEAD: commits made after it aren't in
    the image built for it, so they wait for the next release."""
    commit = release_commit()
    try:
        run(["git", "push", "origin", DEVELOP_BRANCH])
        merge_to_release(commit)
        tag_release(version, commit)
    finally:
        if git_current_branch() != DEVELOP_BRANCH:
            run(["git", "checkout", DEVELOP_BRANCH], check=False)
    gh_release_create(version, changelog_entry)


def main():
    parser = argparse.ArgumentParser(description="Cut a release.")
    parser.add_argument("bump_type", choices=["major", "minor", "patch"])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        branch = git_current_branch()
        if branch != DEVELOP_BRANCH:
            raise ReleaseError(f"Current branch is '{branch}', releases must be cut from '{DEVELOP_BRANCH}'.")

        ensure_clean_working_tree()

        current = read_version()
        if unfinished_release(current):
            print(
                f"v{current} was committed by an earlier run that stopped before tagging - "
                f"finishing v{current} instead of a new {args.bump_type} bump (its image is already pushed)."
            )
            changelog_entry = changelog_entry_for(current)
            if args.dry_run:
                print(
                    "\n=== DRY RUN - would push develop, merge to release, tag and create the GitHub release ==="
                )
                print(changelog_entry)
                return
            publish(current, changelog_entry)
            print()
            print(f"Released v{current}.")
            return

        run_tests()
        # The suite takes minutes; an edit made meanwhile would otherwise
        # stop the release after its commit, at `git checkout release`.
        if git_status_porcelain().strip():
            raise ReleaseError(
                "Files changed while the tests ran:\n"
                + git_status_porcelain()
                + "\nCommit or stash them, then re-run."
            )

        new_version = bump_version(current, args.bump_type)

        last_tag = get_last_tag()
        subjects = collect_commit_subjects(last_tag)
        categorized = categorize_commits(subjects)

        if args.dry_run:
            dry_run_report(args.bump_type, current, new_version, categorized)
            return

        env = parse_env_file(ENV_FILE)
        registry = env.get("DOCKER_REGISTRY")
        if not registry:
            raise ReleaseError(f"DOCKER_REGISTRY is not set in {ENV_FILE}")

        changelog_entry = build_changelog_entry(new_version, categorized)
        VERSION_FILE.write_text(new_version + "\n")
        existing_changelog = CHANGELOG_FILE.read_text() if CHANGELOG_FILE.exists() else "# Changelog\n\n"
        header, _, rest = existing_changelog.partition("\n\n")
        CHANGELOG_FILE.write_text(f"{header}\n\n{changelog_entry}\n{rest}".rstrip() + "\n")

        try:
            ensure_buildx_builder()
            docker_login(env, registry)
            buildx_build(registry, new_version)
        except ReleaseError:
            print("Build/push failed - reverting version/changelog file edits.")
            restore_release_files()
            raise
        prune_builder_cache()

        run(["git", "add", str(VERSION_FILE), str(CHANGELOG_FILE)])
        run(["git", "commit", "-m", f"Release v{new_version}"])
        publish(new_version, changelog_entry)

        print()
        print(f"Released v{new_version}.")
    except ReleaseError as exc:
        print(f"\nRelease aborted: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
