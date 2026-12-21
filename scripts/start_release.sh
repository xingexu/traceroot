#!/bin/bash
#
# This script:
# 1. creates a new release branch `vX.Y` from origin/main, and
# 2. generates the first tag `vX.Y.0` on the minor version `vX.Y`.
#

set -e

VERSION=$1
BASE_REF=${2:-origin/main}

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo
    echo "Usage: ./scripts/start_release.sh <VERSION> [BASE_REF]"
    echo
    echo "  VERSION:         The version to release: 'vX.Y' or 'vX.Y.Z'"
    echo "  BASE_REF:        (optional) Commit/branch to base the release on."
    echo "                   For 'vX.Y', defaults to origin/main."
    echo "                   For 'vX.Y.Z', defaults to origin/main"
    echo
    exit 1
fi

# Validate version format and compute the target tag
if [[ ! "$VERSION" =~ ^v[0-9]+\.[0-9]+(\.[0-9]+)?$ ]]; then
    echo "Version should be 'vX.Y' or 'vX.Y.Z' but got $VERSION"
    false
fi

if [[ "$VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    TAG=$VERSION
else
    TAG=${VERSION}.0
fi

# Install GitHub CLI if not available
if ! command -v gh &> /dev/null; then
    if [[ $OSTYPE == "darwin"* ]]; then
        echo "Installing github cli"
        brew install gh
    elif [[ $OSTYPE == "linux-gnu" ]]; then
        type -p yum-config-manager >/dev/null || sudo yum install yum-utils
        sudo yum-config-manager --add-repo https://cli.github.com/packages/rpm/gh-cli.repo
        sudo yum -y install gh
    else
        echo "Please install github CLI: https://cli.github.com/"
        false
    fi
fi

# Check GitHub CLI version
GH_VERSION=$(gh --version | perl -pe 'if(($v)=/([0-9]+([.][0-9]+)+)/){print"$v\n";exit}$_=""')
if ! { echo "2.28.0"; echo "$GH_VERSION"; } | sort -V -C; then
    gh --version
    echo "You are running an out of date version of github cli. Please upgrade to at least v2.28.0"
    false
fi

# Fetch origin/main, and confirm that this is OK
git fetch origin
git checkout $BASE_REF

git log -1

# Use the same set of remote tags for duplicate detection and release notes.
REMOTE_REFS=$(git ls-remote --tags --refs origin)
REMOTE_TAGS=$(cut -f2 <<< "$REMOTE_REFS" | sed 's|^refs/tags/||')
if git rev-parse --verify --quiet "$TAG" >/dev/null || grep -Fqx "$TAG" <<< "$REMOTE_TAGS"; then
    echo "Tag $TAG already exists. Aborting."
    exit 1
fi

# Include the target in version order and take its immediate stable predecessor.
# Arithmetic on the version misses skipped patches and the last patch of a minor.
PREV_VERSION=$(
    printf '%s\n' "$REMOTE_TAGS" "$TAG" | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -V |
        awk -v target="$TAG" '$0 == target {print previous; exit} {previous = $0}'
)
NOTES_ARGS=()
if [[ -n "$PREV_VERSION" ]]; then
    NOTES_ARGS=(--notes-start-tag "$PREV_VERSION")
fi

if [[ "$VERSION" != "$TAG" ]]; then
    echo "Creating new release branch '$VERSION' based on the above commit."
    git checkout -b "$VERSION"
    git push origin "$VERSION"
fi
echo "Creating new tag '$TAG' on '$BASE_REF' based on the above commit."
git tag "$TAG"
git push origin "$TAG"

gh release create "$TAG" --verify-tag --generate-notes --title "$TAG" "${NOTES_ARGS[@]}"
