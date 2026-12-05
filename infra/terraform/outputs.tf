output "server_ip" {
  description = "A record for site_domain and app_domain."
  value       = aws_eip.app.public_ip
}

output "instance_id" {
  description = "For Session Manager and the GitHub variable AWS_INSTANCE_ID."
  value       = aws_instance.app.id
}

output "deploy_role_arn" {
  description = "GitHub variable AWS_DEPLOY_ROLE_ARN."
  value       = aws_iam_role.deploy.arn
}

output "ops_bucket" {
  description = "GitHub variable OPS_BUCKET (releases) and backups."
  value       = aws_s3_bucket.ops.bucket
}

output "dns_records" {
  description = "Records to keep at the DNS provider of the domain (Forpsi, DNSSEC on)."
  value = concat(
    [for d in [var.site_domain, var.app_domain] : { name = d, type = "A", value = aws_eip.app.public_ip }],
    [{ name = "www.${var.site_domain}", type = "CNAME", value = var.site_domain }],
    [for t in aws_sesv2_email_identity.mail.dkim_signing_attributes[0].tokens : {
      name  = "${t}._domainkey.${var.mail_domain}"
      type  = "CNAME"
      value = "${t}.dkim.amazonses.com"
    }],
    [
      { name = "bounce.${var.mail_domain}", type = "MX", value = "10 feedback-smtp.${var.region}.amazonses.com" },
      { name = "bounce.${var.mail_domain}", type = "TXT", value = "v=spf1 include:amazonses.com ~all" },
      { name = var.mail_domain, type = "TXT", value = "v=spf1 -all" },
      { name = var.mail_domain, type = "MX", value = "10 inbound-smtp.${var.region}.amazonaws.com" },
      { name = var.inbound_email_domain, type = "MX", value = "10 inbound-smtp.${var.region}.amazonaws.com" },
      { name = "_dmarc.${var.mail_domain}", type = "TXT", value = "v=DMARC1; p=quarantine; adkim=r; aspf=r" },
      { name = var.mail_domain, type = "CAA", value = "0 issue \"letsencrypt.org\"" },
    ],
  )
}
