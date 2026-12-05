output "server_ip" {
  description = "A record for app_domain."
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

output "name_servers" {
  description = "Name servers to set at the registrar (Forpsi, NSSET of the .cz domain)."
  value       = aws_route53_zone.main.name_servers
}
