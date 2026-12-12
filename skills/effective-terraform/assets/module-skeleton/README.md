# <module-name>

<Describe the architectural concept this module represents in 1-2 sentences. Example: An encrypted, private, TLS-enforced S3 bucket.>

## Usage

```hcl
module "logs" {
  source = "../../modules/<module-name>"   # For Git, pin with ?ref=<40-char commit SHA>

  name        = "example-logs-prod"
  kms_key_arn = aws_kms_key.logs.arn
  tags        = local.tags
}
```

## Prerequisites
- Configure the `aws` provider in the root module (this module inherits the default `aws` provider configuration).
- Create or look up the KMS key in the caller and pass its ARN as an input.

## Inputs / Outputs
<!-- Generated with: terraform-docs markdown table . -->

## Testing
```bash
terraform init -backend=false
terraform test
```
