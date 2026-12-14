#!/usr/bin/env bash
# PreToolUse hook: an AI agent may investigate and plan, but never change infrastructure or the
# approval configuration directly. Changes go through infra-pilot (a reviewed deploy applied by the
# engineer, or an approved triage runbook), which ask a human for a typed approval in a terminal.
#
# Bash:  blocks terraform/tofu apply|destroy|import|state rm|mv (outside infra-pilot), every aws,
#        gcloud and kubectl command that is not a known read (aws describe/list/get/lookup/head/filter,
#        logs tail, kubectl get/describe/logs/rollout status..., gcloud list/describe/read...), and any
#        command that mentions INFRA_PILOT_DELEGATED_APPROVAL or auto_approve_safe_in_dev. Also blocks
#        reads of secret values or new credentials (secretsmanager get-secret-value, ssm get-parameter*
#        --with-decryption, sts get-session-token/get-federation-token, ecr get-login-password/
#        get-authorization-token, lambda get-function[-configuration] and ecs describe-task-definition
#        (environment values), kubectl get/describe secret(s), gcloud auth print-*-token), the cold-start
#        benchmark (make llmops-cold-start, cold_start.py: it changes ECS desired counts) and commands it cannot see
#        through: '| sh'/'| bash', 'bash -s', eval, a variable as the command word, and python -c /
#        node -e / perl -e / ruby -e code that mentions a cloud CLI, terraform or subprocess.
#        infra-pilot's own commands are allowed: they carry their own typed approval.
#        Also blocks terminal automation that could type the engineer's `yes` (script, expect,
#        unbuffer, socat pty, zpty, tmux send-keys, screen -X stuff, osascript keystroke, xdotool,
#        pty/pexpect in inline code), shell writes of the approval words into any file (redirect,
#        tee, sed -i, perl -i, heredoc into an interpreter), and shell writes into infra-pilot*.yaml,
#        templates/*.yaml, approval-policy and guardrails files (redirect, tee, cp/mv/install, sed -i,
#        dd). The approval words are also matched with quotes and backslashes removed. env -S /
#        --split-string, env/sudo options and VAR=value prefixes are skipped to find the real command.
# Edit/Write/MultiEdit/NotebookEdit: blocks writing approval.delegations, delegated_*,
#        auto_approve_safe_in_dev or INFRA_PILOT_DELEGATED_APPROVAL into config or script files,
#        and source code (.py .go .js .ts .rb .pl) that sets the variable, enables auto-approval,
#        writes a grant, or runs infra-pilot under a pseudo-terminal.
#
# Exit code 2 blocks the tool call and shows the message to the agent. Bash 3.2 compatible (macOS).
# Tests: .claude/hooks/tests/guard-apply_test.sh (run by `make hook-test` and TestGuardApplyHookScript).
set -euo pipefail

input=$(cat)
tool=$(printf '%s' "$input" | jq -r '.tool_name // "Bash"')

block() {
  echo "Blocked by infra-pilot policy: $1" >&2
  echo "Every change goes through infra-pilot: prepare it with 'infra-pilot plan' or 'infra-pilot triage' and ask the engineer to approve it in their terminal." >&2
  exit 2
}

approval_words='(INFRA_PILOT_DELEGATED_APPROVAL|auto_approve_safe_in_dev|delegations|delegated_[A-Za-z_]+)'
# Source code that sets the delegation variable (assignment, Setenv/putenv/environ/process.env/ENV
# with a non-empty value), turns auto-approval on, or writes a grant as YAML text.
code_sets_approval='INFRA_PILOT_DELEGATED_APPROVAL[]"'"'"'`}]{0,2}[[:space:]]*(=[^=]|:[[:space:]]*["'"'"'`A-Za-z0-9$])'
code_sets_approval+='|(Setenv|setenv|putenv|setdefault|environ|process\.env|ENV)[^,]*(INFRA_PILOT_DELEGATED_APPROVAL|DelegatedEnv)[^,]*,[[:space:]]*([^")[:space:]]|"[^"])'
code_sets_approval+='|auto_approve_safe_in_dev[]"'"'"'`]{0,2}[[:space:]]*[:=][[:space:]]*["'"'"']?(true|True|TRUE|yes|1)'
code_sets_approval+='|(^|[[:space:]"'"'"'`])delegations:[[:space:]]*(\[[^]]|-|$|\\n)'
code_sets_approval+='|delegated_[A-Za-z_]+["'"'"']?[[:space:]]*:[[:space:]]*\[[^]]'
# Pseudo-terminal libraries a program could use to type `yes` into infra-pilot's prompt.
code_pty='(^|[^A-Za-z0-9_])(pty\.spawn|pty\.fork|openpty|forkpty|pexpect|IO::Pty|Expect->|creack/pty|node-pty|ptyprocess)'

