---
name: elixir-persistence
description: >-
  Ecto schemas, CQRS patterns, repositories, serializers, parsers, and migrations
  for Elixir projects. Use when writing or modifying persistence code, schemas,
  repos, migrations, CQRS commands/queries, serializers, or parsers.
tags:
  - elixir
---

# Elixir Persistence Patterns

When in doubt, use the examples below as reference (not as-is).

## Prerequisites

Read the router skill at `skills/elixir/SKILL.md` first for global principles.

## Domain Repositories

### Location

Place in `{AppName}.Domain.Repositories.{EntityPlural}` (e.g., `Admin.Domain.Repositories.CampaignConfigs`).

### Structure

- Define a behaviour using `@callback` for functions that handle data access operations (e.g., create, update, fetch).
- Functions typically return `{:ok, result}` or `{:error, term()}` with specific error reasons.
- Other return types (e.g., `:ok`) are allowed when appropriate.
- Repositories are behaviours, with implementations provided by infrastructure modules configured via `Application.compile_env`.

```elixir
defmodule Admin.Domain.Repositories.CampaignConfigs do
  @moduledoc """
  This module defines the behaviour of the CampaignConfigs repository.
  """

  alias Admin.Domain.Commands.CampaignConfigs.Create, as: CreateCommand
  alias Admin.Domain.Commands.CampaignConfigs.SetAsProcessed, as: SetAsProcessedCommand
  alias Admin.Domain.Models.CampaignConfig, as: CampaignConfigModel
  alias Admin.Domain.Queries.CampaignConfigs.ById, as: CampaignConfigByIdQuery

  @callback create(CreateCommand.t()) :: {:ok, CampaignConfigModel.t()} | {:error, term()}
  @callback fetch_by_id(CampaignConfigByIdQuery.t()) ::
              {:ok, CampaignConfigModel.t()} | {:error, term()}
  @callback set_as_processed(SetAsProcessedCommand.t()) :: :ok | {:error, term()}
end
```

## CQRS Commands

### Location

Place in `{AppName}.Domain.Commands.{EntityPlural}.{CommandName}`.

### Structure

Define a struct with `@type t` for the command's fields.

```elixir
defmodule Admin.Domain.Commands.CampaignConfigs.Activate do
  @moduledoc """
  Activates a campaign config.
  """

  @type t :: %__MODULE__{
          campaign_config_id: String.t()
        }

  defstruct [:campaign_config_id]
end
```

## CQRS Queries

### Location

Place in `{AppName}.Domain.Queries.{EntityPlural}.{QueryName}`.

### Structure

Define a struct with `@type t` to specify the query's parameters.

```elixir
defmodule Admin.Domain.Queries.CampaignConfigs.ById do
  @moduledoc """
  This module defines the query to filter campaign configs by id.
  """

  @type t :: %__MODULE__{
          id: String.t()
        }

  defstruct [:id]
end
```

## Domain Models

### Location

Place in `{AppName}.Domain.Models.{Entity}` (e.g., `Admin.Domain.Models.CampaignConfig`).

### Structure

- Define a struct with `@type t` for fields.
- Include additional `@type` definitions for specific field values (e.g., enums).
- Add functions for entity-specific logic (e.g., data transformations).
- Include business logic in models only for entity-specific operations.
- Place complex logic in separate modules (e.g., builders or services).

```elixir
defmodule Admin.Domain.Models.CampaignConfig do
  @moduledoc """
  This module defines the domain model for campaign configuration.
  """

  @type status :: :draft | :processed
  @type payment_epoch :: :one_off | :daily | :weekly | :monthly

  @type t :: %__MODULE__{
          id: String.t(),
          status: status(),
          title: String.t(),
          payment_epoch: payment_epoch()
        }

  defstruct [:id, :status, :title, :payment_epoch]

  @spec active?(__MODULE__.t()) :: boolean()
  def active?(%__MODULE__{status: :processed}), do: true
  def active?(%__MODULE__{}), do: false
end
```

## Infrastructure Adapters (Persistence)

### Location

Place in `{AppName}.Infrastructure.Adapters.Persistence.{EntityPlural}.Repo`.

### Structure

