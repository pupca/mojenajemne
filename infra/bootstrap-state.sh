#!/usr/bin/env bash
# One-time: the private, versioned bucket that holds the Terraform state. Safe to run again.
set -euo pipefail
export AWS_PROFILE="${AWS_PROFILE:-veracity-serverless}" AWS_REGION=eu-north-1
BUCKET=mojenajemne-tfstate-eu-north-1-993298895423

[ "$(aws sts get-caller-identity --query Account --output text)" = 993298895423 ] || {
  echo "Wrong AWS account" >&2
  exit 1
}
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  aws s3api create-bucket --bucket "$BUCKET" \
    --create-bucket-configuration LocationConstraint="$AWS_REGION"
fi
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-bucket-tagging --bucket "$BUCKET" \
  --tagging 'TagSet=[{Key=Project,Value=mojenajemne},{Key=ManagedBy,Value=bootstrap}]'
echo "State bucket $BUCKET is ready."
