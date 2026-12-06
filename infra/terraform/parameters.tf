# Configuration and secrets in Parameter Store under /mojenajemne/prod/. deploy.sh turns every
# parameter there into an environment variable of the same name. Values Terraform does not know
# (Google login, the bank notice mailbox) are added by hand, see infra/README.md.

resource "random_password" "django_secret" {
  length  = 64
  special = false
}

resource "random_password" "postgres" {
  length  = 40
  special = false
}

locals {
  plain = {
    DJANGO_DEBUG                = "0"
    DJANGO_ALLOWED_HOSTS        = "${var.app_domain},localhost"
    DJANGO_CSRF_TRUSTED_ORIGINS = "https://${var.app_domain},http://localhost:8080"
    APP_DOMAIN                  = var.app_domain
    SITE_DOMAIN                 = var.site_domain
    APP_BASE_URL                = "https://${var.app_domain}"
    DEFAULT_FROM_EMAIL          = "MojeNajemne.cz <noreply@${var.mail_domain}>"
    DJANGO_EMAIL_BACKEND        = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST                  = "email-smtp.${var.region}.amazonaws.com"
    EMAIL_PORT                  = "587"
    EMAIL_USE_TLS               = "1"
    EMAIL_HOST_USER             = aws_iam_access_key.smtp.id
    INBOUND_EMAIL_DOMAIN        = var.inbound_email_domain
    BACKUP_BUCKET               = aws_s3_bucket.ops.bucket
    FILES_S3_BUCKET             = aws_s3_bucket.files.bucket
    FILES_S3_REGION             = var.region
    FILES_S3_ACCESS_KEY_ID      = aws_iam_access_key.files.id
  }
  secret = {
    DJANGO_SECRET_KEY          = random_password.django_secret.result
    POSTGRES_PASSWORD          = random_password.postgres.result
    EMAIL_HOST_PASSWORD        = aws_iam_access_key.smtp.ses_smtp_password_v4
    FILES_S3_SECRET_ACCESS_KEY = aws_iam_access_key.files.secret
  }
}

resource "aws_ssm_parameter" "plain" {
  for_each = local.plain
  name     = "${local.params}/${each.key}"
  type     = "String"
  value    = each.value
}

resource "aws_ssm_parameter" "secret" {
  for_each = nonsensitive(toset(keys(local.secret)))
  name     = "${local.params}/${each.key}"
  type     = "SecureString"
  value    = local.secret[each.key]
}
