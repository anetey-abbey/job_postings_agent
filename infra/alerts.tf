resource "azurerm_monitor_action_group" "email" {
  name                = "ag-${var.name}"
  resource_group_name = azurerm_resource_group.main.name
  short_name          = "jobmarket"

  email_receiver {
    name          = "owner"
    email_address = var.alert_email
  }
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "job_failed" {
  name                 = "alert-${var.name}-job-failed"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  description          = "The daily ingest job failed."
  severity             = 2
  scopes               = [azurerm_log_analytics_workspace.main.id]
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"

  criteria {
    query                   = <<-QUERY
      ContainerAppSystemLogs_CL
      | where Log_s contains "${azurerm_container_app_job.ingest.name}"
      | where Log_s contains "exited with status Failed"
    QUERY
    time_aggregation_method = "Count"
    operator                = "GreaterThan"
    threshold               = 0
  }

  action {
    action_groups = [azurerm_monitor_action_group.email.id]
  }
}

resource "azurerm_consumption_budget_resource_group" "main" {
  name              = "budget-${var.name}"
  resource_group_id = azurerm_resource_group.main.id
  amount            = var.monthly_budget_eur
  time_grain        = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00Z", timestamp())
  }

  notification {
    threshold      = 80
    operator       = "GreaterThan"
    contact_emails = [var.alert_email]
  }

  # The start date is the current month, so it would change on every apply.
  lifecycle {
    ignore_changes = [time_period]
  }
}
