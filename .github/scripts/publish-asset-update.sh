#!/usr/bin/env bash
set -euo pipefail

artifact=$1
branch=codex/update-upstream-assets
ref="refs/heads/$branch"
title='Update upstream assets'
bot='github-actions[bot]'
bot_email='41898282+github-actions[bot]@users.noreply.github.com'

base_commit=$(git ls-remote --exit-code origin "refs/heads/$BASE_BRANCH" | cut -f1)
if [[ "$base_commit" != "$(git rev-parse HEAD)" ]]; then
  echo 'The base branch changed during verification. Run the workflow again.' >&2
  exit 1
fi

open_prs=$(gh api --method GET "repos/$GITHUB_REPOSITORY/pulls" \
  -f state=open -f base="$BASE_BRANCH" -f head="$GITHUB_REPOSITORY_OWNER:$branch")
if jq -e --arg bot "$bot" 'any(.[]; .user.login != $bot)' <<< "$open_prs" > /dev/null; then
  echo 'The update branch is in use by a pull request from another author.' >&2
  exit 1
fi
pr_number=$(jq -r 'first(.[]).number // empty' <<< "$open_prs")
remote_head=$(git ls-remote origin "$ref" | cut -f1)
if [[ -n "$remote_head" ]]; then
  git fetch --no-tags --depth=2 origin "$ref"
  if [[ "$(git rev-parse FETCH_HEAD)" != "$remote_head" ||
        "$(git show -s --format='%ae%n%s' FETCH_HEAD)" != "$bot_email"$'\n'"$title" ]]; then
    echo 'The update branch changed or its last commit was not created by this workflow.' >&2
    exit 1
  fi
fi

git apply --index -- "$artifact/assets.patch"
git diff --cached --check
if [[ -z "$remote_head" ||
      "$(git show -s --format='%P %T' "$remote_head")" != "$base_commit $(git write-tree)" ]]; then
  git -c "user.name=$bot" -c "user.email=$bot_email" commit -m "$title"
  git push "--force-with-lease=$ref:$remote_head" origin "HEAD:$ref"
elif [[ -n "$pr_number" ]]; then
  echo "Pull request #$pr_number already contains the verified update." >> "$GITHUB_STEP_SUMMARY"
  exit 0
fi

summary="$artifact/summary.md"
if [[ "$RIME_CHECK" == success ]]; then
  printf '\nWindows Rime compilation and candidate checks passed.\n' >> "$summary"
fi
printf '\n[Workflow run](%s/%s/actions/runs/%s)\n' \
  "$GITHUB_SERVER_URL" "$GITHUB_REPOSITORY" "$GITHUB_RUN_ID" >> "$summary"
if [[ -n "$pr_number" ]]; then
  gh api --method PATCH "repos/$GITHUB_REPOSITORY/pulls/$pr_number" \
    -F "body=@$summary" --jq .html_url
else
  gh pr create --base "$BASE_BRANCH" --head "$branch" --title "$title" --body-file "$summary"
fi
