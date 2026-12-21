"""Verify release note ranges without pushing refs or publishing a release."""

import os
import subprocess
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "start_release.sh"


@pytest.mark.parametrize(
    "version, previous",
    [
        ("v1.4", "v1.3.18"),
        ("v1.4.0", "v1.3.18"),
        ("v1.3.19", "v1.3.18"),
        ("v1.3.21", "v1.3.18"),
        ("v2.0", "v1.3.18"),
        ("v1.0", None),
    ],
)
def test_release_notes_start_at_previous_published_tag(tmp_path, version, previous):
    git = tmp_path / "git"
    git.write_text(
        """#!/bin/sh
case "$1" in
    rev-parse) exit 1 ;;
    ls-remote)
        for tag in v1.3.0 v1.3.9 v1.3.18 v1.3.19-rc1 v10.0.0; do
            printf 'abc\\trefs/tags/%s\\n' "$tag"
        done ;;
esac
"""
    )
    gh = tmp_path / "gh"
    gh.write_text(
        """#!/bin/sh
if [ "$1" = --version ]; then
    echo 'gh version 2.28.0'
else
    echo "$@" > release-args
fi
"""
    )
    git.chmod(0o755)
    gh.chmod(0o755)

    subprocess.run(
        ["bash", str(_SCRIPT), version],
        cwd=tmp_path,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        check=True,
    )
    args = (tmp_path / "release-args").read_text().split()
    tag = version if version.count(".") == 2 else f"{version}.0"
    assert args[:3] == ["release", "create", tag]
    if previous is None:
        assert "--notes-start-tag" not in args
    else:
        assert args[args.index("--notes-start-tag") + 1] == previous
