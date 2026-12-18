<a name="plant-care-guide"></a>

# Indoor Plant Care

[Quick start](#quick-start) · [Learn](docs/learn.md) · [Guides](docs/guides.md) · [Reference](docs/reference.md)

<a name="run-locally"></a>
<a name="tech-stack"></a>

## Quick start

Run the local API and get a successful [health check](docs/learn.md#health-check). Start in the repository root with Python 3.13.

1. Create the environment.

```shell
cd backend
python -m venv .venv
```

2. Activate it with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Install the dependencies, migrate the local database and start FastAPI.

```shell
python -m pip install -r requirements-dev.txt
alembic upgrade head
fastapi dev app/main.py
```

3. In a second terminal, run the following Python with the same environment. It calls [`GET /health`](docs/reference.md#get-health). You can also open [Swagger UI](http://127.0.0.1:8000/docs).

```python
import httpx

response = httpx.get("http://127.0.0.1:8000/health")
response.raise_for_status()
assert response.json() == {"status": "ok"}
print(response.json())
```

The local server starts without private access credentials. Try the [offline guides](docs/guides.md) to save and retrieve synthetic records in an isolated [owner session](docs/learn.md#owner-session).

<a name="data"></a>
<a name="data-model"></a>
<a name="design-decisions"></a>
<a name="development-notes"></a>
<a name="engineering"></a>
<a name="product"></a>
<a name="project-history"></a>
<a name="project-structure"></a>
<a name="roadmap"></a>
<a name="testing"></a>
<a name="api"></a>

## Project

The mobile view at `/` lets one owner add pots one at a time or from a pasted list, browse them in creation order, tap a drop to water, inspect history and undo a watering, register a product with only brand, name, role and form and edit those details without touching its label data, inspect products (each product's label data sits under its formulation) and growing media, through Google sign-in and Cloudflare Access. Private data stays unavailable without [access configuration](docs/reference.md#app_origin). Public registration and label scanning are disabled. Keep the development server local. For the mobile test, use installed Chrome or run `python -m playwright install chromium` in the active development environment. See [current API behavior](docs/reference.md) and the [planned v0.1 workflow](docs/PRD.md#v01-workflow).

Each watering creates a care operation keyed by request ID and a care event linked to a pot. Undo marks the operation and keeps both records. [Product care and batch actions](docs/roadmap.md) remain planned.

- [Requirements](docs/PRD.md) · [Spec and tickets](https://github.com/anitacyujie/indoor-plant-care/issues/2) · [Roadmap](docs/roadmap.md)
- [Glossary](GLOSSARY.md) · [Architecture and decisions](docs/architecture.md) · [Product internals](docs/product.md)
- [QA strategy](docs/qa/README.md) · [Documentation checks](docs/qa/documentation.md) · [Contributor checklist](docs/checklist.md) · [Agent instructions](AGENTS.md)

## License

MIT