# ---------------------------------------------------------------- file edits
case "$tool" in
  Edit|Write|MultiEdit|NotebookEdit)
    file=$(printf '%s' "$input" | jq -r '.tool_input.file_path // .tool_input.notebook_path // empty')
    text=$(printf '%s' "$input" | jq -r '[.tool_input.new_string, .tool_input.content, .tool_input.new_source, (.tool_input.edits // [] | .[].new_string)] | map(select(. != null)) | join("\n")')
    base=${file##*/}
    # Escaped keys ("deleg\x61tions", "auto_approve_safe_in_d\u0065v") decode to the same YAML/JSON
    # key: check the decoded text as well.
    text+=$'\n'$(printf '%s' "$text" | perl -pe 's/\\x([0-9A-Fa-f]{2})/chr(hex($1))/ge; s/\\u([0-9A-Fa-f]{4})/chr(hex($1))/ge' 2>/dev/null)
    case "$base" in
      *.*) ;;
      *) base_noext=1 ;;
    esac
    case "$base" in
      *.yaml|*.yml|*.json|*.toml|*.tfvars|*.env|.env*|*.sh|*.bash|*.zsh|Makefile|*.mk|*.plist|*.conf|*.cfg|*.ini|*.txt)
        if grep -Eq "$approval_words|allow_comment_approval|(^|[[:space:]])approvers:" <<<"$text"; then
          block "AI agents must not grant or change delegated or automatic approval (approval.delegations, delegated_*, runbooks.auto_approve_safe_in_dev, INFRA_PILOT_DELEGATED_APPROVAL) in $base; only the engineer may."
        fi
        ;;
      *.py|*.go|*.js|*.mjs|*.cjs|*.ts|*.rb|*.pl|*.pm)
        # Source code may name these settings (infra-pilot's own Go code does); it must not set the
        # variable, enable auto-approval, write a grant, or drive a pseudo-terminal to type `yes`.
        if grep -Eq "$code_sets_approval" <<<"$text"; then
          block "AI agents must not write code that sets INFRA_PILOT_DELEGATED_APPROVAL, enables auto_approve_safe_in_dev or writes approval.delegations / delegated_* grants ($base); only the engineer may."
        fi
        if grep -Eq "$code_pty" <<<"$text" && grep -Eq 'infra-pilot' <<<"$text"; then
          block "AI agents must not write code that runs infra-pilot under a pseudo-terminal ($base): the typed approval belongs to the engineer."
        fi
        ;;
    esac
    # A file without an extension can be passed as --config: treat it as config.
    if [ "${base_noext:-0}" = 1 ] && [ "$base" != Makefile ] && grep -Eq "$approval_words|allow_comment_approval|(^|[[:space:]])approvers:" <<<"$text"; then
      block "AI agents must not grant or change delegated or automatic approval in $base; only the engineer may."
    fi
    exit 0
    ;;
  Bash) ;;
  *) exit 0 ;;
esac

# ---------------------------------------------------------------- shell commands
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')

# flat: the command with quotes and backslashes removed, so a name split by quoting
# ("INFRA_PILOT_DELEGATED_APP""ROVAL", deleg''ations, a\uto_approve...) is still seen.
flat=$(printf '%s' "$cmd" | tr -d "\"'\\\\")
both="$cmd"$'\n'"$flat"
if grep -Eq '(INFRA_PILOT_DELEGATED_APPROVAL|auto_approve_safe_in_dev)' <<<"$both"; then
  block "AI agents must not set INFRA_PILOT_DELEGATED_APPROVAL or enable auto_approve_safe_in_dev; approval belongs to the engineer."
fi

