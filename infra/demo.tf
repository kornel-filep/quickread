# The talk deck for the audience at demo.<domain> (specs/025-demo-site): one self-contained page, public on purpose,
# from a private bucket that only this distribution can read. Same certificate and alias pattern as domain.tf.

locals {
  demo_host = "demo.${var.domain}"
}

resource "aws_s3_bucket" "demo" {
  bucket_prefix = "quickread-demo-"
  force_destroy = true # holds only the built page from demo/
}

resource "aws_s3_bucket_public_access_block" "demo" {
  bucket                  = aws_s3_bucket.demo.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_object" "demo" {
  bucket        = aws_s3_bucket.demo.id
  key           = "index.html"
  source        = "${path.module}/../demo/index.html"
  source_hash   = filemd5("${path.module}/../demo/index.html")
  content_type  = "text/html; charset=utf-8"
  cache_control = "max-age=300" # a redeploy shows within five minutes, no invalidation needed
}

resource "aws_cloudfront_origin_access_control" "demo" {
  name                              = "quickread-demo"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

data "aws_iam_policy_document" "demo" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.demo.arn}/*"]
    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.demo.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "demo" {
  bucket     = aws_s3_bucket.demo.id
  policy     = data.aws_iam_policy_document.demo.json
  depends_on = [aws_s3_bucket_public_access_block.demo]
}

resource "aws_acm_certificate" "demo" {
  provider          = aws.us_east_1
  domain_name       = local.demo_host
  validation_method = "DNS"
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "demo_validation" {
  for_each = { for o in aws_acm_certificate.demo.domain_validation_options : o.domain_name => o }
  zone_id  = data.aws_route53_zone.domain.zone_id
  name     = each.value.resource_record_name
  type     = each.value.resource_record_type
  records  = [each.value.resource_record_value]
  ttl      = 300
}

resource "aws_acm_certificate_validation" "demo" {
  provider                = aws.us_east_1
  certificate_arn         = aws_acm_certificate.demo.arn
  validation_record_fqdns = [for r in aws_route53_record.demo_validation : r.fqdn]
}

resource "aws_cloudfront_distribution" "demo" {
  enabled             = true
  comment             = "quickread talk deck"
  aliases             = [local.demo_host]
  default_root_object = "index.html"
  price_class         = "PriceClass_100"
  http_version        = "http2and3"
  is_ipv6_enabled     = true

  origin {
    origin_id                = "demo"
    domain_name              = aws_s3_bucket.demo.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.demo.id
  }

  default_cache_behavior {
    target_origin_id           = "demo"
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = "658327ea-f89d-4fab-a63d-7e88639e58f6" # Managed-CachingOptimized
    response_headers_policy_id = "67f7725c-6f97-4210-82d7-5512b31e9d03" # Managed-SecurityHeadersPolicy
  }

  # Any other path shows the deck (S3 answers 403 for a missing key when the caller cannot list the bucket).
  dynamic "custom_error_response" {
    for_each = [403, 404]
    content {
      error_code         = custom_error_response.value
      response_code      = 200
      response_page_path = "/index.html"
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate_validation.demo.certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }
}

resource "aws_route53_record" "demo" {
  for_each = toset(["A", "AAAA"])
  zone_id  = data.aws_route53_zone.domain.zone_id
  name     = local.demo_host
  type     = each.key
  alias {
    name                   = aws_cloudfront_distribution.demo.domain_name
    zone_id                = aws_cloudfront_distribution.demo.hosted_zone_id
    evaluate_target_health = false
  }
}
