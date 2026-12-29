from app.api.docs_page import CANONICAL, render_docs


def test_descriptive_swagger_shell_preserves_existing_ui():
    text = render_docs(openapi_url="/openapi.json",
                       oauth2_redirect_url="/api/docs/oauth2-redirect").body.decode()
    head = text.split("</head>")[0]
    assert '<html lang="en">' in head
    assert '<meta name="description"' in head
    assert f'<link rel="canonical" href="{CANONICAL}">' in head
    assert '<meta property="og:image"' in head
    assert '"@type":"WebPage"' in head
    assert '<h1>ANCAP Core API reference</h1>' in text
    assert '<div id="swagger-ui">' in text
    assert "SwaggerUIBundle" in text
    assert "url: '/openapi.json'" in text
    assert "oauth2RedirectUrl: window.location.origin + '/api/docs/oauth2-redirect'" in text