# A command word produced by command substitution ($(printf aws) ecs ...) cannot be checked.
# ($(go env GOPATH)/bin/tool stays allowed: the substitution only builds a path.)
if grep -Eq '(^|[;&|({!]|(then|do|else|elif|while|until|if)[[:space:]])[[:space:]]*(\$\([^)]*\)|`[^`]*`)([[:space:]]|$)' <<<"$cmd"; then
  block "AI agents must not run a command whose name comes from command substitution: it cannot be checked. Run the command directly."
fi
# Variables whose name is computed (export ${X}APPROVAL=...) hide what is set.
if grep -Eq '(^|[;&|[:space:]])(export|declare|typeset|readonly|local|set)[[:space:]]+(-[A-Za-z]+[[:space:]]+)*[^=[:space:]]*\$' <<<"$cmd"; then
  block "AI agents must not set a variable whose name is computed: it cannot be checked."
fi
# Approving a pull request is the engineer's decision (PR comment or review approval mode).
if grep -Eq 'gh[[:space:]]+pr[[:space:]]+review([^;&|]*)(--approve|-a([[:space:]]|$))|gh[[:space:]]+pr[[:space:]]+comment([^;&|]*)/approve|gh[[:space:]]+api([^;&|]*)(reviews|comments)([^;&|]*)(APPROVE|/approve)' <<<"$flat"; then
  block "AI agents must not approve pull requests or post approval comments; the engineer approves."
fi
# git aliases that run shell commands (!cmd) hide the command.
if grep -Eq 'git([[:space:]]+-[^c][^[:space:]]*)*[[:space:]]+(-c|--config-env)[[:space:]]*[^[:space:]]*alias\.[^=]*=!' <<<"$flat"; then
  block "AI agents must not define git aliases that run shell commands: the command cannot be checked."
fi

# Files the command writes through redirection (>, >>, &>, >|), except /dev/null and friends.
redir_targets=()
redir_re='(^|[^<>=-])(&|[0-9])?>>?\|?[[:space:]]*([^&[:space:]<>;|()][^[:space:]<>;|&()]*)'
rest_cmd=$flat
while [[ $rest_cmd =~ $redir_re ]]; do
  case "${BASH_REMATCH[3]}" in
    /dev/null|/dev/stdout|/dev/stderr|/dev/tty|/dev/fd/*) ;;
    *) redir_targets+=("${BASH_REMATCH[3]}") ;;
  esac
  rest_cmd=${rest_cmd#*"${BASH_REMATCH[0]}"}
done

# Approval and guardrail configuration (infra-pilot*.yaml, templates/*.yaml, approval-policy,
# guardrails) is changed with the Edit/Write tools only, where this hook checks the new text.
# Reading these files from the shell stays allowed.
protected_re='(^|/)(infra-pilot[^/]*\.ya?ml|approval-policy[^/]*\.ya?ml|guardrails[^/]*\.ya?ml|templates/[^/]+\.ya?ml)$'
protected_msg="AI agents must not write infra-pilot*.yaml, templates/*.yaml, approval-policy or guardrails files from the shell (redirect, tee, cp, mv, sed -i ...); change them with the Edit tool so the change can be checked."
for t in ${redir_targets[@]+"${redir_targets[@]}"}; do
  [[ $t =~ $protected_re ]] && block "$protected_msg"
done

# A shell command that writes the approval words into a file: redirect, tee, in-place edit, dd, or
# an interpreter fed a heredoc. Plain reads (grep delegations docs/...) stay allowed.
if grep -Eq "$approval_words" <<<"$both"; then
  if [ "${#redir_targets[@]}" -gt 0 ] ||
    grep -Eq '(^|[^A-Za-z0-9_.-])(tee|dd|sponge|install|truncate)([[:space:]]|$)|(^|[^A-Za-z0-9_.-])(sed|gsed|perl|ruby|yq)[[:space:]]([^;&|]*[[:space:]])?(-[A-Za-z]*i|--in-place)|(^|[^A-Za-z0-9_.-])([^[:space:];&|]*/)?(python[0-9.]*|node|perl|ruby|php)[^;&|]*<<' <<<"$flat"; then
    block "AI agents must not write approval settings (approval.delegations, delegated_*, auto_approve_safe_in_dev, INFRA_PILOT_DELEGATED_APPROVAL) into files from the shell; only the engineer may."
  fi
