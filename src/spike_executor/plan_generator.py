from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined


_DEFAULT_TEMPLATES_DIR = str(Path(__file__).resolve().parent.parent.parent / "templates")


def render_template(
    template_name: str,
    output_path: str,
    context: dict,
    *,
    templates_dir: str | None = None,
) -> Path:
    """Load a Jinja2 template and render it to output_path with the given context.

    Returns the Path to the written file.
    """
    tdir = templates_dir or _DEFAULT_TEMPLATES_DIR
    env = Environment(
        loader=FileSystemLoader(tdir),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    template = env.get_template(template_name)
    rendered = template.render(**context)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rendered)
    return out
