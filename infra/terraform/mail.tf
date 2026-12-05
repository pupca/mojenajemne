# Outgoing e-mail through Amazon SES (invitations, signing codes, password links).
# The DKIM records from the output go into the domain's DNS. A new SES account sends only to
# verified addresses until AWS grants production access (a request in the SES console).

resource "aws_sesv2_email_identity" "mail" {
  email_identity = var.mail_domain
}

resource "aws_sesv2_email_identity_mail_from_attributes" "mail" {
  email_identity         = aws_sesv2_email_identity.mail.email_identity
  mail_from_domain       = "bounce.${var.mail_domain}"
  behavior_on_mx_failure = "USE_DEFAULT_VALUE"
}

# SMTP credentials for Django: a user that may only send as the mail domain.
resource "aws_iam_user" "smtp" {
  name = "${local.name}-ses-smtp"
}

resource "aws_iam_user_policy" "smtp" {
  name = "send"
  user = aws_iam_user.smtp.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "ses:SendRawEmail"
      Resource = "*"
      Condition = {
        StringLike = { "ses:FromAddress" = "*@${var.mail_domain}" }
      }
    }]
  })
}

resource "aws_iam_access_key" "smtp" {
  user = aws_iam_user.smtp.name
}

# Incoming bank notices: SES receives mail for every address at inbound_email_domain (MX record
# in dns_records) and stores each message in the ops bucket under inbound/. The server moves them
# to /srv/data/inbound/new every minute (infra/server/inbound-sync.sh); the app checks the bank's
# DKIM signature itself, SES spam and virus verdicts are only extra headers.

resource "aws_ses_receipt_rule_set" "main" {
  rule_set_name = local.name
}

resource "aws_ses_active_receipt_rule_set" "main" {
  rule_set_name = aws_ses_receipt_rule_set.main.rule_set_name
}

resource "aws_ses_receipt_rule" "notices" {
  name          = "bank-notices"
  rule_set_name = aws_ses_receipt_rule_set.main.rule_set_name
  recipients    = [var.inbound_email_domain]
  enabled       = true
  scan_enabled  = true
  tls_policy    = "Require"

  s3_action {
    position          = 1
    bucket_name       = aws_s3_bucket.ops.id
    object_key_prefix = "inbound/"
  }

  depends_on = [aws_s3_bucket_policy.ops]
}
