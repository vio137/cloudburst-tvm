#!/bin/bash
set -e
cd /workspace/cloudburst-tvm
T=$(cat /tmp/gh_token)
git add -A
git commit -q -m "$1" || echo "nothing to commit"
git push "https://x-access-token:${T}@github.com/vio137/cloudburst-tvm.git" HEAD:main
echo "pushed"
