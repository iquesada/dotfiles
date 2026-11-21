---
name: elixir-testing
description: >-
  Testing patterns, mocking with Mimic, factories with ExMachina, and test conventions
  for Elixir projects. Use when writing or modifying tests, factories, or mocks.
tags:
  - elixir
  - testing
---

# Elixir Testing Patterns

## Prerequisites

Read the router skill at `skills/elixir/SKILL.md` first for global principles.

## Philosophy

- Write high quality and maintainable tests.
- Follow TDD practices.
- Ensure test isolation. Integration tests should be idempotent.
- Code should read like prose.

## Test Structure

### Location

Place tests mirroring the production code structure:
- `test/admin/domain/models/campaign_config_test.exs` for `lib/admin/domain/models/campaign_config.ex`

### Naming Convention

- Write test descriptions in the "given, when, then" format.
- Start test names with lowercase.
- Describe blocks should be the name of the function tested and its arity.

```elixir
describe "build_from_campaign_config/1" do
  test "given a campaign config model, when calling parse, should return a campaign model" do
    # test implementation
  end
end
```

## Pipeline Test Style

Write tests in a pipeline-friendly style using `given_`/`when_`/`then_` helper functions.
Adhere to the "given, when, then" convention:
- Functions starting with `given_` set up the test.
- Functions starting with `when_` run the code being tested.
- Functions starting with `then_` contain assertions.

```elixir
test "given augend is one and addend is two, then sum total is three", context do
  context
  |> given_augend_is(1)
  |> and_addend_is(2)
  |> then_sum_total_is(3)
end
```

## Factories

- Use factories in `test/support` to build structs (e.g., `MyApp.Support.CampaignConfig.Factory`).
- If a factory doesn't exist, create it using `ExMachina.Ecto` with a clear naming convention (e.g., `<Entity>.Factory`).
- Include all required fields in factories.
- Use functions like `build_user` or `build_reservation` to create test data in memory.

```elixir
defmodule MyApp.Support.CampaignConfig.Factory do
  @moduledoc false
  use ExMachina.Ecto, repo: MyApp.Repo

  alias MyApp.Domain.Models.CampaignConfig, as: CampaignConfigModel
  alias MyApp.Infrastructure.Schemas.CampaignConfig, as: Schema

  def campaign_config_schema_factory do
    %Schema{
      id: Ecto.UUID.generate(),
      title: "Test Campaign Config",
      status: :draft
    }
  end

  def campaign_config_model_factory do
    %CampaignConfigModel{
      id: Ecto.UUID.generate(),
      title: "Test Campaign Config",
      status: :draft
    }
  end
end
```

## Mocking

### Primary Library: Mimic

- When mocking external calls, use Mimic instead of Tesla mocks.
- Hammox is deprecated; do not add any new mocks using it.
- Only use `use Mimic` when Hammox is not already used in the same file.

### Mock Setup

- Declare mocked modules in `test/test_helper.exs`.
- As long as the test is importing Mimic via `use Mimic`, you don't need to add `verify_on_exit!` to the setup block.

```elixir
# In test/test_helper.exs
Mimic.copy(MyApp.ExternalService)
```

### Mock Definitions with Mox

For behaviour-based mocks, define them in `test/support/mocks.ex`:

```elixir
Mox.defmock(
  MyApp.Infrastructure.Adapters.Messaging.Publisher.EventV1.Mock,
  for: MyApp.Domain.Messaging.Event
)
```

Also add configuration in `config/test.exs`:

```elixir
config :my_app,
       MyApp.Application.Handlers.Entity.Activate,
       publisher: MyApp.Infrastructure.Adapters.Messaging.Publisher.EventV1.Mock
```

### Using Mocks in Tests

```elixir
defmodule MyApp.Domain.Models.EntityTest do
  use ExUnit.Case
  use Mimic

  alias MyApp.Support.Entity.Factory, as: EntityFactory

  describe "activate/1" do
    test "given a valid entity, when activating, should publish event" do
      entity = EntityFactory.build(:entity_model, status: :draft)
      entity_id = entity.id

      Mimic.expect(MyApp.ExternalService, :call, fn ^entity_id ->
        {:ok, %{result: "success"}}
      end)

      assert {:ok, result} = MyApp.activate(entity)
      assert result.status == :active
    end
  end
end
```

## Test Execution

Whenever asked to write tests:

1. Run tests with `mix test` and check the output for any errors or failures.
2. Fix any issues until the tests pass.
3. You can modify the actual code being tested, but make sure it's because of a bug in the code and not an error in the test itself.
4. After the tests pass, run Credo with `mix credo --strict` and fix any issues reported.

## Coverage

Tests should cover:
- All public functions
- Key edge cases (e.g., empty inputs, invalid states, error conditions)
- Error handling paths

## Documentation

Include `@moduledoc` in test modules and factories to describe their purpose and usage.
