import html
from pathlib import Path


def get_template(template_path: str, data: dict):
  content = Path(template_path).read_text(encoding="utf-8")

  for k, v in data.items():
    placeholder = f"{{{{{k}}}}}"
    safe_value = html.escape(v)
    content = content.replace(placeholder, safe_value)

  return content
