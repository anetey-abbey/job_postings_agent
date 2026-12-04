variable "location" {
  description = "Azure region for all resources."
  type        = string
  default     = "northeurope"
}

variable "name" {
  description = "Short name used in all resource names."
  type        = string
  default     = "jobmarket"
}

variable "alert_email" {
  description = "Receives the failure alert and the budget alert."
  type        = string
}

variable "monthly_budget_eur" {
  description = "The budget alert is sent at 80 percent of this amount."
  type        = number
  default     = 10
}

variable "schedule" {
  description = "When the job runs, as a cron expression in UTC."
  type        = string
  default     = "0 5 * * *"
}

variable "image_tag" {
  description = "Tag of the image in the registry."
  type        = string
  default     = "latest"
}

# Renaming the repository changes this value.
variable "github_repository" {
  description = "The GitHub repository that may push images, as owner@id/name@id. The log of a failed login shows the exact value."
  type        = string
  default     = "anetey-abbey@65253611/job_postings_agent@1483298264"
}