- Implement domain repository behaviours using Ecto for persistence.
- Follow the step-down rule: break down operations into modular functions at lower abstraction levels.

### Workflow

1. Serialize commands/models to maps (using `Serializer`).
2. Perform database operations (potentially in a transaction).
3. Parse schemas to domain models for return values (using `Parser`).

```elixir
defmodule Admin.Infrastructure.Adapters.Persistence.CampaignConfigs.Repo do
  @moduledoc """
  Implements persistence for the CampaignConfigs repository using Ecto.
  """
  @behaviour Admin.Domain.Repositories.CampaignConfigs

  alias Admin.Domain.Commands.CampaignConfigs.Create, as: CreateCommand
  alias Admin.Infrastructure.Schemas.CampaignConfig, as: Schema
  alias Admin.Infrastructure.Schemas.CampaignConfig.Parser
  alias Admin.Infrastructure.Schemas.CampaignConfig.Serializer
  alias MyApp.Repo

  require Logger
  require OpenTelemetry.Tracer

  @impl Admin.Domain.Repositories.CampaignConfigs
  def create(%CreateCommand{} = command) do
    Logger.info("Creating campaign config", params: [command: command])

    OpenTelemetry.Tracer.with_span "create campaign config" do
      OpenTelemetry.Tracer.set_attributes(%{title: command.title})

      command
      |> Serializer.serialize()
      |> Schema.changeset()
      |> Repo.insert()
      |> parse_create_result()
    end
  end

  defp parse_create_result({:error, error}) do
    Logger.error("Error creating campaign config", error: error)
    OpenTelemetry.Tracer.set_attributes(%{result: :error})
    {:error, error}
  end

  defp parse_create_result({:ok, %Schema{} = campaign_config}) do
    Logger.info("Campaign config created successfully", params: [campaign_config: campaign_config])
    OpenTelemetry.Tracer.set_attributes(%{result: :success, campaign_config_id: campaign_config.id})
    campaign_config |> Parser.parse()
  end
end
```

## Ecto Schemas

### Location

Place in `{AppName}.Infrastructure.Schemas.{Entity}`.

### Structure

- Define an Ecto schema with fields matching the domain model.
- Use `Ecto.Enum` for constrained fields.
- Provide a `changeset/2` function for validation.
- Define `@type t` for the schema struct.

```elixir
defmodule Admin.Infrastructure.Schemas.CampaignConfig do
  @moduledoc """
  This module defines the schema for the campaign configuration entity.
  """
  use Ecto.Schema
  import Ecto.Changeset

  @type status :: :draft | :processed
  @status_values [:draft, :processed]

  @type t :: %__MODULE__{
          id: binary(),
          status: status(),
          title: String.t(),
          inserted_at: NaiveDateTime.t(),
          updated_at: NaiveDateTime.t()
        }

  @primary_key {:id, :binary_id, autogenerate: true}

  schema "campaign_configs" do
    field(:status, Ecto.Enum, values: @status_values, default: :draft)
    field(:title, :string)
    timestamps()
  end

  @fields ~w(status title)a
  @required_fields ~w(status title)a

  @doc """
  Creates a changeset for the campaign configuration schema.
  """
  def changeset(campaign_config \\ %__MODULE__{}, attrs) do
    campaign_config
    |> cast(attrs, @fields)
    |> validate_required(@required_fields)
  end
end
```

## Ecto Migrations

### Location

Place in `priv/repo/migrations/{timestamp}_create_table_{entity}.exs`.

### Structure

- Use `Ecto.Migration` to create tables with fields matching the Ecto schema.
- Include constraints (e.g., `null: false`), defaults, and `timestamps()`.
- Use `change/0` for reversible migrations or define `up/0` and `down/0` for complex cases.
- Add indexes for frequently queried fields.

```elixir
defmodule MyApp.Repo.Migrations.CreateTableCampaignConfig do
  @moduledoc """
  Creates the campaign_configs table for storing campaign configurations.
  """
  use Ecto.Migration

  def change do
    create table(:campaign_configs, primary_key: false) do
      add :id, :uuid, primary_key: true
      add :status, :string, null: false, default: "draft"
      add :title, :string, null: false
      timestamps()
    end

    create index(:campaign_configs, [:status])
  end
end
```

