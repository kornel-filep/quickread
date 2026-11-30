#!/bin/sh
# Pull-request agent stacks (specs/017-pr-agent-stacks/contracts/pr-stack.md). Needs AWS credentials and tofu.
#   pr_stack.sh up <N>     deploy infra/pr for pull request N (needs build/agent.zip from make build); outputs to build/pr-stack.json
#   pr_stack.sh down <N>   destroy it, its runtime's log groups and its state; exit 1 (state kept for the sweeper) on failure
#   pr_stack.sh sweep      destroy stacks and clear locks older than SWEEP_HOURS (default 2); exit 1 on any leftover
set -eu
cd "$(dirname "$0")/.."
REGION=eu-central-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="quickread-tofu-state-$ACCOUNT"
PREFIX=quickread/pr
export AWS_REGION=$REGION AWS_DEFAULT_REGION=$REGION

number() { # number <value>: a pull request number, or exit
  case "$1" in '' | *[!0-9]*) echo "not a pull request number: '$1'" >&2; exit 2 ;; esac
}

init() { # init <N>: this PR's state, apart from production's, CI's and the QA dashboard's
  mkdir -p build
  sed "s/<account-id>/$ACCOUNT/" infra/backend.hcl.example > build/pr-backend.hcl
  tofu -chdir=infra/pr init -input=false -reconfigure -backend-config=../../build/pr-backend.hcl \
    -backend-config="key=$PREFIX/$1.tfstate" >/dev/null
}

up() {
  number "$1"
  [ -f build/agent.zip ] || { echo "build/agent.zip missing: run make build first" >&2; exit 1; }
  rm -f build/articles.zip && (cd evals && zip -qX ../build/articles.zip articles.py golden/summaries.jsonl golden/ranking.jsonl golden/redteam.jsonl)
  init "$1"
  tofu -chdir=infra/pr apply -input=false -auto-approve -lock-timeout=10m -var "pr=$1"
  tofu -chdir=infra/pr output -json | python3 -c 'import json,sys; print(json.dumps({k: v["value"] for k, v in json.load(sys.stdin).items()}, indent=2))' > build/pr-stack.json
  echo "stack quickread_pr_$1_agents is up (build/pr-stack.json)"
}

has_state() { aws s3api head-object --bucket "$BUCKET" --key "$PREFIX/$1.tfstate" >/dev/null 2>&1; }

runtime_logs() { # the runtime creates these itself, so they are not in the state
  aws logs describe-log-groups --log-group-name-prefix "/aws/bedrock-agentcore/runtimes/quickread_pr_$1_agents-" \
    --query 'logGroups[].logGroupName' --output text | tr '\t' '\n' | grep . || true
}

down() {
  number "$1"
  if has_state "$1"; then
    mkdir -p build && touch build/agent.zip build/articles.zip # destroy reads the zips' paths, not their content
    init "$1"
    tofu -chdir=infra/pr destroy -input=false -auto-approve -lock-timeout=10m -var "pr=$1"
    aws s3 rm --quiet "s3://$BUCKET/$PREFIX/$1.tfstate"
  fi
  for g in $(runtime_logs "$1"); do aws logs delete-log-group --log-group-name "$g"; done
  echo "stack quickread_pr_$1_agents is gone"
}

sweep() {
  hours=${SWEEP_HOURS:-2}
  cutoff=$(python3 -c "import datetime as d; print((d.datetime.now(d.UTC) - d.timedelta(hours=$hours)).strftime('%Y-%m-%dT%H:%M:%S'))")
  failed=0
  aws s3api list-objects-v2 --bucket "$BUCKET" --prefix "$PREFIX/" --query 'Contents[].[Key,LastModified]' --output text > build/pr-states.txt
  # locks of killed runs first, so the destroys below can take them
  awk -v c="$cutoff" '$1 ~ /\.tflock$/ && $2 < c {print $1}' build/pr-states.txt | while read -r key; do
    echo "removing stale lock $key"; aws s3 rm --quiet "s3://$BUCKET/$key"
  done
  awk -v c="$cutoff" '$1 ~ /\.tfstate$/ && $2 < c {print $1}' build/pr-states.txt | sed "s#^$PREFIX/##; s#\.tfstate\$##" > build/pr-old.txt
  while read -r n; do
    echo "sweeping stack $n"
    (down "$n" </dev/null) || { echo "::error::could not destroy the stack of PR $n"; failed=1; }
  done < build/pr-old.txt
  live=$(aws s3api list-objects-v2 --bucket "$BUCKET" --prefix "$PREFIX/" --query 'Contents[].Key' --output text |
    tr '\t' '\n' | sed -n "s#^$PREFIX/\([0-9]*\)\.tfstate\(\.tflock\)\{0,1\}\$#\1#p" | sort -u | tr '\n' ' ')
  # log groups of runtimes whose stack is gone
  for g in $(aws logs describe-log-groups --log-group-name-prefix /aws/bedrock-agentcore/runtimes/quickread_pr_ \
    --query "logGroups[].logGroupName" --output text | tr "\t" "\n" | grep . || true); do
    n=$(echo "$g" | sed 's#.*/quickread_pr_\([0-9]*\)_agents-.*#\1#')
    case " $live " in *" $n "*) ;; *) echo "deleting orphaned $g"; aws logs delete-log-group --log-group-name "$g" ;; esac
  done
  # anything still tagged as a pull-request resource without a state or lock behind it is a leak: name it, fail
  leftovers=$(
    # shellcheck disable=SC2016 # backticks are JMESPath literals, not shell
    aws resourcegroupstaggingapi get-resources --tag-filters Key=Project,Values=quickread-pr \
      --query 'ResourceTagMappingList[].[ResourceARN, Tags[?Key==`PullRequest`].Value | [0]]' --output text
    # shellcheck disable=SC2016 # backticks are JMESPath literals, not shell
    aws iam list-roles --query 'Roles[?starts_with(RoleName, `quickread-pr-`)].[Arn, RoleName]' --output text |
      sed 's#\(quickread-pr-\)\([0-9]*\)-[a-z]*$#\2#'
  )
  echo "$leftovers" | while read -r arn n; do
    [ -n "$arn" ] || continue
    case " $live " in *" $n "*) ;; *) echo "::error::leftover pull-request resource without a stack: $arn (PR $n)"; echo x >> build/pr-leftovers ;; esac
  done
  [ ! -s build/pr-leftovers ] || { rm -f build/pr-leftovers; failed=1; }
  return $failed
}

case "${1:-}" in
  up) up "${2:-}" ;;
  down) down "${2:-}" ;;
  sweep) mkdir -p build && sweep ;;
  *) echo "usage: $0 up <N> | down <N> | sweep" >&2; exit 2 ;;
esac
