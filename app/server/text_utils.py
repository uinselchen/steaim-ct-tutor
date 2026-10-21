import json
import os
import re
import urllib.parse


def resolve_public_file(root, relative_url):
    """Resolve a URL only within its public root, including on Windows."""
    relative_path = urllib.parse.unquote(relative_url).replace("\\", "/")
    if relative_path.startswith("/") or ":" in relative_path or "\x00" in relative_path:
        return None
    try:
        root = os.path.realpath(root)
        candidate = os.path.realpath(os.path.join(root, relative_path))
        if os.path.commonpath([root, candidate]) != root:
            return None
        return candidate
    except (ValueError, OSError):
        return None


def parse_subjects_value(value):
    if not value:
        return []
    if isinstance(value, list):
        values = value
    else:
        text = str(value).strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            values = parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError:
            values = [part.strip() for part in re.split(r"[;,]", text)]

    cleaned = []
    for item in values:
        item_text = str(item or "").strip()
        if item_text and item_text not in cleaned:
            cleaned.append(item_text)
    return cleaned


def build_conversation_text(conversation):
    conversation = conversation if isinstance(conversation, list) else []
    lines = []
    for message in conversation:
        message = message if isinstance(message, dict) else {}
        role = str(message.get("role", "tutor")).strip() or "tutor"
        text = str(message.get("text", "")).strip()
        time = str(message.get("time", "")).strip()
        prefix = f"[{time}] {role}: " if time else f"{role}: "
        lines.append(prefix + text)
    return "\n".join(lines).strip()
