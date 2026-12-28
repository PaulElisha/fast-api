import html
from pathlib import Path
from typing import Optional


def get_template(template_path: str, data: Optional[dict] = None):
  content = Path(template_path).read_text(encoding="utf-8")

  if data is not None:
    for k, v in data.items():
      placeholder = f"{{{{{k}}}}}"
      safe_value = html.escape(v)
      content = content.replace(placeholder, safe_value)

  return content
