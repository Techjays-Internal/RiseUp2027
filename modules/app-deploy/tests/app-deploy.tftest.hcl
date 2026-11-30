# terraform test for the app-deploy module: mocked AWS, no cloud account.
#   cd modules/app-deploy && terraform init -backend=false && terraform test

mock_provider "aws" {}

variables {
  name               = "bos-test"
  ssm_prefix         = "/bos-test"
  other_env_prefixes = ["/bos-other", "/bos-third"]
  region             = "us-east-1"
  artifacts_bucket   = "bos-test-artifacts-000000000000"
}

run "preflight_is_default_and_checks_isolation" {
  command = plan

  assert {
    condition     = jsondecode(aws_ssm_document.app.content).parameters.action.default == "preflight"
    error_message = "The safe, read-only action must be the default."
  }
  assert {
    condition     = strcontains(aws_ssm_document.app.content, "OTHERS='/bos-other /bos-third'") && strcontains(aws_ssm_document.app.content, "AccessDenied")
    error_message = "Preflight must prove the host cannot read any of the other environments' parameters."
  }
  assert {
    condition     = contains(jsondecode(aws_ssm_document.app.content).mainSteps[0].inputs.runCommand, "bash \"$BOS_SH\" </dev/null; BOS_RC=$?; rm -f \"$BOS_SH\"; exit $BOS_RC") && !strcontains(aws_ssm_document.app.content, "bash <<")
    error_message = "The script must run under bash from a file with stdin from /dev/null: fed on stdin, a command that reads stdin ends it early with a false Success (D69)."
  }
}

run "refuses_foreign_prefix" {
  command = plan
  variables {
    ssm_prefix = "/somewhere-else"
  }
  expect_failures = [var.ssm_prefix]
}

run "refuses_own_prefix_as_other" {
  command = plan
  variables {
    other_env_prefixes = ["/bos-test"]
  }
  expect_failures = [var.other_env_prefixes]
}

run "deploy_is_safe_for_the_sandbox" {
  command = plan

  assert {
    condition     = jsondecode(aws_ssm_document.app.content).parameters.release.allowedPattern == "^(none|r-[0-9]{8}-[0-9a-f]{8})$"
    error_message = "The release id must be validated by SSM before the script runs."
  }
  assert {
    condition     = strcontains(aws_ssm_document.app.content, "sha256sum --check --strict SHA256SUMS")
    error_message = "A release bundle must be verified before it is unpacked."
  }
  assert {
    condition     = strcontains(aws_ssm_document.app.content, "../local/docker-compose.sandbox.yml")
    error_message = "The sandbox Compose overlay (reader and worker off) must be in COMPOSE_FILE."
  }
  assert {
    condition     = strcontains(aws_ssm_document.app.content, "salesops-(reader|worker)")
    error_message = "The deploy must stop if the Gmail reader or the worker runs anyway."
  }
  assert {
    condition     = length(regexall("[{][{]", aws_ssm_document.app.content)) == 2
    error_message = "Only {{ action }} and {{ release }} may use double braces: SSM reads any other as a parameter."
  }
}

run "seed_gets_plain_addresses_through_sudo" {
  command = plan

  assert {
    condition     = !strcontains(aws_ssm_document.app.content, "urls='addr()") && strcontains(aws_ssm_document.app.content, "MEM=$(addr memory)")
    error_message = "Container addresses must be resolved as root: sudo -i expands $1 in shell code passed through it (D67)."
  }
}

run "without_registry_the_host_builds" {
  command = plan

  assert {
    condition     = strcontains(aws_ssm_document.app.content, "REGISTRY=''") && strcontains(aws_ssm_document.app.content, "up -d --build --remove-orphans --wait")
    error_message = "Without a registry the host builds the images itself (D58)."
  }
}

run "with_registry_the_host_pulls_and_never_builds" {
  command = plan
  variables {
    registry          = "000000000000.dkr.ecr.us-east-1.amazonaws.com"
    repository_prefix = "bos-test"
  }

  assert {
    condition     = strcontains(aws_ssm_document.app.content, "REGISTRY='000000000000.dkr.ecr.us-east-1.amazonaws.com'") && strcontains(aws_ssm_document.app.content, "IMAGES='memory brain salesops mission-control'")
    error_message = "The registry and the images to pull must reach the script."
  }
  assert {
    condition     = strcontains(aws_ssm_document.app.content, "up -d --no-build --remove-orphans --wait") && strcontains(aws_ssm_document.app.content, "docker tag '$REGISTRY/$REPO_PREFIX/$img:$RELEASE' 'bos-v15-$img:v1.5'")
    error_message = "With a registry the host pulls the release's images by id and starts them under BOS's own names, without building."
  }
  assert {
    condition     = strcontains(aws_ssm_document.app.content, "grep -qx 'VITE_ANALYTICS_ENABLED=false' .env")
    error_message = "The host must refuse images built with other build values than its own."
  }
  assert {
    condition     = strcontains(aws_ssm_document.app.content, "make app-deploy-test RELEASE=$prev")
    error_message = "A failed deploy must name the release to roll back to."
  }
  assert {
    condition     = length(regexall("[{][{]", aws_ssm_document.app.content)) == 2
    error_message = "Only {{ action }} and {{ release }} may use double braces."
  }
}

run "registry_needs_its_prefix" {
  command = plan
  variables {
    registry = "000000000000.dkr.ecr.us-east-1.amazonaws.com"
  }
  expect_failures = [aws_ssm_document.app]
}
