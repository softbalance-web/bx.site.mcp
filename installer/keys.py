"""Адрес MCP сайта, ключ сайта (имя MCP-записи) и имя переменной токена."""
import re
from urllib.parse import urlsplit


def normalize_url(raw: str) -> str:
    """Адрес сайта в виде https://<хост>/mcp/. Без схемы — https; http и прочее — ValueError."""
    text = raw.strip()
    if text == "":
        raise ValueError("Нужен адрес сайта")
    if "://" not in text:
        text = "https://" + text
    parts = urlsplit(text)
    if parts.scheme.lower() != "https":
        raise ValueError("Нужен https")
    host = (parts.hostname or "").lower()
    if host == "":
        raise ValueError("Нужен адрес сайта")
    netloc = host if parts.port is None else f"{host}:{parts.port}"
    return f"https://{netloc}/mcp/"


def key_from_host(host: str) -> str:
    """sbarenda.ru → sbarenda, dev.sbarenda.ru → sbarenda-dev: основа — ярлык перед зоной, поддомены — после неё."""
    labels = [label for label in host.strip().lower().split(".") if label != ""]
    if labels and labels[0] == "www":
        labels = labels[1:]
    if len(labels) > 1:
        labels = labels[:-1]
    ordered = labels[-1:] + labels[:-1]
    key = "-".join(ordered)
    key = re.sub(r"[^a-z0-9-]+", "-", key)
    return re.sub(r"-{2,}", "-", key).strip("-") or "site"


def env_name(key: str) -> str:
    return "SB_RA_TOKEN_" + re.sub(r"[^A-Z0-9]+", "_", key.upper()).strip("_")


def key_suggestion(title: str, host: str) -> str:
    """Имя сайта для агента: из названия, которое сайт сообщает сам (латиница), иначе из хоста."""
    text = title.strip().lower()
    if text and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", text):
        return key_from_host(text)
    if text and not re.search(r"[^\x00-\x7f]", text):
        slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
        if slug:
            return slug[:40].strip("-")
    return key_from_host(host)
