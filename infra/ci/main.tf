# The identity GitHub Actions deploys with (specs/005-deploy-on-merge). Applied by hand from Kornel's
# machine, never by the deploy itself, so a merged change cannot widen these permissions.

locals {
  account = data.aws_caller_identity.me.account_id
  arn     = "arn:aws:%s:${var.region}:${local.account}:%s"
  state   = "arn:aws:s3:::quickread-tofu-state-${local.account}"
}

data "aws_route53_zone" "domain" {
  name = var.domain
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# Named outside role/quickread-*, the only roles this role may change.
resource "aws_iam_role" "deploy" {
  name = "github-deploy-quickread"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          # The repo uses GitHub's immutable subject claim (owner and repo with their numeric ids):
          # gh api repos/kornel-filep/quickread/actions/oidc/customization/sub
          "token.actions.githubusercontent.com:sub" = "repo:kornel-filep@28757957/quickread@1472833255:ref:refs/heads/main"
        }
      }
    }]
  })
}

# Service-wide actions, but only on the resource names infra/main.tf creates: the AWS provider reads many
# APIs per resource and a missing one fails a deploy on main. IAM is listed action by action.
# shortcut: no permissions boundary, so a merged change can create a quickread-* role with more access
# than this one; add a boundary on every stack role if anyone besides Kornel can merge to main.
resource "aws_iam_role_policy" "deploy" {
  name = "deploy-quickread"
  role = aws_iam_role.deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "StateList"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = local.state
      },
      {
        Sid      = "StateObject" # the main and QA dashboard (specs/016-qa-dashboard) states and their lock files, not ci.tfstate
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = ["${local.state}/quickread/terraform.tfstate*", "${local.state}/quickread-qa/terraform.tfstate*"]
      },
      {
        # code bucket, audio digest bucket (specs/007-polly-audio-digest), canary results (specs/007-live-quality-evals),
        # quality ledger (specs/010-quality-ledger; CI also writes eval records there)
        Sid      = "Buckets"
        Effect   = "Allow"
        Action   = "s3:*"
        Resource = flatten([for b in ["code", "audio", "canary", "quality", "qa"] : ["arn:aws:s3:::quickread-${b}-*", "arn:aws:s3:::quickread-${b}-*/*"]])
      },
      {
        Sid    = "LedgerCatalog" # specs/010-quality-ledger: the Glue database and table Athena queries
        Effect = "Allow"
        Action = [
          "glue:CreateDatabase", "glue:GetDatabase", "glue:UpdateDatabase", "glue:DeleteDatabase",
          "glue:CreateTable", "glue:GetTable", "glue:GetTables", "glue:UpdateTable", "glue:DeleteTable", "glue:GetPartitions",
          "glue:GetTags", "glue:TagResource", "glue:UntagResource",
        ]
        Resource = [
          format(local.arn, "glue", "catalog"),
          format(local.arn, "glue", "database/quickread_quality"),
          format(local.arn, "glue", "table/quickread_quality/*"),
        ]
      },
      {
        Sid      = "LedgerWorkgroup" # the Athena workgroup and its saved queries
        Effect   = "Allow"
        Action   = "athena:*"
        Resource = format(local.arn, "athena", "workgroup/quickread")
      },
      {
        Sid    = "Roles"
        Effect = "Allow"
        Action = [
          "iam:GetRole", "iam:CreateRole", "iam:DeleteRole", "iam:UpdateRole", "iam:UpdateAssumeRolePolicy",
          "iam:TagRole", "iam:UntagRole", "iam:ListRoleTags",
          "iam:GetRolePolicy", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:ListRolePolicies",
          "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole",
        ]
        Resource = "arn:aws:iam::${local.account}:role/quickread-*"
      },
      {
        Sid       = "AttachAppSignalsPolicy" # the one AWS managed policy the stack attaches (specs/006-observability-evals)
        Effect    = "Allow"
        Action    = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
        Resource  = "arn:aws:iam::${local.account}:role/quickread-*"
        Condition = { ArnEquals = { "iam:PolicyARN" = "arn:aws:iam::aws:policy/CloudWatchLambdaApplicationSignalsExecutionRolePolicy" } }
      },
      {
        Sid      = "PassRoles"
        Effect   = "Allow"
        Action   = "iam:PassRole"
        Resource = "arn:aws:iam::${local.account}:role/quickread-*"
        Condition = {
          StringEquals = {
            "iam:PassedToService" = ["lambda.amazonaws.com", "bedrock-agentcore.amazonaws.com", "scheduler.amazonaws.com", "bedrock.amazonaws.com", "synthetics.amazonaws.com", "codebuild.amazonaws.com"]
          }
        }
      },
      {
        Sid    = "StackResources"
        Effect = "Allow"
        Action = [
          "dynamodb:*", "secretsmanager:*", "ses:*", "bedrock-agentcore:*", "lambda:*", "logs:*",
          "scheduler:*", "budgets:*", "resource-groups:*", "sns:*", "cloudwatch:*", "synthetics:*", "s3vectors:*",
          "codebuild:*", # the QA dashboard's eval runner (specs/016-qa-dashboard)
        ]
        Resource = [
          format(local.arn, "dynamodb", "table/quickread"),
          format(local.arn, "dynamodb", "table/quickread/*"),
          format(local.arn, "secretsmanager", "secret:quickread/*"),
          format(local.arn, "ses", "identity/*"),
          format(local.arn, "bedrock-agentcore", "*"),
          format(local.arn, "lambda", "function:quickread-*"),
          format(local.arn, "logs", "log-group:/aws/lambda/quickread-*"),
          format(local.arn, "logs", "log-group:/aws/bedrock/quickread/*"),
          format(local.arn, "sns", "quickread-*"),
          format(local.arn, "cloudwatch", "alarm:quickread-*"),
          "arn:aws:cloudwatch::${local.account}:dashboard/quickread",
          format(local.arn, "scheduler", "schedule/default/quickread-*"),
          "arn:aws:budgets::${local.account}:budget/quickread-*",
          format(local.arn, "resource-groups", "group/quickread"),
          format(local.arn, "s3vectors", "bucket/quickread-memory"),
          format(local.arn, "s3vectors", "bucket/quickread-memory/*"),
          format(local.arn, "synthetics", "canary:quickread-*"),
          # Synthetics creates the canary's function, code layer and log group with the caller's rights
          format(local.arn, "lambda", "function:cwsyn-quickread-*"),
          format(local.arn, "lambda", "layer:cwsyn-quickread-*"),
          format(local.arn, "logs", "log-group:/aws/lambda/cwsyn-quickread-*"),
          format(local.arn, "codebuild", "project/quickread-*"),
          format(local.arn, "logs", "log-group:/aws/codebuild/quickread-*"),
        ]
      },
      {
        Sid      = "SyntheticsAccount" # specs/007-live-quality-evals; from AWS's CloudWatchSyntheticsFullAccess
        Effect   = "Allow"
        Action   = ["synthetics:DescribeRuntimeVersions", "s3:ListAllMyBuckets", "s3:GetBucketLocation"]
        Resource = "*"
      },
      {
        # CreateCanary has Lambda read AWS's runtime library with the caller's rights (.specify/bugs/synthetics-library-access)
        Sid      = "SyntheticsLibrary"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:GetObjectVersion"]
        Resource = "arn:aws:s3:::aws-synthetics-library-*"
      },
      {
        Sid       = "SyntheticsLibraryKms" # same as CloudWatchSyntheticsFullAccess: decrypt only through S3
        Effect    = "Allow"
        Action    = "kms:Decrypt"
        Resource  = "arn:aws:kms:*:*:key/*"
        Condition = { StringLike = { "kms:ViaService" = "s3.${var.region}.amazonaws.com" } }
      },
      {
        Sid    = "SyntheticsRuntimeLayers" # the AWS-published runtime layers a canary is built on
        Effect = "Allow"
        Action = "lambda:GetLayerVersion"
        Resource = [
          "arn:aws:lambda:${var.region}:*:layer:Synthetics:*",
          "arn:aws:lambda:${var.region}:*:layer:Synthetics_Selenium:*",
          "arn:aws:lambda:${var.region}:*:layer:AWS-CW-Synthetics*:*",
        ]
      },
      {
        # awscc creates the SLOs through the Cloud Control API, which then calls Application Signals with these rights
        Sid      = "CloudControl"
        Effect   = "Allow"
        Action   = ["cloudformation:CreateResource", "cloudformation:GetResource", "cloudformation:UpdateResource", "cloudformation:DeleteResource", "cloudformation:GetResourceRequestStatus", "cloudformation:ListResources"]
        Resource = "*"
      },
      {
        Sid      = "ServiceLevelObjectives"
        Effect   = "Allow"
        Action   = ["application-signals:*"]
        Resource = format(local.arn, "application-signals", "slo/quickread-*")
      },
      {
        Sid      = "ServiceLevelObjectivesAccount" # listing, create (may not take a resource ARN) and its metric check
        Effect   = "Allow"
        Action   = ["application-signals:ListServiceLevelObjectives", "application-signals:CreateServiceLevelObjective", "cloudwatch:GetMetricData"]
        Resource = "*"
      },
      {
        Sid      = "DescribeLogGroups" # account-level API the log group resource uses to read itself
        Effect   = "Allow"
        Action   = "logs:DescribeLogGroups"
        Resource = format(local.arn, "logs", "log-group:*")
      },
      {
        Sid    = "AccountObservabilitySettings" # Transaction Search and model invocation logging have no resource ARN
        Effect = "Allow"
        Action = [
          "xray:GetTraceSegmentDestination", "xray:UpdateTraceSegmentDestination", "xray:GetIndexingRules", "xray:UpdateIndexingRule",
          "logs:PutResourcePolicy", "logs:DescribeResourcePolicies", "logs:DeleteResourcePolicy",
          "bedrock:GetModelInvocationLoggingConfiguration", "bedrock:PutModelInvocationLoggingConfiguration",
          "bedrock:DeleteModelInvocationLoggingConfiguration",
        ]
        Resource = "*"
      },
      {
        # UpdateTraceSegmentDestination creates and configures these two AWS-named log groups with the caller's rights
        # (the action list is AWS's own, docs "Enable transaction search" > Prerequisites)
        Sid    = "TransactionSearchLogGroups"
        Effect = "Allow"
        Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutRetentionPolicy"]
        Resource = flatten([for g in ["aws/spans", "/aws/application-signals/data"] : [
          format(local.arn, "logs", "log-group:${g}"),
          format(local.arn, "logs", "log-group:${g}:*"),
        ]])
      },
      {
        # Enabling Transaction Search also starts Application Signals discovery (AWS's prerequisites list these):
        # the service-linked role and its CloudTrail channel are AWS-owned and fixed by name.
        Sid      = "TransactionSearchAppSignals"
        Effect   = "Allow"
        Action   = ["application-signals:StartDiscovery"]
        Resource = "*"
      },
      {
        Sid       = "AppSignalsServiceLinkedRole"
        Effect    = "Allow"
        Action    = ["iam:CreateServiceLinkedRole", "iam:GetRole"]
        Resource  = "arn:aws:iam::${local.account}:role/aws-service-role/application-signals.cloudwatch.amazonaws.com/AWSServiceRoleForCloudWatchApplicationSignals"
        Condition = { StringLikeIfExists = { "iam:AWSServiceName" = "application-signals.cloudwatch.amazonaws.com" } }
      },
      {
        Sid      = "AppSignalsCloudTrailChannel"
        Effect   = "Allow"
        Action   = ["cloudtrail:CreateServiceLinkedChannel"]
        Resource = "arn:aws:cloudtrail:${var.region}:${local.account}:channel/aws-service-channel/application-signals/*"
      },
      {
        Sid      = "AdotLayer" # the AWS-published ADOT layer the Lambdas use
        Effect   = "Allow"
        Action   = "lambda:GetLayerVersion"
        Resource = "arn:aws:lambda:${var.region}:615299751070:layer:AWSOpenTelemetryDistroPython:*"
      },
      {
        Sid    = "Guardrail" # specs/007-bedrock-guardrails; STANDARD tier also needs the EU guardrail profile
        Effect = "Allow"
        Action = [
          "bedrock:CreateGuardrail", "bedrock:UpdateGuardrail", "bedrock:DeleteGuardrail", "bedrock:GetGuardrail",
          "bedrock:ListGuardrails", "bedrock:TagResource", "bedrock:UntagResource", "bedrock:ListTagsForResource",
        ]
        Resource = [format(local.arn, "bedrock", "guardrail/*"), format(local.arn, "bedrock", "guardrail-profile/eu.guardrail.v1:0")]
      },
      {
        Sid    = "LiveEvals" # make eval-live --publish after a deploy (job eval-live, opt-in)
        Effect = "Allow"
        Action = ["bedrock:InvokeModel"]
        Resource = [
          "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
          "arn:aws:bedrock:*::foundation-model/amazon.titan-embed-text-v2:0", # dedup and recall evals (specs/007-semantic-memory)
          format(local.arn, "bedrock", "inference-profile/*"),
        ]
      },
      {
        Sid      = "DomainCertificate" # specs/009-custom-domain: CloudFront's certificate lives in us-east-1
        Effect   = "Allow"
        Action   = "acm:*"
        Resource = "arn:aws:acm:us-east-1:${local.account}:certificate/*"
      },
      {
        Sid      = "DomainCertificateRequest" # RequestCertificate and ListCertificates take no resource ARN
        Effect   = "Allow"
        Action   = ["acm:RequestCertificate", "acm:ListCertificates"]
        Resource = "*"
      },
      {
        Sid      = "DomainDistribution"
        Effect   = "Allow"
        Action   = "cloudfront:*"
        Resource = "arn:aws:cloudfront::${local.account}:distribution/*"
      },
      {
        Sid      = "DomainRecords" # only the registrar-created zone of var.domain
        Effect   = "Allow"
        Action   = ["route53:GetHostedZone", "route53:ListResourceRecordSets", "route53:ChangeResourceRecordSets", "route53:ListTagsForResource"]
        Resource = data.aws_route53_zone.domain.arn
      },
      {
        Sid      = "DomainLookup" # the zone data source lists zones; record changes are polled until INSYNC
        Effect   = "Allow"
        Action   = ["route53:ListHostedZones", "route53:ListHostedZonesByName", "route53:GetChange"]
        Resource = "*"
      },
      {
        Sid       = "EvalMetrics"
        Effect    = "Allow"
        Action    = "cloudwatch:PutMetricData"
        Resource  = "*"
        Condition = { StringEquals = { "cloudwatch:namespace" = "QuickRead/Evals" } }
      },
    ]
  })
}