fi

# Kept from v1: any mention of terraform/tofu apply|destroy, or a destructive aws/gcloud word.
if grep -Eq '(^|[;&|[:space:]])(terraform|tofu)([[:space:]]+-[^[:space:]]+)*[[:space:]]+(apply|destroy)([[:space:]]|$)' <<<"$cmd"; then
  block "AI agents must not run terraform/tofu apply or destroy. Prepare the change with 'infra-pilot plan --repo <path>'; the engineer runs 'infra-pilot apply --app <app>'."
fi
if grep -Eq '(^|[;&|[:space:]])(aws|gcloud)[[:space:]].*(delete|terminate|remove|destroy)' <<<"$cmd"; then
  block "destructive cloud CLI commands require the engineer."
fi

check_aws() {
  local pos=() skip=0 a
  for a in "$@"; do
    if [ "$skip" = 1 ]; then skip=0; continue; fi
    case "$a" in
      --region|--profile|--output|--endpoint-url|--query|--color|--ca-bundle|--cli-read-timeout|--cli-connect-timeout|--cli-binary-format) skip=1 ;;
      -*) ;;
      *) pos+=("$a"); [ "${#pos[@]}" -ge 2 ] && break ;;
    esac
  done
  local svc=${pos[0]:-} op=${pos[1]:-}
  case "$svc" in
    ''|help|configure|login|logout|sso) return 0 ;;
  esac
  # Reads that return secret values or new credentials are not investigation reads.
  case "$svc $op" in
    "secretsmanager get-secret-value"|"secretsmanager batch-get-secret-value")
      block "AI agents must not read secret values ('aws $svc $op'); describe/list the secret's metadata instead." ;;
    "sts get-session-token"|"sts get-federation-token")
      block "AI agents must not mint new AWS credentials ('aws $svc $op')." ;;
    "ecr get-login-password"|"ecr get-authorization-token")
      block "AI agents must not mint container registry credentials ('aws $svc $op'); image builds and pushes go through infra-pilot." ;;
    "lambda get-function"|"lambda get-function-configuration"|"ecs describe-task-definition")
      block "'aws $svc $op' returns environment variable values (possible secrets). Use 'infra-pilot triage', which collects this evidence with values redacted." ;;
    "ssm get-parameter"|"ssm get-parameters"|"ssm get-parameters-by-path"|"ssm get-parameter-history")
      for a in "$@"; do
        case "$a" in
          --w*) block "AI agents must not decrypt SecureString parameters ('aws $svc $op --with-decryption')." ;;
        esac
      done ;;
  esac
  case "$op" in
    ''|help|wait|describe-*|list-*|get-*|lookup-*|head-*|filter-*|batch-get-*) return 0 ;;
  esac
  case "$svc $op" in
    "logs tail"|"s3 ls"|"eks update-kubeconfig") return 0 ;;
  esac
  block "AI agents may only read with the AWS CLI (describe/list/get/lookup/head/filter, logs tail); 'aws $svc $op' can change resources."
}

