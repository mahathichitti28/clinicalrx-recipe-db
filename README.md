# ClinicalRx Recipe Database — V1

A searchable, evidence-based, culturally-sensitive recipe database for clinicians to prescribe culturally-appropriate dietary guidance.

## Features (V1)
- **10 sample recipes** — 5 South Asian, 5 American
- **Full nutrition data** per serving (calories, protein, carbs, fat, fiber, sodium)
- **Glycemic index** for each recipe
- **Disease tags**: diabetes, hypertension, cardiovascular
- **Evidence level** badges with linked health claims and DOI references
- **Expert validator** attribution
- **Source credibility scoring**
- **Searchable & filterable** interface (cuisine, condition, skill level, evidence level)

## Project Structure

```
recipe_db_v1/
├── app.py                  # Flask backend + SQLite DB schema + seed data
├── requirements.txt        # Python dependencies (just flask)
├── templates/
│   └── index.html          # Single-page frontend
└── recipe_database.db      # SQLite database (auto-created on first run)
```

## Setup & Run

### 1. Install Python dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the app
```bash
python app.py
```

The app will:
1. Auto-create and initialize `recipe_database.db`
2. Seed it with 10 sample recipes
3. Start the server at **http://localhost:5000**

Open your browser to `http://localhost:5000` to use the interface.

---

## Database Schema

| Table | Description |
|-------|-------------|
| `recipes` | Core recipe records with nutrition, metadata, and tags |
| `ingredients` | Ingredient-level nutrition data (USDA FDC linked) |
| `recipe_ingredients` | Junction table: recipe ↔ ingredient with quantity/unit |
| `recipe_health_claims` | Evidence-backed claims with DOI references |
| `source_documents` | Where the recipe came from, with credibility score |
| `expert_validators` | Clinician/dietitian credentials |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/recipes` | List recipes (supports filters: `cuisine`, `disease`, `skill`, `evidence`, `search`, `max_time`, `max_cost`) |
| `GET` | `/api/recipes/<id>` | Full recipe detail with ingredients, claims, source, validator |
| `GET` | `/api/stats` | Summary counts by cuisine, evidence level, disease |
| `GET` | `/api/ingredients` | Full ingredient list with nutrition data |

### Filter examples
```
GET /api/recipes?cuisine=South+Asian&disease=diabetes
GET /api/recipes?evidence=high&skill=beginner
GET /api/recipes?search=lentil
GET /api/recipes?max_time=30&max_cost=10
```

---

## Next Steps (V2 Roadmap)
- [ ] USDA FoodData Central API integration (live nutrition lookup per ingredient)
- [ ] LLM-based recipe parsing pipeline (paste any recipe → auto-extract ingredients)
- [ ] Web scraping pipeline for credible recipe sources
- [ ] User authentication for clinician accounts
- [ ] Patient-facing export / meal plan PDF generation
- [ ] Recipe submission + expert validation workflow
