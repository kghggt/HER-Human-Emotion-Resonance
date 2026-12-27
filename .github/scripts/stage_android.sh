#!/usr/bin/env bash
# Run from the repository root with an existing lightweight tag on HEAD.
set -euo pipefail
if [[ $# != 3 ]]; then
  echo "Usage: bash .github/scripts/stage_android.sh TAG SIGNED_APK NOTES.md" >&2
  exit 2
fi
tag=$1
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+-(alpha|beta|rc)\.[0-9]+$ ]]
test -s "$2" && test -s "$3" || exit 1
src=$(git rev-parse HEAD)
test "$(git rev-parse "refs/tags/$tag")" = "$src"
test "$(git ls-remote origin "refs/tags/$tag" | cut -f1)" = "$src"
branch="refs/heads/publish/android-$tag"
test -z "$(git ls-remote origin "$branch")"
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
workflow=.github/workflows/android-release.yml
apk="HER-${tag#v}-arm64.apk"
git show "$src:$workflow" > "$dir/workflow.yml"
cp -- "$2" "$dir/$apk"
cp -- "$3" "$dir/NOTES.md"
echo "$src" > "$dir/SOURCE"
(cd "$dir" && sha256sum "$apk" > SHA256SUMS.txt)
export GIT_INDEX_FILE="$dir/index"
git read-tree --empty
stage_file() {
  local oid
  oid=$(git hash-object -w "$dir/$1")
  git update-index --add --cacheinfo "100644,$oid,$2"
}
stage_file workflow.yml "$workflow"
for f in "$apk" NOTES.md SOURCE SHA256SUMS.txt; do stage_file "$f" "$f"; done
ref=$(git commit-tree "$(git write-tree)" -m "release: stage $tag for Android")
git push --force-with-lease="$branch:" origin "$ref:$branch"
echo "After checking the published assets, remove only this staging ref:"
printf 'git push --force-with-lease=%s:%s origin :%s\n' "$branch" "$ref" "$branch"
