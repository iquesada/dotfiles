---
name: elixir-conventions
description: >-
  Elixir conventions skill. Function design, control flow, error handling, type specs,
  OTP patterns, and documentation for Elixir projects. Use when designing function APIs,
  control flow, error handling, or type specs.
tags:
  - elixir
---

# Elixir Conventions

Standards for writing Elixir applications. Use this skill when designing function APIs, implementing control flow, error handling, type specs, or OTP patterns.

## Prerequisites

Read the router skill at `skills/elixir/SKILL.md` first for global principles.

## Function Ordering: Step-Down Rule

Order functions by abstraction level:
1. Place the most important public or general functions at the top of the module.
2. Follow with private functions called by those public functions.
3. Continue with progressively lower-level private functions.

## Modular Functions

- Break down complex logic into small, focused private functions.
- Use pure functions whenever possible, avoiding side effects and shared state.
- Keep functions short and linear.
- Make control flow obvious -- avoid clever tricks or dense branching.

## `case` vs `with` Usage

- Use `case` for single operations requiring pattern matching.
- Only use `with` blocks where there is more than one function call.
- For binary cases (two options), prefer defining separate functions with pattern matching on parameters.

```elixir
# case for single operation
case get_user(id) do
  {:ok, user} -> process_user(user)
  {:error, reason} -> handle_error(reason)
end

# with for multiple operations
with {:ok, user} <- get_user(id),
     {:ok, profile} <- get_profile(user.id),
     {:ok, settings} <- get_settings(user.id) do
  {:ok, %{user: user, profile: profile, settings: settings}}
end

# pattern matching in function heads for binary cases
defp handle_result({:ok, value}), do: process_value(value)
defp handle_result({:error, reason}), do: log_error(reason)
```

## Error Handling

- Never ignore errors; always return result tuples whenever a function can fail.
- Handle errors explicitly with pattern matching in dedicated functions.
- Log errors using `Logger.error/2` with metadata (e.g., `error: reason`, `params: data`).
- Use Elixir's "let it crash" philosophy and supervisor trees for unexpected failures.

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

## Type Specs

- All public functions must have a `@spec` annotation.
- Define `@type` for structs, function inputs, and outputs.
- Prefer specifying the struct name in pattern matching for compiler type checking.

```elixir
@type validation_error :: :invalid_email | :invalid_name | :missing_field

@spec create(CreateCommand.t()) :: {:ok, User.t()} | {:error, validation_error()}
def create(%CreateCommand{} = command) do
  # implementation
end
```

## Documentation

- Include `@moduledoc` for every module to describe its purpose.
- Use `@doc` for public functions and significant private functions.
- Explain *why*, not what -- avoid comments that duplicate the code.
- Avoid inline comments except for truly complex logic.

## Map.get Usage

- Use `Map.get(map, key, default)` when you only care about handling **missing keys**.
- Use `Map.get(map, key) || default` when you want to treat `nil` and `false` as invalid values.
- **Never** use `Map.get(map, key, default) || default` (redundant).
- Be explicit about intent: if the difference between "missing key" vs "key with nil" matters, use pattern matching.

```elixir
config = Map.get(opts, :config, %{})

name = Map.get(user, :name) || "Anonymous"

case Map.fetch(map, :key) do
  {:ok, nil} -> handle_explicit_nil()
  {:ok, value} -> handle_value(value)
  :error -> handle_missing_key()
end
```

## OTP and Concurrency

- Respect OTP boundaries: separate concerns across GenServers, Tasks, and Supervisors.
- Isolate side effects and external dependencies from core logic.
- Use supervision trees appropriately, with clear restart strategies and naming.
- Avoid misuse of GenServer as a storage bin or multi-responsibility actor.
- Use Tasks for concurrent, isolated jobs.

## Configuration and Dependencies

- Use `Application.compile_env/2` to configure dependencies at compile time.
- Avoid hardcoding dependency modules; fetch them from the application environment.

```elixir
@campaign_repo Application.compile_env(:my_app, :campaign_repo)
@publisher Application.compile_env(:my_app, __MODULE__)[:publisher]
```

## Code Quality Reflection

After writing code, deeply reflect on the scalability and maintainability of the code.
Produce a 1-2 paragraph analysis of the code change and suggest potential improvements or next steps as needed.
