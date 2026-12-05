variable "region" {
  type    = string
  default = "eu-north-1"
}

variable "aws_profile" {
  type    = string
  default = "veracity-serverless"
}

variable "account_id" {
  description = "Guards against applying to another AWS account by mistake."
  type        = string
  default     = "993298895423"
}

variable "site_domain" {
  description = "Public website: homepage and privacy policy (an A record pointing at the server's Elastic IP)."
  type        = string
  default     = "mojenajemne.cz"
}

variable "app_domain" {
  description = "Host name of the app itself (an A record pointing at the server's Elastic IP)."
  type        = string
  default     = "app.mojenajemne.cz"
}

variable "mail_domain" {
  description = "Domain the app sends e-mail from (SES identity with DKIM)."
  type        = string
  default     = "mojenajemne.cz"
}

variable "inbound_email_domain" {
  description = "Domain of the per-organization bank notice addresses (catch-all mailbox, read over IMAP)."
  type        = string
  default     = "avize.mojenajemne.cz"
}

variable "github_repository_immutable" {
  description = "Only the deploy branch of this repository may deploy (GitHub OIDC). Owner and repository with their IDs, as in GitHub's immutable OIDC subject."
  type        = string
  default     = "pupca@88190/mojenajemne@1484711900"
}

variable "instance_type" {
  type    = string
  default = "t4g.small"
}

variable "data_volume_gb" {
  description = "Separate encrypted disk for PostgreSQL, uploaded files and certificates. It outlives the server."
  type        = number
  default     = 20
}
