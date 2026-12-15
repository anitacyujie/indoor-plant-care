# Indoor Plant Care

A FastAPI backend for indoor plant care. The next milestone is a mobile workflow for recording care as you walk from pot to pot.

## What works today

Create, edit and delete products and growing media in SQLite. Explore the API in Swagger UI. The repository also includes a sourced reference list of 72 genera across 31 families.

The [current product API](docs/product.md) requires NPK for fertilizers and at least one label direction for every product. Its optional photo endpoint sends images to an external model when configured. Local CRUD and the test suite need no model key.

## Planned for v0.1

Register products manually, find pots in one list, record care across selected pots and undo mistakes. Quick registration will ask for brand, product name, role and physical form. A personal dose is optional. Label scanning will be disabled for this release.

- [Product requirements](docs/PRD.md) · [Spec #2 and implementation tickets](https://github.com/anitacyujie/indoor-plant-care/issues/2) · [Roadmap](docs/roadmap.md)
- [Glossary](GLOSSARY.md) · [Architecture and decisions](docs/architecture.md)
- [QA strategy](docs/qa/README.md) · [Proposed v0.1 cases](docs/qa/workspace.md) · [Commit checklist](docs/checklist.md)

## API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/products/draft` | Draft from 1–4 photos of one label. Live calls may incur charges. |
| `POST` | `/products` | Create a product: `201`, `409` if brand and name already exist, `422` if invalid |
| `GET` | `/products` | List products, sorted by brand then name, ignoring case |
| `GET` | `/products/{id}` | Get one product, `404` if not found |
| `PUT` | `/products/{id}` | Replace a product, including all label directions |
| `DELETE` | `/products/{id}` | Delete a product and its label directions: `204` |
| `POST` `GET` `PUT` `DELETE` | `/growing-media`, `/growing-media/{id}` | The same five operations for growing media; `409` on a duplicate name |

Interactive docs are served at `/docs` once the server is running.

## Run locally

From the repository root with Python 3.13 and PowerShell, run

```powershell
git config core.hooksPath .githooks
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
alembic upgrade head
fastapi dev app/main.py
```

On macOS or Linux, activate with `source .venv/bin/activate`. Open [Swagger UI](http://127.0.0.1:8000/docs) or check that [/health](http://127.0.0.1:8000/health) returns `{"status":"ok"}`. Keep this development server local.

Stop the server and run `python -m pytest -q` in the activated backend environment. The commit hook runs the suite and checks staged files for credentials and databases.

## License

MIT
