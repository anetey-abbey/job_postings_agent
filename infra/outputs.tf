output "resource_group" {
  value = azurerm_resource_group.main.name
}

output "registry" {
  value = azurerm_container_registry.main.name
}

output "storage_account" {
  value = azurerm_storage_account.main.name
}

output "job" {
  value = azurerm_container_app_job.ingest.name
}

output "github_client_id" {
  value = azurerm_user_assigned_identity.github.client_id
}
