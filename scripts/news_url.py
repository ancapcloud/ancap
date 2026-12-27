from urllib.parse import parse_qsl


def article_key(part):
    params = sorted((k, v) for k, v in parse_qsl(part.query, keep_blank_values=True)
                    if not k.lower().startswith("utm_") and
                    k.lower() not in {"utm", "fbclid", "gclid", "msclkid"})
    return part.hostname.removeprefix("www."), part.path.rstrip("/"), tuple(params)
