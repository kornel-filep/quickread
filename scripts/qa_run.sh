#!/bin/sh
# One QA dashboard run in CodeBuild (specs/016-qa-dashboard/contracts/qa-api.md, run executor): the evals the owner
# picked, on the source of the deployed commit. Reports go to the QA bucket (the run page) and the quality ledger
# (the history page, source qa). Exit 0 only when every step ran and every eval met its bars.
# Env: SUITES MODEL_ID JUDGE_MODEL_ID GUARDRAIL PROMPT_CACHE [PROMPTS_KEY] [AGENTCORE] [RECOMMEND] (per run); RUNS_BUCKET
# LEDGER_BUCKET GIT_SHA [AGENTCORE_EVALUATOR_ID] [AGENTCORE_EVALUATOR_ARN] (project); CODEBUILD_BUILD_ID. PROMPTS_KEY: the
# run's edited agent prompts in the QA bucket (specs/019-prompt-experiments). PROMPT_CACHE=off: the agents run without
# prompt caching; evals/live.py reads it from the environment (specs/022). AGENTCORE=on: the live evals also score with
# AgentCore Evaluations (specs/023). RECOMMEND=<agent>:<signal>: AgentCore Optimization recommends a system prompt for
# that agent from the run's conversations (specs/024-agentcore-optimization); empty: none.
set -u
cd "$(dirname "$0")/.." || exit 1
run="s3://$RUNS_BUCKET/runs/${CODEBUILD_BUILD_ID#*:}"
uv sync --locked --quiet || exit 1
mkdir -p build
status=0

keep() { # keep <suite> <kind>: the report on the run page and in the ledger, if the eval wrote one
  [ -f "build/$2.json" ] || { status=1; return; }
  aws s3 cp --quiet "build/$2.json" "$run/$2.json" || status=1
  uv run python -m quickread.ledger "$1" "build/$2.json" qa || status=1
}

if [ "$GUARDRAIL" = on ]; then # the guardrail as deployed: the working draft of the one named quickread
  GUARDRAIL_ID=$(aws bedrock list-guardrails --query "guardrails[?name=='quickread'].id | [0]" --output text) || exit 1
  [ "$GUARDRAIL_ID" != None ] || { echo "no guardrail named quickread"; exit 1; }
  export GUARDRAIL_ID GUARDRAIL_VERSION=DRAFT
fi

set -- # the edited prompts, if any: a run never falls back to production prompts when they cannot be read
if [ -n "${PROMPTS_KEY:-}" ]; then
  aws s3 cp --quiet "s3://$RUNS_BUCKET/$PROMPTS_KEY" build/prompts.json || exit 1
  set -- --prompts build/prompts.json
fi
[ "${AGENTCORE:-off}" = on ] && set -- "$@" --agentcore
[ -n "${RECOMMEND:-}" ] && set -- "$@" --recommend "$RECOMMEND"

live=$(echo "$SUITES" | tr ',' '\n' | grep -vx offline | paste -sd, -)
if [ -n "$live" ]; then
  echo "== live evals: $live (model $MODEL_ID, judge $JUDGE_MODEL_ID, guardrail $GUARDRAIL, prompt caching ${PROMPT_CACHE:-on}, AgentCore ${AGENTCORE:-off}, recommend ${RECOMMEND:-none})"
  uv run python evals/live.py --only "$live" --report build/live.json "$@" || status=1
  keep golden_live live
  case ",$SUITES," in *,redteam,*) # one ledger record per attack too (specs/014-eval-gate-redteam)
    [ -f build/live.json ] && { uv run python -m quickread.ledger redteam build/live.json qa || status=1; } ;;
  esac
fi
case ",$SUITES," in *,offline,*)
  echo "== offline evals"
  uv run python evals/offline.py --report build/offline.json || status=1
  keep golden_offline offline
  ;;
esac
exit $status
