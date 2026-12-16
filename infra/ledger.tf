# Quality ledger (specs/010-quality-ledger): every check result kept for good as JSON Lines in S3, queried with
# Athena through a Glue table with partition projection (no crawler). The Lambdas and CI only put objects.

resource "aws_s3_bucket" "ledger" {
  bucket = "quickread-quality-${local.account}" # fixed name: CI writes eval results here without reading tofu state
}

resource "aws_s3_bucket_versioning" "ledger" {
  bucket = aws_s3_bucket.ledger.id
  versioning_configuration {
    status = "Enabled" # records are written once; versions keep an overwrite or delete recoverable
  }
}

resource "aws_s3_bucket_public_access_block" "ledger" {
  bucket                  = aws_s3_bucket.ledger.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "ledger" {
  bucket = aws_s3_bucket.ledger.id
  rule {
    id     = "athena-results" # query results are scratch; the ledger itself never expires
    status = "Enabled"
    filter {
      prefix = "athena-results/"
    }
    expiration {
      days = 30
    }
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
  }
  rule {
    id     = "learning-report"
    status = "Enabled"
    filter { prefix = "ledger/learning/" }
    expiration { days = 90 }
    noncurrent_version_expiration { noncurrent_days = 1 }
  }
  rule {
    id     = "incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_glue_catalog_database" "ledger" {
  name = "quickread_quality"
}

resource "aws_glue_catalog_table" "checks" {
  name          = "checks"
  database_name = aws_glue_catalog_database.ledger.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification          = "json"
    "projection.enabled"    = "true"
    "projection.suite.type" = "enum"
    # keep in step with quickread/ledger.py SUITES: a suite missing here is written but never queried
    "projection.suite.values"     = "podcast_check,digest_check,run,live_judge,feedback,golden_offline,golden_live,judge_agreement,golden_pr,redteam"
    "projection.dt.type"          = "date"
    "projection.dt.format"        = "yyyy-MM-dd"
    "projection.dt.range"         = "2025-01-01,NOW"
    "projection.dt.interval"      = "1"
    "projection.dt.interval.unit" = "DAYS"
    "storage.location.template"   = "s3://${aws_s3_bucket.ledger.id}/ledger/suite=$${suite}/dt=$${dt}/"
  }

  partition_keys {
    name = "suite"
    type = "string"
  }
  partition_keys {
    name = "dt"
    type = "string"
  }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.ledger.id}/ledger/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"

    ser_de_info {
      serialization_library = "org.openx.data.jsonserde.JsonSerDe"
      parameters            = { "ignore.malformed.json" = "true", "case.insensitive" = "false" } # keep metric names as written (DigestFallback)
    }

    # specs/010-quality-ledger/contracts/ledger.md
    dynamic "columns" {
      for_each = [
        ["schema", "int"], ["ts", "string"], ["day", "string"], ["subject", "string"], ["attempt", "int"],
        ["passed", "boolean"], ["score", "double"], ["codes", "array<string>"], ["detail", "string"],
        ["metrics", "map<string,double>"], ["git_sha", "string"], ["model_id", "string"], ["prompt_hash", "string"],
        ["judge_model", "string"], ["trace_id", "string"], ["source", "string"], ["op", "string"], ["bar", "double"],
      ]
      content {
        name = columns.value[0]
        type = columns.value[1]
      }
    }
  }
}

resource "aws_athena_workgroup" "ledger" {
  name          = "quickread"
  force_destroy = true # saved queries go with it; the data stays in the bucket

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = 1073741824 # 1 GB: the whole ledger is megabytes; a runaway query stops early

    result_configuration {
      output_location = "s3://${aws_s3_bucket.ledger.id}/athena-results/"
      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}

# The four trend questions of the spec (User Story 2), plus judge agreement (specs/015-judge-agreement), in the Athena console under Saved queries.
locals {
  ledger_queries = {
    first-try-pass-rate = {
      description = "Share of days whose first attempt passed, per check per week"
      query       = <<-SQL
        SELECT suite, date_trunc('week', date(day)) AS week,
               avg(CASE WHEN passed THEN 1.0 ELSE 0 END) AS first_try_pass_rate, count(*) AS runs
        FROM checks
        WHERE suite IN ('podcast_check', 'digest_check') AND attempt <= 1 -- attempt 0: never submitted, a failure
        GROUP BY 1, 2 ORDER BY 2, 1
      SQL
    }
    attempts-and-fallbacks = {
      description = "Attempts used by the digest and podcast agents, and the run's fallbacks, per day"
      query       = <<-SQL
        SELECT day,
               max(CASE WHEN suite = 'digest_check' THEN attempt END) AS digest_attempts,
               max(CASE WHEN suite = 'podcast_check' THEN attempt END) AS podcast_attempts,
               max(CASE WHEN suite = 'run' THEN metrics['DigestFallback'] END) AS digest_fallback,
               max(CASE WHEN suite = 'run' THEN metrics['PodcastFallback'] END) AS podcast_fallback
        FROM checks
        WHERE suite IN ('digest_check', 'podcast_check', 'run')
        GROUP BY 1 ORDER BY 1 DESC
      SQL
    }
    failure-mix = {
      description = "Failure codes per check per week"
      query       = <<-SQL
        SELECT suite, date_trunc('week', date(day)) AS week, code, count(*) AS failures
        FROM checks CROSS JOIN UNNEST(codes) AS t(code)
        GROUP BY 1, 2, 3 ORDER BY 2 DESC, 4 DESC
      SQL
    }
    by-version = {
      description = "Pass rate and average score per check, commit and prompt version"
      query       = <<-SQL
        SELECT suite, git_sha, prompt_hash, min(ts) AS first_seen, count(*) AS records,
               avg(CASE WHEN passed THEN 1.0 WHEN NOT passed THEN 0 END) AS pass_rate, avg(score) AS avg_score
        FROM checks
        WHERE git_sha IS NOT NULL
        GROUP BY 1, 2, 3 ORDER BY 4
      SQL
    }
    judge-agreement = {
      description = "Owner vs judge agreement per day: Cohen's kappa with its interval, confusion matrix (specs/015)"
      query       = <<-SQL
        SELECT day, ts, judge_model, prompt_hash, score AS kappa, metrics['kappa_low'] AS kappa_low,
               metrics['kappa_high'] AS kappa_high, metrics['agreement'] AS agreement, metrics['n'] AS n,
               metrics['both_up'] AS both_up, metrics['owner_up_judge_down'] AS owner_up_judge_down,
               metrics['owner_down_judge_up'] AS owner_down_judge_up, metrics['both_down'] AS both_down,
               metrics['owner_up_rate'] AS owner_up_rate, metrics['judge_up_rate'] AS judge_up_rate, detail AS note
        FROM checks
        WHERE suite = 'judge_agreement' AND subject = 'agreement'
        ORDER BY ts
      SQL
    }
  }
}

resource "aws_athena_named_query" "ledger" {
  for_each    = local.ledger_queries
  name        = each.key
  description = each.value.description
  workgroup   = aws_athena_workgroup.ledger.id
  database    = aws_glue_catalog_database.ledger.name
  query       = each.value.query
}
