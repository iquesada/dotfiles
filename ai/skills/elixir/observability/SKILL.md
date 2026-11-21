---
name: elixir-observability
description: >-
  Logging, OpenTelemetry spans, and telemetry patterns for Elixir projects.
  Use when adding logging, tracing, or telemetry instrumentation.
tags:
  - elixir
  - observability
---

# Elixir Observability Patterns

## Prerequisites

Read the router skill at `skills/elixir/SKILL.md` first for global principles.

## Logging

### General Guidelines

- Use `Logger` for significant operations (e.g., function entry, success, errors).
- Include consistent metadata in logs.
- Log at appropriate levels: `info` for normal operations, `error` for failures.

### Metadata Convention

Always include relevant metadata with logs:

- `params:` - Input parameters or context data
- `error:` - Error reason or details
- `entity_id:` - Relevant entity identifier (e.g., `campaign_id`, `user_id`)

```elixir
require Logger

Logger.info("Creating campaign config", params: [command: command])

Logger.info("Campaign config created successfully",
  params: [campaign_config: campaign_config],
  campaign_config_id: campaign_config.id
)

Logger.error("Error creating campaign config",
  error: error,
  params: [command: command]
)

Logger.error("Error activating campaign config. Regions have different currencies",
  error: :multiple_currencies,
  params: [currencies: currencies]
)
```

### Error Logging Patterns

- Always log errors with the `error:` metadata key.
- Include context that helps debugging (params, entity IDs).
- Use pattern-matched functions to handle different outcomes.

```elixir
defp parse_result({:ok, %Schema{} = entity}) do
  Logger.info("Entity processed successfully", params: [entity_id: entity.id])
  {:ok, entity}
end

defp parse_result({:error, error}) do
  Logger.error("Error processing entity", error: error)
  {:error, error}
end
```

## OpenTelemetry

### Spans

Use `OpenTelemetry.Tracer` to create spans for significant operations.

```elixir
require OpenTelemetry.Tracer

def create(%CreateCommand{} = command) do
  OpenTelemetry.Tracer.with_span "create campaign config" do
    OpenTelemetry.Tracer.set_attributes(%{title: command.title})

    command
    |> process()
    |> handle_result()
  end
end
```

### Attributes

Set standardized attributes in spans:

- `result:` - Operation outcome (`:success`, `:error`, `:not_found`, `:not_modified`)
- `entity_id:` - Relevant entity identifier
- Domain-specific attributes (e.g., `title:`, `status:`)

```elixir
# Success case
OpenTelemetry.Tracer.set_attributes(%{
  result: :success,
  campaign_config_id: campaign_config.id
})

# Error case
OpenTelemetry.Tracer.set_attributes(%{result: :error})

# Not found case
OpenTelemetry.Tracer.set_attributes(%{result: :not_found})

# Not modified case (idempotent operations)
OpenTelemetry.Tracer.set_attributes(%{result: :not_modified})
```

### Complete Example

```elixir
defmodule Admin.Infrastructure.Adapters.Persistence.CampaignConfigs.Repo do
  @moduledoc """
  Implements persistence for the CampaignConfigs repository using Ecto.
  """

  require Logger
  require OpenTelemetry.Tracer

  def fetch_by_id(%ByIdQuery{id: id}) do
    Logger.info("Fetching campaign config by id", params: [id: id])

    OpenTelemetry.Tracer.with_span "fetch campaign config by id" do
      OpenTelemetry.Tracer.set_attributes(%{campaign_config_id: id})

      Schema
      |> preload(:campaign_config_users)
      |> Repo.get(id)
      |> parse_fetch_by_id_result()
    end
  end

  defp parse_fetch_by_id_result(nil) do
    Logger.error("Campaign config not found", error: :campaign_config_not_found)
    OpenTelemetry.Tracer.set_attributes(%{result: :not_found})
    {:error, :campaign_config_not_found}
  end

  defp parse_fetch_by_id_result(%Schema{} = campaign_config) do
    Logger.info("Campaign config found", params: [campaign_config: campaign_config])
    OpenTelemetry.Tracer.set_attributes(%{
      result: :success,
      campaign_config_id: campaign_config.id
    })
    campaign_config |> Parser.parse()
  end
end
```

## Telemetry Best Practices

1. **Span Naming**: Use descriptive, lowercase names with spaces (e.g., `"create campaign config"`, `"fetch user by id"`).
2. **Attribute Consistency**: Use the same attribute names across similar operations for easier querying.
3. **Result Tracking**: Always set a `result` attribute to track operation outcomes.
4. **Error Context**: When logging errors, include both the error and relevant context.
5. **Idempotent Operations**: Use `:not_modified` result for operations that succeed but don't change state.

```elixir
defp do_set_as_processed(%Schema{status: :processed} = campaign_config) do
  Logger.info("Campaign config already processed", params: [campaign_config: campaign_config])
  OpenTelemetry.Tracer.set_attributes(%{result: :not_modified})
  :ok
end
```

## Integration with Error Handling

Combine logging and telemetry with pattern-matched error handling:

```elixir
defp handle_transaction_result({:ok, %{parse_campaign: result}}, _campaign_id) do
  Logger.info("Campaign cancelled successfully", params: [campaign: result])
  OpenTelemetry.Tracer.set_attributes(%{result: :success, new_status: result.status})
  {:ok, result}
end

defp handle_transaction_result({:error, :update_campaign, error, _changes}, campaign_id) do
  Logger.error("Error cancelling campaign", error: error, params: [campaign_id: campaign_id])
  OpenTelemetry.Tracer.set_attributes(%{result: :error})
  {:error, error}
end

defp handle_transaction_result({:error, :publish_event, error, _changes}, campaign_id) do
  Logger.error("Error publishing campaign cancellation event",
    error: error,
    params: [campaign_id: campaign_id]
  )
  OpenTelemetry.Tracer.set_attributes(%{result: :error})
  {:error, error}
end
```