# The pull-request eval gate (specs/014-eval-gate-redteam). A pull request can edit its own workflow, so this role,
# not the workflow, is the boundary: it can call the models and the guardrail and write its own ledger records, and
# nothing else (no state, secrets, deploy, or the baseline, which lives in the repository).
resource "aws_iam_role" "evals" {
  name = "github-evals-quickread"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          # pull requests from branches of this repo; forks get no OIDC token
          "token.actions.githubusercontent.com:sub" = "repo:kornel-filep@28757957/quickread@1472833255:pull_request"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "evals" {
  name = "evals-quickread"
  role = aws_iam_role.evals.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "Models" # agents (Nova 2 Lite), judge (Nova Pro), embeddings for dedup and recall
        Effect = "Allow"
        Action = "bedrock:InvokeModel"
        Resource = [
          "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
          "arn:aws:bedrock:*::foundation-model/amazon.titan-embed-text-v2:0",
          format(local.arn, "bedrock", "inference-profile/*"),
        ]
      },
      {
        Sid      = "Guardrail" # the deployed guardrail and its EU profile in each region it routes to
        Effect   = "Allow"
        Action   = "bedrock:ApplyGuardrail"
        Resource = [format(local.arn, "bedrock", "guardrail/*"), "arn:aws:bedrock:*:${local.account}:guardrail-profile/eu.guardrail.v1:0"]
      },
      {
        Sid      = "FindGuardrail" # the job looks the id up by name; ListGuardrails takes no resource ARN
        Effect   = "Allow"
        Action   = "bedrock:ListGuardrails"
        Resource = "*"
      },
      {
        Sid      = "LedgerRecords" # specs/010-quality-ledger: only the two suites the gate writes
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = [for s in ["golden_pr", "redteam"] : "arn:aws:s3:::quickread-quality-${local.account}/ledger/suite=${s}/*"]
      },
    ]
  })
}
