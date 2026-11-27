# QuickRead on its own domain (specs/009-custom-domain): the web view behind CloudFront at quickread.<domain>, and
# the digest sent from quickread@<domain> with DKIM, an aligned bounce domain and DMARC. The hosted zone was created
# by the Route 53 registrar and is only read here, never managed.

locals {
  web_host = "quickread.${var.domain}"
  web_url  = "https://${local.web_host}/"
  sender   = "quickread@${var.domain}"
}

data "aws_route53_zone" "domain" {
  name = var.domain
}

# ---------------------------------------------------------------- web view

# CloudFront takes certificates from us-east-1 only.
resource "aws_acm_certificate" "web" {
  provider          = aws.us_east_1
  domain_name       = local.web_host
  validation_method = "DNS"
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "web_validation" {
  for_each = { for o in aws_acm_certificate.web.domain_validation_options : o.domain_name => o }
  zone_id  = data.aws_route53_zone.domain.zone_id
  name     = each.value.resource_record_name
  type     = each.value.resource_record_type
  records  = [each.value.resource_record_value]
  ttl      = 300
}

resource "aws_acm_certificate_validation" "web" {
  provider                = aws.us_east_1
  certificate_arn         = aws_acm_certificate.web.arn
  validation_record_fqdns = [for r in aws_route53_record.web_validation : r.fqdn]
}

# A pass-through front door: nothing cached, every viewer header but Host (the function URL needs its own) reaches the
# app, which keeps its own sign-in, CSRF guard and security headers. The function URL stays public for old email links.
resource "aws_cloudfront_distribution" "web" {
  enabled         = true
  comment         = "quickread web view"
  aliases         = [local.web_host]
  price_class     = "PriceClass_100"
  http_version    = "http2and3"
  is_ipv6_enabled = true

  origin {
    origin_id   = "web"
    domain_name = trimsuffix(trimprefix(aws_lambda_function_url.web.function_url, "https://"), "/")
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60 # chat answers; the web Lambda's slowest response so far was 7 s
    }
  }

  default_cache_behavior {
    target_origin_id         = "web"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # Managed-CachingDisabled
    origin_request_policy_id = "b689b0a8-53d0-40ab-baf2-68738e2966ac" # Managed-AllViewerExceptHostHeader
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate_validation.web.certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }
}

resource "aws_route53_record" "web" {
  for_each = toset(["A", "AAAA"])
  zone_id  = data.aws_route53_zone.domain.zone_id
  name     = local.web_host
  type     = each.key
  alias {
    name                   = aws_cloudfront_distribution.web.domain_name
    zone_id                = aws_cloudfront_distribution.web.hosted_zone_id
    evaluate_target_health = false
  }
}

# ---------------------------------------------------------------- mail

resource "aws_sesv2_email_identity" "domain" {
  email_identity = var.domain
  dkim_signing_attributes {
    next_signing_key_length = "RSA_2048_BIT" # Easy DKIM
  }
}

resource "aws_route53_record" "dkim" {
  count   = 3 # Easy DKIM always issues three tokens
  zone_id = data.aws_route53_zone.domain.zone_id
  name    = "${aws_sesv2_email_identity.domain.dkim_signing_attributes[0].tokens[count.index]}._domainkey.${var.domain}"
  type    = "CNAME"
  records = ["${aws_sesv2_email_identity.domain.dkim_signing_attributes[0].tokens[count.index]}.dkim.amazonses.com"]
  ttl     = 1800
}

# Bounces go to mail.<domain>, so SPF passes for a subdomain of the From domain and aligns for DMARC.
resource "aws_sesv2_email_identity_mail_from_attributes" "domain" {
  email_identity         = aws_sesv2_email_identity.domain.email_identity
  mail_from_domain       = "mail.${var.domain}"
  behavior_on_mx_failure = "USE_DEFAULT_VALUE"
}

resource "aws_route53_record" "mail_from_mx" {
  zone_id = data.aws_route53_zone.domain.zone_id
  name    = aws_sesv2_email_identity_mail_from_attributes.domain.mail_from_domain
  type    = "MX"
  records = ["10 feedback-smtp.${var.region}.amazonses.com"]
  ttl     = 1800
}

resource "aws_route53_record" "mail_from_spf" {
  zone_id = data.aws_route53_zone.domain.zone_id
  name    = aws_sesv2_email_identity_mail_from_attributes.domain.mail_from_domain
  type    = "TXT"
  records = ["v=spf1 include:amazonses.com ~all"]
  ttl     = 1800
}

# Nothing else sends mail as this domain, so mail that fails authentication is quarantined. No rua: no mailbox here.
resource "aws_route53_record" "dmarc" {
  zone_id = data.aws_route53_zone.domain.zone_id
  name    = "_dmarc.${var.domain}"
  type    = "TXT"
  records = ["v=DMARC1; p=quarantine"]
  ttl     = 1800
}