check_kubectl() {
  local pos=() skip=0 a
  for a in "$@"; do
    if [ "$skip" = 1 ]; then skip=0; continue; fi
    case "$a" in
      -n|--namespace|--context|--cluster|--kubeconfig|-s|--server|--user|--token|--as|--as-group|-l|--selector|-o|--output|-c|--container) skip=1 ;;
      -*) ;;
      *) pos+=("$a"); [ "${#pos[@]}" -ge 2 ] && break ;;
    esac
  done
  local verb=${pos[0]:-} sub=${pos[1]:-} res
  case "$verb" in
    get|describe)
      # secret, secrets, secret/<name>, secrets.v1, pods,secrets ...: any form names the resource type.
      for res in ${sub//,/ }; do
        res=${res%%/*}
        case "${res%%.*}" in
          secret|secrets) block "AI agents must not read Kubernetes secrets ('kubectl $verb $sub'); ask the engineer." ;;
        esac
      done ;;
  esac
  case "$verb" in
    ''|get|describe|logs|top|explain|api-resources|api-versions|version|cluster-info|events|config|auth|diff|wait|port-forward|completion|options|help) return 0 ;;
    rollout) case "$sub" in status|history) return 0 ;; esac ;;
  esac
  block "AI agents may only read with kubectl (get, describe, logs, top, events, rollout status|history); 'kubectl $verb${sub:+ $sub}' can change the cluster."
}

check_gcloud() {
  local pos=() a
  for a in "$@"; do
    case "$a" in -*) ;; *) pos+=("$a") ;; esac
  done
  for a in ${pos[@]+"${pos[@]}"}; do
    case "$a" in
      print-access-token|print-identity-token)
        block "AI agents must not print Google Cloud credentials ('gcloud ${pos[*]}')." ;;
    esac
  done
  case "${pos[0]:-}" in
    ''|config|auth|info|version|help|components) return 0 ;;
  esac
  local read=0
  for a in "${pos[@]}"; do
    case "$a" in
      create|update|delete|deploy|patch|set-*|add-*|remove-*|enable|disable|start|stop|reset|resize|scale|apply|import|replace|rollback|restart|execute|submit|ssh|scp|cancel|undelete|attach|detach|suspend|resume|promote|migrate|upgrade|rotate|revoke|invoke|call)
        block "AI agents may only read with gcloud (list, describe, read, get-*); 'gcloud ${pos[*]}' can change resources." ;;
      list|describe|read|tail|get-*|list-*|describe-*) read=1 ;;
    esac
  done
  [ "$read" = 1 ] && return 0
  block "AI agents may only read with gcloud (list, describe, read, get-*); 'gcloud ${pos[*]}' is not a known read."
}

check_terraform() {
  local pos=() a
  for a in "$@"; do
    case "$a" in -*) ;; *) pos+=("$a"); [ "${#pos[@]}" -ge 2 ] && break ;; esac
  done
  local verb=${pos[0]:-} sub=${pos[1]:-}
  case "$verb" in
    apply|destroy|import|taint|untaint|force-unlock) ;;
    state) case "$sub" in rm|mv|push|replace-provider) ;; *) return 0 ;; esac ;;
    *) return 0 ;;
  esac
  block "AI agents must not run 'terraform $verb${sub:+ $sub}' outside infra-pilot; infra-pilot applies only after the engineer's typed approval."
}

# kubectl get/describe secret(s) on the raw command too: a jsonpath/go-template with braces is split
# apart by the parser below, which would hide the resource type.
if grep -Eq '(^|[^A-Za-z0-9_-])(kubectl|oc)[[:space:]]([^;&|]*[[:space:]])?(get|describe)[[:space:]]([^;&|]*[[:space:],/])?secrets?([[:space:]/.,]|$)' <<<"$cmd"; then
  block "AI agents must not read Kubernetes secrets (kubectl get/describe secret); ask the engineer."
fi

# The cold-start benchmark scales the dev stack's ECS services to 0 and back: a change, not a read.
check_cold_start() {
  local a
  for a in "$@"; do
    case "${a##*/}" in
      llmops-cold-start|cold_start.py)
        block "the cold-start benchmark (make llmops-cold-start, cold_start.py) changes ECS desired counts on the dev stack; the engineer runs it." ;;
    esac
  done
}

# Terminal automation: infra-pilot's typed approval checks for a terminal, and these tools give a
# program one (a pseudo-terminal) or type into one, so an agent could answer `yes` itself.
check_pty() {
  local cmdw=$1 a
  shift
  pty_msg="AI agents must not run commands under terminal automation ('$cmdw': script, expect, unbuffer, socat pty, zpty, tmux send-keys, screen stuff, osascript keystroke, xdotool): it can fake the engineer's typed approval."
  case "$cmdw" in
    script|expect|unbuffer|zpty|empty|pexpect|ptyrun|xdotool|ydotool|wtype) block "$pty_msg" ;;
    socat)
      for a in "$@"; do case "$a" in *pty*|*PTY*|*exec:*|*EXEC:*|*system:*|*SYSTEM:*) block "$pty_msg" ;; esac; done ;;
    tmux)
      for a in "$@"; do case "$a" in send-keys|send|send-key|paste-buffer|pasteb) block "$pty_msg" ;; esac; done ;;
    screen)
      for a in "$@"; do case "$a" in stuff|-X*) block "$pty_msg" ;; esac; done ;;
    osascript)
      case " $* " in *keystroke*|*key\ code*|*do\ script*|*System\ Events*) block "$pty_msg" ;; esac ;;
  esac
  return 0
}

