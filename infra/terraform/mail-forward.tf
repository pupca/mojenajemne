# Mail for the operator's public addresses (admin@ on the privacy page) is forwarded to a private
# mailbox. SES receives it (MX of mail_domain in dns_records), stores it in the ops bucket under
# mail/ (kept 30 days) and a Lambda resends it from forward_from with Reply-To set to the sender.
# The private address is the SSM parameter below, set by hand (infra/README.md). While SES is in
# the sandbox, that address must also be verified in SES.

variable "forward_addresses" {
  description = "Local parts at mail_domain that are forwarded to the private mailbox."
  type        = list(string)
  default     = ["admin"]
}

locals {
  forward_from     = "preposlano@${var.mail_domain}"
  forward_to_param = "/${local.name}/mail/forward-to"
}

resource "aws_ssm_parameter" "forward_to" {
  name        = local.forward_to_param
  description = "Private mailbox that receives mail for ${join(", ", var.forward_addresses)}@${var.mail_domain}"
  type        = "String"
  value       = "unset"
  lifecycle {
    ignore_changes = [value]
  }
}

data "archive_file" "forwarder" {
  type        = "zip"
  source_file = "${path.module}/../mail-forwarder/forward.py"
  output_path = "${path.module}/.build/mail-forwarder.zip"
}

resource "aws_lambda_function" "forwarder" {
  function_name    = "${local.name}-mail-forwarder"
  role             = aws_iam_role.forwarder.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "forward.handler"
  filename         = data.archive_file.forwarder.output_path
  source_code_hash = data.archive_file.forwarder.output_base64sha256
  timeout          = 30
  memory_size      = 256

  environment {
    variables = {
      BUCKET           = aws_s3_bucket.ops.id
      PREFIX           = "mail/"
      FORWARD_FROM     = local.forward_from
      FORWARD_TO_PARAM = local.forward_to_param
    }
  }
}

resource "aws_cloudwatch_log_group" "forwarder" {
  name              = "/aws/lambda/${aws_lambda_function.forwarder.function_name}"
  retention_in_days = 30
}

resource "aws_iam_role" "forwarder" {
  name = "${local.name}-mail-forwarder"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "forwarder" {
  name = "forward"
  role = aws_iam_role.forwarder.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadMail"
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.ops.arn}/mail/*"
      },
      {
        Sid      = "Send"
        Effect   = "Allow"
        Action   = "ses:SendRawEmail"
        Resource = "*"
        Condition = {
          StringEquals = { "ses:FromAddress" = local.forward_from }
        }
      },
      {
        Sid      = "Destination"
        Effect   = "Allow"
        Action   = "ssm:GetParameter"
        Resource = aws_ssm_parameter.forward_to.arn
      },
      {
        Sid      = "Logs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.forwarder.arn}:*"
      },
    ]
  })
}

resource "aws_lambda_permission" "ses" {
  statement_id   = "AllowSes"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.forwarder.function_name
  principal      = "ses.amazonaws.com"
  source_account = var.account_id
  source_arn     = "arn:aws:ses:${var.region}:${var.account_id}:receipt-rule-set/${local.name}:receipt-rule/*"
}

resource "aws_ses_receipt_rule" "forward" {
  name          = "forward"
  rule_set_name = aws_ses_receipt_rule_set.main.rule_set_name
  after         = aws_ses_receipt_rule.notices.name
  recipients    = [for a in var.forward_addresses : "${a}@${var.mail_domain}"]
  enabled       = true
  scan_enabled  = true

  s3_action {
    position          = 1
    bucket_name       = aws_s3_bucket.ops.id
    object_key_prefix = "mail/"
  }

  lambda_action {
    position        = 2
    function_arn    = aws_lambda_function.forwarder.arn
    invocation_type = "Event"
  }

  depends_on = [aws_s3_bucket_policy.ops, aws_lambda_permission.ses]
}
