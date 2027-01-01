"""Model management commands for ragcli CLI."""

import typer
from rich.table import Table
from rich.console import Console
from ragcli.core.ollama_manager import (
    list_available_models,
    get_embedding_models,
    get_chat_models,
    validate_config_models,
    validate_model
)
from ragcli.core.chat import (
    MUSE_GLIMMER_BACKEND,
    MUSE_GLIMMER_PRESET,
    build_chat_options,
    check_muse_glimmer,
    get_chat_backend,
    get_chat_model,
    get_muse_glimmer_settings,
)
from ragcli.config.config_manager import load_config

app = typer.Typer()
console = Console()


def _print_chat_options(config: dict, ollama_models: list[str]) -> None:
    options = build_chat_options(config, ollama_models)
    console.print("\n[bold]Chat Options:[/bold]")
    for option in options:
        marker = "●" if option["current"] else "○"
        availability = "available" if option["available"] else "unavailable"
        kind = "Ollama" if option["id"] == "ollama" else "preconfigured, not Ollama"
        console.print(
            f"  {marker} [cyan]{option['id']}[/cyan] — {option['model']} "
            f"({kind}, {availability} at {option['base_url']})"
        )
        if option["id"] == MUSE_GLIMMER_BACKEND:
            console.print(f"      {option['detail']}")
    console.print("  Select with chat.backend in config.yaml or --chat-backend on `ragcli ask`.")


@app.command("list")
def list_models(
    type: str = typer.Option(None, "--type", "-t", help="Filter by type: embedding, chat, or all")
):
    """List available Ollama models and preconfigured chat options."""
    config = load_config()
    all_models = list_available_models(config)
    ollama_names = [model['name'] for model in all_models.get('models', [])]

    if type == "embedding":
        models = get_embedding_models(config)
        title = "Available Embedding Models"
    elif type == "chat":
        models = get_chat_models(config)
        title = "Available Ollama Chat Models"
    else:
        # Show all with categorization
        table = Table(title="Available Ollama Models")
        table.add_column("Model Name", style="cyan")
        table.add_column("Type", style="magenta")
        table.add_column("Size", style="yellow")
        table.add_column("Modified", style="green")

        for model in all_models.get('models', []):
            name = model['name']
            size_gb = model.get('size', 0) / (1024**3)
            modified = model.get('modified_at', 'N/A')[:19]  # Truncate timestamp

            # Determine type
            if 'embed' in name.lower():
                model_type = "Embedding"
            else:
                model_type = "Chat/LLM"

            table.add_row(
                name,
                model_type,
                f"{size_gb:.2f} GB",
                modified
            )

        console.print(table)

        # Show current config
        console.print("\n[bold]Current Configuration:[/bold]")
        console.print(f"  Embedding Model: [cyan]{config['ollama']['embedding_model']}[/cyan]")
        console.print(f"  Chat Model: [cyan]{get_chat_model(config)}[/cyan]")
        console.print(f"  Chat Backend: [cyan]{get_chat_backend(config)}[/cyan]")
        _print_chat_options(config, ollama_names)
        return

    # Simple list for filtered types
    if models:
        console.print(f"\n[bold]{title}:[/bold]")
        for model in models:
            console.print(f"  • {model}")
    else:
        console.print(f"[yellow]No {type} models found in Ollama[/yellow]")

    if type == "chat":
        _print_chat_options(config, ollama_names)


@app.command("validate")
def validate_models():
    """Validate configured models exist on their backend."""
    config = load_config()

    console.print("[bold]Validating configured models...[/bold]\n")

    results = validate_config_models(config)
    backend = results.get('chat_backend', get_chat_backend(config))
    chat_model = get_chat_model(config)

    # Embedding model
    if results['embedding_model_valid']:
        console.print(f"✓ Embedding model '[cyan]{config['ollama']['embedding_model']}[/cyan]' is available")
    else:
        console.print(f"✗ Embedding model '[red]{config['ollama']['embedding_model']}[/red]' not found")
        if 'embedding_model' in results['suggestions']:
            console.print(f"  → Suggestion: Use '[green]{results['suggestions']['embedding_model']}[/green]'")

    # Chat model
    if results['chat_model_valid']:
        if backend == MUSE_GLIMMER_BACKEND:
            settings = get_muse_glimmer_settings(config)
            console.print(
                f"✓ Chat model '[cyan]{chat_model}[/cyan]' is available at "
                f"{settings['base_url']} (muse-glimmer)"
            )
        else:
            console.print(f"✓ Chat model '[cyan]{chat_model}[/cyan]' is available")
    else:
        if backend == MUSE_GLIMMER_BACKEND:
            settings = get_muse_glimmer_settings(config)
            console.print(
                f"✗ Chat model '[red]{chat_model}[/red]' is not reachable at "
                f"{settings['base_url']} (muse-glimmer)"
            )
            console.print("  → Start its own server (ExLlamaV3 through TabbyAPI) or change chat.base_url")
        else:
            console.print(f"✗ Chat model '[red]{chat_model}[/red]' not found")
            if 'chat_model' in results['suggestions']:
                console.print(f"  → Suggestion: Use '[green]{results['suggestions']['chat_model']}[/green]'")

    # Warnings
    if results['warnings']:
        console.print("\n[yellow]Warnings:[/yellow]")
        for warning in results['warnings']:
            console.print(f"  ! {warning}")

    # Overall status
    if results['embedding_model_valid'] and results['chat_model_valid']:
        console.print("\n[bold green]All models validated successfully![/bold green]")
    else:
        hints = []
        if not results['embedding_model_valid']:
            hints.append("pull embedding models with 'ollama pull <model>'")
        if not results['chat_model_valid']:
            if backend == MUSE_GLIMMER_BACKEND:
                settings = get_muse_glimmer_settings(config)
                hints.append(f"start the Muse-Glimmer server at {settings['base_url']}")
            else:
                hints.append("pull chat models with 'ollama pull <model>'")
        console.print(
            f"\n[bold yellow]Some models need attention. Update config.yaml or "
            f"{', and '.join(hints)}[/bold yellow]"
        )


@app.command("check")
def check_model(model_name: str):
    """Check if a specific model is available."""
    config = load_config()
    normalized = model_name.strip().lower()

    if normalized in (MUSE_GLIMMER_BACKEND, MUSE_GLIMMER_PRESET["model"].lower()):
        settings = get_muse_glimmer_settings(config)
        check = check_muse_glimmer(config)
        if check['status'] == 'ok':
            console.print(
                f"✓ Model '[green]{model_name}[/green]' is available at {settings['base_url']} "
                "(Muse-Glimmer, not Ollama)"
            )
        else:
            console.print(
                f"✗ Model '[red]{model_name}[/red]' is not reachable at {settings['base_url']}"
            )
            console.print(f"  {check['message']}")
            console.print("  Start its own server (ExLlamaV3 through TabbyAPI); do not use `ollama pull`.")
        return

    if validate_model(model_name, config):
        console.print(f"✓ Model '[green]{model_name}[/green]' is available in Ollama")
    else:
        console.print(f"✗ Model '[red]{model_name}[/red]' not found in Ollama")
        console.print(f"\nTo install: [cyan]ollama pull {model_name}[/cyan]")


if __name__ == "__main__":
    app()