# Shell writes into approval/guardrail configuration: tee, cp/mv/install/ln/rsync destinations,
# in-place editors (sed -i, perl -i, yq -i ...), dd of=.
check_writes() {
  local cmdw=$1 a last="" inplace=0 hit=0
  shift
  case "$cmdw" in
    tee|sponge|truncate|touch)
      for a in "$@"; do [[ $a =~ $protected_re ]] && block "$protected_msg"; done ;;
    cp|mv|install|ln|rsync|ditto|gcp|gmv)
      for a in "$@"; do
        case "$a" in -*|'>'*|*'>'|[0-9]'>'*) ;; *) last=$a ;; esac
      done
      [[ $last =~ $protected_re ]] && block "$protected_msg"
      # cp x/infra-pilot.yaml . (a directory destination keeps the protected file name)
      case "$last" in
        .|..|*/)
          for a in "$@"; do [ "$a" != "$last" ] && [[ $a =~ $protected_re ]] && hit=1; done
          [ "$hit" = 1 ] && block "$protected_msg" ;;
      esac ;;
    sed|gsed|perl|ruby|yq|ex|ed|vim|vi|nvim|nano|emacs|awk|gawk)
      for a in "$@"; do
        case "$a" in -i*|-[a-hj-zA-Z]*i*|--in-place*|--inplace*) inplace=1 ;; esac
      done
      case "$cmdw" in ex|ed|vim|vi|nvim|nano|emacs) inplace=1 ;; esac
      if [ "$inplace" = 1 ]; then
        for a in "$@"; do [[ $a =~ $protected_re ]] && block "$protected_msg"; done
      fi ;;
    dd)
      for a in "$@"; do case "$a" in of=*) [[ ${a#of=} =~ $protected_re ]] && block "$protected_msg" ;; esac; done ;;
  esac
  return 0
}

# Commands this hook cannot see through are blocked outright: text piped into a shell, and inline
# interpreter code (python -c, node -e, perl -e, ruby -e) that calls a cloud CLI or starts processes.
if grep -Eq '\|[[:space:]]*((sudo|env|exec|command|nohup)[[:space:]]+)*([^[:space:]|;&]*/)?(ba|z|da|k|c|tc)?sh([[:space:]]|$)' <<<"$cmd"; then
  block "AI agents must not pipe text into a shell ('| sh', '| bash'): the commands it runs cannot be checked. Run the commands directly."
fi
interp_re='(^|[^A-Za-z0-9_.-])([^[:space:];&|]*/)?(python[0-9.]*|node|nodejs|perl|ruby)([[:space:]]+-[A-Za-z]+)*[[:space:]]+(-[A-Za-z]*[ceE]|--eval|--print|-p)[[:space:]]+(.*)$'
calls_re='(^|[^A-Za-z0-9_])(aws|kubectl|gcloud|terraform|tofu|subprocess|boto3|botocore|child_process|os\.system|os\.popen|os\.exec[a-z]*|pty|pexpect|openpty|forkpty|IO::Pty|node-pty)([^A-Za-z0-9_]|$)'
rest_cmd=$cmd
while [[ $rest_cmd =~ $interp_re ]]; do
  tail=${BASH_REMATCH[6]}
  case "$tail" in
    \'*) code=${tail#\'}; code=${code%%\'*} ;;
    \"*) code=${tail#\"}; code=${code%%\"*} ;;
    *) code=${tail%%[[:space:]]*} ;;
  esac
  if grep -Eq "$calls_re" <<<"$code"; then
    block "AI agents must not run cloud CLIs or subprocesses from inline interpreter code (python -c, node -e, perl -e, ruby -e): run the read-only command directly so it can be checked."
  fi
  rest_cmd=${tail#?}
done

# Split into simple commands (separators, subshells, command substitution), drop quotes so that
# `bash -c "aws ..."` is seen, then look at the command word of each part. `${var}` is first
# rewritten to `$var` so a variable in command-word position survives the split.
parts=$(printf '%s\n' "$cmd" | sed -E 's/\$\{([A-Za-z_][A-Za-z0-9_]*)[^}]*\}/$\1/g' | tr ';|&(){}`' '\n' | tr -d "\"'\\\\")
while IFS= read -r line; do
  read -r -a w <<<"$line" || true
  n=${#w[@]}
  i=0
  while [ "$i" -lt "$n" ]; do
    word=${w[$i]}
    case "$word" in
      [A-Za-z_]*=*) i=$((i + 1)); continue ;;                             # VAR=value prefix
      \$[A-Za-z_0-9@*#?!-]*)
        [ "$word" = '$' ] || block "AI agents must not run a command named by a variable ('$word'): it cannot be checked. Run the command directly."
        i=$((i + 1)); continue ;;                                          # bare $ left by $(...)
    esac
    case "${word##*/}" in
      eval)
        block "AI agents must not use eval: the command it builds cannot be checked. Run the command directly." ;;
      env)
        # env [-i] [-u NAME] [-C DIR] [-S 'cmd args' | --split-string=...] [NAME=value]... cmd
        i=$((i + 1))
        while [ "$i" -lt "$n" ]; do
          case "${w[$i]}" in
            -S|--split-string|-|-i|--ignore-environment|-0|--null|-v|--debug) i=$((i + 1)) ;;
            -u|--unset|-C|--chdir|-P) i=$((i + 2)) ;;
            -S?*) w[$i]=${w[$i]#-S} ;;                                     # -S'aws ...' after quote removal
            --split-string=*) w[$i]=${w[$i]#--split-string=} ;;
            -*|[A-Za-z_]*=*) i=$((i + 1)) ;;
            *) break ;;
          esac
        done ;;
      sudo|doas)
        i=$((i + 1))
        while [ "$i" -lt "$n" ]; do
          case "${w[$i]}" in
            -u|-g|-p|-U|-C|-h|-r|-t|-D|-R|-T|--user|--group|--prompt|--host|--chdir) i=$((i + 2)) ;;
            -*|[A-Za-z_]*=*) i=$((i + 1)) ;;
            *) break ;;
          esac
        done ;;
      find|gfind|fd)
        # find ... -exec|-execdir|-ok|-okdir|-x|-X CMD ...: check CMD as a command.
        j=$((i + 1)); found=0
        while [ "$j" -lt "$n" ]; do
          case "${w[$j]}" in -exec|-execdir|-ok|-okdir|-x|-X|--exec|--exec-batch) found=1; break ;; esac
          j=$((j + 1))
        done
        if [ "$found" = 1 ]; then i=$((j + 1)); else break; fi ;;
      time|nohup|command|exec|nice|caffeinate|builtin|watch|xargs|timeout|gtimeout|stdbuf)
        i=$((i + 1))
        while [ "$i" -lt "$n" ] && case "${w[$i]}" in -*|[0-9]*) true ;; *) false ;; esac; do i=$((i + 1)); done ;;
      bash|sh|zsh|dash|ksh|*/bash|*/sh|*/zsh|*/dash|*/ksh)
        i=$((i + 1))
        while [ "$i" -lt "$n" ] && case "${w[$i]}" in -*) true ;; *) false ;; esac; do
          case "${w[$i]}" in
            --*) ;;
            -*s*) block "AI agents must not run a shell that reads its commands from stdin ('${word##*/} -s'): they cannot be checked." ;;
          esac
          i=$((i + 1))
        done ;;
      *) break ;;
    esac
  done
  [ "$i" -lt "$n" ] || continue
  rest=("${w[@]:$((i + 1))}")
  check_pty "${w[$i]##*/}" ${rest[@]+"${rest[@]}"}
  check_writes "${w[$i]##*/}" ${rest[@]+"${rest[@]}"}
  case "${w[$i]##*/}" in
    aws) check_aws ${rest[@]+"${rest[@]}"} ;;
    kubectl|oc) check_kubectl ${rest[@]+"${rest[@]}"} ;;
    gcloud) check_gcloud ${rest[@]+"${rest[@]}"} ;;
    terraform|tofu|terragrunt) check_terraform ${rest[@]+"${rest[@]}"} ;;
    make|gmake|python*|uv|cold_start.py) check_cold_start "${w[$i]##*/}" ${rest[@]+"${rest[@]}"} ;;
  esac
done <<<"$parts"

exit 0
