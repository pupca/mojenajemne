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
