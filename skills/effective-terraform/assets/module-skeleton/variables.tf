# Template: A module representing an "encrypted, private, versioned bucket".
# Dependencies (KMS key) are accepted as inputs rather than created internally (dependency inversion).
# Adapt to your use case.

variable "enable_versioning" {
  type        = bool
  description = "Whether to enable object versioning."
  default     = true
}

variable "kms_key_arn" {
  type        = string
  description = "ARN of the KMS key used for encryption at rest. Created or looked up by the caller."

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "name" {
  type        = string
  description = "Bucket name. Lowercase letters, digits, and hyphens only, 3-63 characters."

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$", var.name))
    error_message = "name must be 3-63 characters of lowercase letters, digits, and hyphens."
  }
}

variable "tags" {
  type        = map(string)
  description = "Tags applied to all resources."
  default     = {}
}