## Serializer Pattern

Convert commands/models to maps before applying changesets.

```elixir
defmodule Admin.Infrastructure.Schemas.CampaignConfig.Serializer do
  @moduledoc """
  This module serializes a command to a CampaignConfig schema.
  """

  alias Admin.Domain.Commands.CampaignConfigs.Create, as: CreateCommand

  @spec serialize(CreateCommand.t()) :: map()
  def serialize(%CreateCommand{} = command) do
    %{
      status: command.status,
      title: command.title
    }
  end
end
```

## Parser Pattern

Convert infrastructure schemas to domain models for return values.

```elixir
defmodule Admin.Infrastructure.Schemas.CampaignConfig.Parser do
  @moduledoc """
  This module parses the CampaignConfig schema to a CampaignConfig model.
  """

  alias Admin.Domain.Models.CampaignConfig, as: CampaignConfigModel
  alias Admin.Infrastructure.Schemas.CampaignConfig, as: CampaignConfigSchema

  @spec parse(CampaignConfigSchema.t()) :: {:ok, CampaignConfigModel.t()} | {:error, term()}
  def parse(%CampaignConfigSchema{} = schema) do
    {:ok,
     %CampaignConfigModel{
       id: schema.id,
       status: schema.status,
       title: schema.title
     }}
  end
end
```

## Transactional Operations with Ecto.Multi

Use `Ecto.Multi` for operations requiring multiple database changes.

```elixir
defp do_cancel(%Schema{} = campaign) do
  Multi.new()
  |> Multi.update(:update_campaign, Ecto.Changeset.change(campaign, status: :cancelled))
  |> Multi.run(:parse_campaign, fn _repo, %{update_campaign: updated} ->
    Parser.parse(updated)
  end)
  |> Multi.run(:publish_event, fn _repo, %{parse_campaign: parsed} ->
    @publisher.publish(%CampaignCancelledCommand{campaign: parsed})
  end)
  |> Repo.transaction()
  |> handle_transaction_result()
end

defp handle_transaction_result({:ok, %{parse_campaign: result}}), do: {:ok, result}
defp handle_transaction_result({:error, step, error, _changes}), do: {:error, {step, error}}
```

## Application Handlers

### Location

Place in `{AppName}.Application.Handlers.{EntityPlural}.{CommandName}`.

### Role

- Act as orchestrators, coordinating business logic by calling domain functions (never infrastructure directly).
- Use repositories configured via `Application.compile_env`.
- Use `with` to chain domain function calls.
- Propagate errors as `{:error, term()}`.

```elixir
defmodule Admin.Application.Handlers.CampaignConfigs.Activate do
  @moduledoc """
  Handles the activation of a campaign config.
  """

  alias Admin.Domain.Commands.CampaignConfigs.Activate, as: ActivateCommand
  alias Admin.Domain.Queries.CampaignConfigs.ById, as: CampaignConfigByIdQuery

  require Logger

  @campaign_config_repo Application.compile_env(:my_app, :campaign_config_repo)

  @spec activate(ActivateCommand.t()) :: {:ok, term()} | {:error, term()}
  def activate(%ActivateCommand{campaign_config_id: campaign_config_id}) do
    with {:ok, campaign_config} <-
           @campaign_config_repo.fetch_by_id(%CampaignConfigByIdQuery{id: campaign_config_id}),
         false <- already_processed?(campaign_config),
         {:ok, result} <- process_activation(campaign_config) do
      Logger.info("Campaign config activated.", campaign_config_id: campaign_config_id)
      {:ok, result}
    else
      {:error, error} ->
        Logger.error("Error activating campaign config.", error: error)
        {:error, error}
    end
  end

  defp already_processed?(%{status: :processed}), do: {:error, :already_processed}
  defp already_processed?(_), do: false

  defp process_activation(campaign_config) do
    {:ok, campaign_config}
  end
end
```

## Key Principles

- Use `@type` for type safety and compatibility with Dialyzer.
- Adapters handle all persistence details, including queries, transactions, and error handling.
- Schemas and migrations should align closely with domain models.
- Always use `Serializer` and `Parser` modules to maintain domain/infrastructure separation.
- Domain models and commands must not be coupled to Ecto or database concerns.
