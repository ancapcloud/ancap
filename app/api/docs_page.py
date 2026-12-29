"""Public, descriptive HTML shell for the existing Swagger UI."""
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

DESCRIPTION = (
    "Explore ANCAP Core API endpoints for accounts, AI workflows, model offers, "
    "ACP payment records and execution receipts using the interactive OpenAPI reference."
)
CANONICAL = "https://ancap.cloud/api/docs"
TITLE = "ANCAP Core API - Swagger UI"


def render_docs(*, openapi_url: str, oauth2_redirect_url: str) -> HTMLResponse:
    original = get_swagger_ui_html(
        openapi_url=openapi_url,
        title=TITLE,
        oauth2_redirect_url=oauth2_redirect_url,
    )
    content = original.body.decode("utf-8")
    content = content.replace("<html>", '<html lang="en">', 1)
    content = content.replace(
        '<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage","name":"ANCAP Core API reference","url":"https://ancap.cloud/api/docs"}</script>\n'
        "</head>",
        f'<meta name="description" content="{DESCRIPTION}">\n'
        f'<link rel="canonical" href="{CANONICAL}">\n'
        f'<meta property="og:title" content="{TITLE}">\n'
        f'<meta property="og:description" content="{DESCRIPTION}">\n'
        f'<meta property="og:url" content="{CANONICAL}">\n'
        '<meta property="og:type" content="website">\n'
        '<meta property="og:image" content="https://ancap.cloud/icons/icon-512.png">\n'
        "</head>",
        1,
    )
    content = content.replace(
        "<body>",
        '<body><header style="margin:1rem auto;max-width:1460px;padding:0 20px;font-family:sans-serif">'
        '<h1>ANCAP Core API reference</h1>'
        f'<p>{DESCRIPTION}</p>'
        '<p><a href="https://ancap.cloud/developers">Developer guide</a> · '
        '<a href="https://ancap.cloud/openapi.json">OpenAPI specification</a></p></header>',
        1,
    )
    return HTMLResponse(content)
