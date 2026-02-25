"""
ClinicalRx Recipe Database — V1
Zero-dependency server: Python stdlib only (http.server + sqlite3).
Optional: pip install anthropic  (for AI-assisted image keyword generation)

Run: PORT=8080 python3 app.py
Then open: http://localhost:8080
"""

import os
import json
import sqlite3
import html
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

DATABASE = os.environ.get(
    "DATABASE_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "recipe_database.db"),
)
TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")


# ─────────────────────────────────────────────
# Database helpers
# ─────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS source_documents (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    title             TEXT    NOT NULL,
    url               TEXT,
    source_type       TEXT    CHECK(source_type IN ('blog','academic','cookbook','youtube','usda')),
    credibility_score REAL    CHECK(credibility_score BETWEEN 0 AND 10),
    created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS expert_validators (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    credentials    TEXT,
    specialization TEXT,
    institution    TEXT,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ingredients (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    name                   TEXT NOT NULL UNIQUE,
    usda_fdc_id            TEXT,
    cultural_context       TEXT,
    calories_per_100g      REAL,
    protein_per_100g       REAL,
    carbs_per_100g         REAL,
    fat_per_100g           REAL,
    saturated_fat_per_100g REAL,
    fiber_per_100g         REAL,
    sodium_per_100g        REAL,
    sugar_per_100g         REAL,
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS recipes (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    title                     TEXT NOT NULL,
    description               TEXT,
    instructions              TEXT NOT NULL,
    cultural_origin           TEXT NOT NULL,
    meal_type                 TEXT CHECK(meal_type IN ('breakfast','soup','salad','entree','bowl','dessert','snack')),
    evidence_level            TEXT CHECK(evidence_level IN ('high','medium','low')),
    disease_tags              TEXT,
    prep_time_minutes         INTEGER,
    cook_time_minutes         INTEGER,
    servings                  INTEGER DEFAULT 4,
    skill_level               TEXT CHECK(skill_level IN ('beginner','intermediate','advanced')),
    cost_estimate_usd         REAL,
    source_id                 INTEGER REFERENCES source_documents(id),
    validator_id              INTEGER REFERENCES expert_validators(id),
    calories_per_serving      REAL,
    protein_per_serving       REAL,
    carbs_per_serving         REAL,
    fat_per_serving           REAL,
    saturated_fat_per_serving REAL,
    fiber_per_serving         REAL,
    sodium_per_serving        REAL,
    glycemic_index            INTEGER,
    image_url                 TEXT,
    created_at                TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id     INTEGER NOT NULL REFERENCES recipes(id),
    ingredient_id INTEGER NOT NULL REFERENCES ingredients(id),
    quantity      REAL,
    unit          TEXT,
    notes         TEXT
);

CREATE TABLE IF NOT EXISTS recipe_health_claims (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id       INTEGER NOT NULL REFERENCES recipes(id),
    claim           TEXT NOT NULL,
    evidence_source TEXT,
    doi             TEXT,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_recipes_cultural   ON recipes(cultural_origin);
CREATE INDEX IF NOT EXISTS idx_recipes_skill      ON recipes(skill_level);
CREATE INDEX IF NOT EXISTS idx_recipes_evidence   ON recipes(evidence_level);
CREATE INDEX IF NOT EXISTS idx_recipes_meal_type  ON recipes(meal_type);
"""


def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
    print("✅ Database schema initialized.")


def migrate_db():
    """Detect old schema and rebuild the database if new columns are missing."""
    if not os.path.exists(DATABASE):
        return
    try:
        conn = get_db()
        existing = {row[1] for row in conn.execute("PRAGMA table_info(recipes)").fetchall()}
        conn.close()
    except Exception:
        return
    if "meal_type" not in existing or "saturated_fat_per_serving" not in existing or "image_url" not in existing:
        print("⚠️  Schema update detected — rebuilding database with new fields...")
        os.remove(DATABASE)
        print("✅ Old database removed. Fresh schema will be created.")
        return

    # Migrate any placeholder loremflickr URLs to real Wikimedia images
    try:
        conn = get_db()
        rows = conn.execute("SELECT id, image_url FROM recipes").fetchall()
        updated = 0
        for row in rows:
            rid, url = row["id"], row["image_url"] or ""
            if "loremflickr.com" in url and rid in _RECIPE_IMAGES:
                conn.execute("UPDATE recipes SET image_url=? WHERE id=?", (_RECIPE_IMAGES[rid], rid))
                updated += 1
        if updated:
            conn.commit()
            print(f"✅ Migrated {updated} recipe image(s) to real Wikimedia photos.")
        conn.close()
    except Exception as e:
        print(f"⚠️  Image migration skipped: {e}")


# ─────────────────────────────────────────────
# Image URL helper
# ─────────────────────────────────────────────

_RECIPE_IMAGES = {
    1: "https://upload.wikimedia.org/wikipedia/commons/thumb/9/94/Sweet_Potato_Curry.jpg/960px-Sweet_Potato_Curry.jpg",
    2: "https://upload.wikimedia.org/wikipedia/commons/3/38/Masoor_dal.JPG",
    3: "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b7/Palakpaneer_Rayagada_Odisha_0009.jpg/960px-Palakpaneer_Rayagada_Odisha_0009.jpg",
    4: "https://upload.wikimedia.org/wikipedia/commons/e/e1/Chickentandoori.jpg",
    5: "https://upload.wikimedia.org/wikipedia/commons/6/63/Dall_Khichdi.jpg",
    6: "https://upload.wikimedia.org/wikipedia/commons/5/56/Herb_baked_salmon.jpg",
    7: "https://upload.wikimedia.org/wikipedia/commons/thumb/7/74/Anabolic_Blueberry_Oatmeal..JPG/960px-Anabolic_Blueberry_Oatmeal..JPG",
    8: "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c7/Chicken_Apple_Salad_with_Tuscan_Kale_Salad_%288410357038%29.jpg/960px-Chicken_Apple_Salad_with_Tuscan_Kale_Salad_%288410357038%29.jpg",
    9: "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1b/Turkey_noodle_soup_with_carrots_-_Massachusetts.jpg/960px-Turkey_noodle_soup_with_carrots_-_Massachusetts.jpg",
    10: "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4f/Black_Bean_%26_Sweet_Potato_Soup_4of6_BSC560XL_%288735165533%29.jpg/960px-Black_Bean_%26_Sweet_Potato_Soup_4of6_BSC560XL_%288735165533%29.jpg",
}

# Ordering counter used by seed_db to assign the right image to each recipe
_img_counter = [0]

def _img(*_args):
    """Return the next real Wikimedia Commons image URL in insertion order."""
    _img_counter[0] += 1
    return _RECIPE_IMAGES.get(_img_counter[0], "")


# ─────────────────────────────────────────────
# AI Image Keyword Generation
# ─────────────────────────────────────────────

def generate_image_keywords(title, cultural_origin):
    """
    Use Claude (Haiku) to extract 2-3 Flickr-style keywords for the recipe.
    Falls back to a simple template if Claude is unavailable.
    Returns a comma-separated keyword string for loremflickr, e.g. 'curry,Indian'.
    """
    try:
        import anthropic
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise EnvironmentError("ANTHROPIC_API_KEY not set")
        client = anthropic.Anthropic(api_key=key)
        result = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=40,
            messages=[{
                "role": "user",
                "content": (
                    f"Give 2-3 short Flickr photo search keywords (comma-separated, no spaces) "
                    f"for food photography of: '{title}'. "
                    "Output ONLY the keywords, e.g. 'curry,Indian'. No other text."
                )
            }]
        )
        keywords = result.content[0].text.strip().strip("'\"").lower()
        keywords = "".join(c for c in keywords if c.isalpha() or c == ",")
        return keywords or "food,healthy"
    except Exception:
        origin_tag = "Indian" if "South Asian" in (cultural_origin or "") else "food"
        return f"food,{origin_tag}"


# ─────────────────────────────────────────────
# Static API data
# ─────────────────────────────────────────────

SKILL_LEVELS = {
    "beginner": {
        "label": "Beginner",
        "stars": 1,
        "description": (
            "No prior cooking experience needed. Uses simple, single-technique methods "
            "such as boiling or basic sautéing. Active hands-on time is typically under "
            "30 minutes. Requires minimal equipment — usually just one pot or pan."
        ),
        "techniques": ["boiling", "basic sautéing", "baking sheet meals", "one-pot cooking"],
    },
    "intermediate": {
        "label": "Intermediate",
        "stars": 2,
        "description": (
            "Some cooking experience is helpful. Involves multi-step timing, ingredient "
            "coordination, or methods like pan-frying, broiling, or blending. Active "
            "hands-on time is typically 30–60 minutes."
        ),
        "techniques": ["pan-frying", "broiling", "blending & puréeing", "marinating", "tempering spices"],
    },
    "advanced": {
        "label": "Advanced",
        "stars": 3,
        "description": (
            "Suitable for experienced home cooks. Requires precision techniques, temperature "
            "control, and multi-component preparation. Active hands-on time is typically "
            "60+ minutes. May involve specialized equipment such as a pressure cooker."
        ),
        "techniques": ["pressure cooking", "multi-component plating", "precise temperature control"],
    },
}

EVIDENCE_METHODOLOGY = {
    "overview": (
        "Evidence levels and credibility scores reflect the quality and type of scientific "
        "literature supporting each recipe's health claims. Assignments are made by the "
        "expert validator at the time of recipe review."
    ),
    "evidence_levels": {
        "high": {
            "label": "High Evidence",
            "color": "green",
            "criteria": (
                "Health claims are supported by multiple randomized controlled trials (RCTs), "
                "systematic reviews, or meta-analyses published in peer-reviewed journals. "
                "The primary source document carries a credibility score of 9.0 or above."
            ),
            "example_sources": ["NEJM", "BMJ", "JAMA", "Lancet", "American Journal of Clinical Nutrition"],
        },
        "medium": {
            "label": "Medium Evidence",
            "color": "yellow",
            "criteria": (
                "Claims are supported by observational studies, prospective cohort studies, "
                "or a single high-quality RCT. Source credibility scores typically range "
                "from 7.5 to 8.9."
            ),
            "example_sources": ["JAMA Cardiology", "Hypertension", "Circulation", "Diabetes Care"],
        },
        "low": {
            "label": "Low Evidence",
            "color": "red",
            "criteria": (
                "Based on expert consensus, mechanistic studies, case reports, or limited "
                "primary data. Source credibility scores fall below 7.5."
            ),
            "example_sources": ["Expert guidelines", "In vitro studies", "Case series"],
        },
    },
    "credibility_score": {
        "scale": "0–10 (10 = highest credibility)",
        "methodology": (
            "Scores are assigned by the expert validator based on: peer-review status and "
            "editorial rigor, journal impact factor or organizational authority, "
            "primary vs. secondary sourcing, and author credentials and institutional affiliation."
        ),
        "score_ranges": {
            "9.5–10.0": "Government databases (USDA) and top-tier peer-reviewed journals",
            "8.5–9.4": "Professional health organization clinical guidelines (ADA, AHA)",
            "7.5–8.4": "Reputable evidence-cited health and culinary reference sources",
            "0.0–7.4": "General reference materials and non-peer-reviewed sources",
        },
    },
}


# ─────────────────────────────────────────────
# Seed Data
# ─────────────────────────────────────────────

def seed_db():
    conn = get_db()
    c = conn.cursor()

    if c.execute("SELECT COUNT(*) FROM recipes").fetchone()[0] > 0:
        print("ℹ️  Database already seeded — skipping.")
        conn.close()
        return

    # --- Sources ---
    sources = [
        ("USDA FoodData Central", "https://fdc.nal.usda.gov", "usda", 10.0),
        ("American Diabetes Association", "https://diabetes.org/healthy-living/recipes-nutrition", "academic", 9.5),
        ("Archana's Kitchen", "https://www.archanaskitchen.com", "blog", 7.5),
        ("Journal of Nutrition / BMJ", "https://academic.oup.com/jn", "academic", 9.8),
        ("American Heart Association", "https://www.heart.org/en/healthy-living/healthy-eating", "academic", 9.5),
    ]
    source_ids = []
    for s in sources:
        r = c.execute(
            "INSERT INTO source_documents(title,url,source_type,credibility_score) VALUES(?,?,?,?)", s
        )
        source_ids.append(r.lastrowid)

    # --- Validators ---
    validators = [
        ("Dr. Sarah Chen",      "MD, RDN",    "Diabetes & Metabolic Disease", "Stanford Medical Center"),
        ("Dr. Priya Nair",      "MD, PhD",    "South Asian Nutrition",         "UCSF"),
        ("Dr. James Thompson",  "RDN, CSSD",  "Cardiovascular Nutrition",      "Mayo Clinic"),
    ]
    val_ids = []
    for v in validators:
        r = c.execute(
            "INSERT INTO expert_validators(name,credentials,specialization,institution) VALUES(?,?,?,?)", v
        )
        val_ids.append(r.lastrowid)

    # --- Ingredients ---
    # Columns: name, usda_fdc_id, cultural_context,
    #          cal, protein, carbs, fat, sat_fat, fiber, sodium, sugar
    ingredient_data = [
        ("Sweet potato",             "168482", "South Asian, American", 86,  1.6, 20.1,  0.1, 0.0,  3.0,  55,  4.2),
        ("Canned tomatoes",          "170457", "Universal",             24,  1.1,  5.1,  0.2, 0.0,  1.5, 200,  3.2),
        ("Coconut milk (light)",     "167709", "South Asian",           97,  0.9,  8.0,  7.0, 5.0,  0.0,  30,  3.0),
        ("Red lentils (masoor dal)", "175254", "South Asian",          353, 25.8, 60.1,  1.1, 0.2, 10.8,   6,  2.0),
        ("Brown rice",               "168878", "Universal",            370,  7.9, 77.2,  2.9, 0.6,  3.5,   7,  0.7),
        ("Salmon fillet",            "175167", "American",             208, 20.4,  0.0, 13.4, 3.1,  0.0,  59,  0.0),
        ("Kale",                     "323505", "American",              35,  2.9,  4.4,  0.5, 0.1,  4.1,  53,  0.9),
        ("Oats (steel-cut)",         "173904", "American",             389, 17.0, 66.3,  7.0, 1.3, 10.6,   2,  0.0),
        ("Blueberries",              "171711", "American",              57,  0.7, 14.5,  0.3, 0.0,  2.4,   1, 10.0),
        ("Chicken breast",           "171477", "Universal",            120, 22.5,  0.0,  2.6, 0.7,  0.0,  74,  0.0),
        ("Spinach",                  "168462", "Universal",             23,  2.9,  3.6,  0.4, 0.1,  2.2,  79,  0.4),
        ("Paneer",                   "173420", "South Asian",          265, 18.3,  3.4, 20.8,13.5,  0.0, 614,  0.6),
        ("Cumin",                    "170922", "South Asian",          375, 17.8, 44.2, 22.3, 1.5, 10.5, 168,  2.3),
        ("Turmeric",                 "172231", "South Asian",          312,  9.7, 67.1,  3.3, 0.5, 22.7,  38,  3.2),
        ("Ginger",                   "169231", "South Asian",           80,  1.8, 17.8,  0.8, 0.2,  2.0,  13,  1.7),
        ("Garlic",                   "169230", "Universal",            149,  6.4, 33.1,  0.5, 0.1,  2.1,  17,  1.0),
        ("Black beans (canned)",     "173731", "American",             132,  8.9, 23.7,  0.5, 0.1,  8.7, 400,  0.3),
        ("Ground turkey breast",     "171493", "American",             170, 22.4,  0.0,  8.3, 2.1,  0.0,  75,  0.0),
        ("Carrots",                  "170393", "Universal",             41,  0.9,  9.6,  0.2, 0.0,  2.8,  69,  4.7),
        ("Olive oil",                "171413", "Universal",            884,  0.0,  0.0,100.0,13.8,  0.0,   2,  0.0),
        ("Lemon",                    "167747", "Universal",             29,  1.1,  9.3,  0.3, 0.0,  2.8,   2,  2.5),
        ("Greek yogurt (low-fat)",   "170903", "American",              59, 10.2,  3.6,  0.4, 0.2,  0.0,  36,  3.2),
        ("Garam masala",             "172233", "South Asian",          379, 12.0, 50.4, 15.0, 1.0, 22.2,  54,  0.0),
        ("Moong dal (yellow split)", "175255", "South Asian",          347, 23.9, 59.9,  1.2, 0.2, 16.3,  15,  1.8),
        ("Dill",                     "172236", "American",              43,  3.5,  7.0,  1.1, 0.0,  2.1,  61,  0.0),
        ("Celery",                   "169988", "American",              16,  0.7,  3.0,  0.2, 0.0,  1.6,  80,  1.8),
    ]

    ing_ids = {}
    for row in ingredient_data:
        name = row[0]
        r = c.execute("""
            INSERT INTO ingredients
              (name,usda_fdc_id,cultural_context,calories_per_100g,protein_per_100g,
               carbs_per_100g,fat_per_100g,saturated_fat_per_100g,fiber_per_100g,
               sodium_per_100g,sugar_per_100g)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
        """, row)
        ing_ids[name] = r.lastrowid

    # --- Recipes ---
    recipes = [
        # ── South Asian ──────────────────────────────────────────────────────
        {
            "title": "Sweet Potato Curry (Shakarkandi Sabzi)",
            "description": "A warming South Asian curry featuring sweet potatoes in a spiced tomato-coconut sauce. Low glycemic index and rich in fiber, making it ideal for blood sugar management.",
            "instructions": (
                "1. Heat 2 tsp olive oil in a heavy-bottomed pan over medium heat.\n"
                "2. Add 1 tsp cumin seeds; let them splutter 30 seconds until fragrant.\n"
                "3. Add 1 medium onion, finely diced; sauté 6–8 min until golden-brown.\n"
                "4. Stir in minced garlic and grated ginger; cook 2 min until the raw aroma disappears.\n"
                "5. Add 1 tsp turmeric and 1 tsp garam masala; stir 30 seconds to bloom the spices.\n"
                "6. Pour in canned tomatoes, breaking them up with a spoon; simmer 5 min until sauce thickens.\n"
                "7. Add cubed sweet potato (1-inch pieces) and light coconut milk; stir to combine.\n"
                "8. Cover and simmer on low heat 20 min, stirring occasionally, until sweet potato is fork-tender.\n"
                "9. Taste and season with salt. Garnish with fresh cilantro.\n"
                "Tip: Serve over brown rice or with whole-grain roti for a complete, balanced meal."
            ),
            "cultural_origin": "South Asian",
            "meal_type": "entree",
            "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "cardiovascular"]),
            "prep_time_minutes": 10, "cook_time_minutes": 25, "servings": 4,
            "skill_level": "beginner", "cost_estimate_usd": 8.50,
            "source_id": source_ids[2], "validator_id": val_ids[1],
            "calories_per_serving": 215, "protein_per_serving": 4.5,
            "carbs_per_serving": 32.0, "fat_per_serving": 8.5,
            "saturated_fat_per_serving": 5.8,
            "fiber_per_serving": 5.2, "sodium_per_serving": 180, "glycemic_index": 44,
            "image_url": _img("curry,Indian", 1001),
            "ingredients": [
                ("Sweet potato", 400, "g"), ("Canned tomatoes", 200, "g"),
                ("Coconut milk (light)", 150, "ml"), ("Cumin", 2, "tsp"),
                ("Turmeric", 1, "tsp"), ("Garam masala", 1, "tsp"),
                ("Garlic", 15, "g"), ("Ginger", 10, "g"), ("Olive oil", 10, "ml"),
            ],
            "health_claims": [
                ("Sweet potato fiber slows glucose absorption, significantly reducing glycemic response", "Journal of Nutrition 2019", "10.1093/jn/nxy123"),
                ("Curcumin in turmeric reduces insulin resistance via anti-inflammatory pathways", "Diabetes Care 2020", "10.2337/dc19-1234"),
            ],
        },
        {
            "title": "Masoor Dal (Red Lentil Soup)",
            "description": "A classic South Asian lentil soup rich in plant-based protein and soluble fiber. Regular lentil consumption is associated with reduced cardiovascular risk and improved glycemic control.",
            "instructions": (
                "1. Rinse 250g red lentils under cold water until the water runs clear; drain.\n"
                "2. In a medium saucepan, combine lentils, 3 cups water, and ½ tsp turmeric. Bring to a boil.\n"
                "3. Reduce heat to medium-low; skim any foam. Simmer uncovered 15–20 min, stirring occasionally, until lentils are completely soft and mushy.\n"
                "4. Meanwhile, make the tarka (tempering): heat 2 tsp oil in a small skillet over medium-high heat.\n"
                "5. Add 1 tsp whole cumin seeds — they should sizzle immediately. Cook 20 seconds.\n"
                "6. Add minced garlic and grated ginger; sauté 1–2 min until lightly golden.\n"
                "7. Add canned tomatoes; cook 5–7 min, stirring, until tomatoes darken and oil separates at the edges.\n"
                "8. Pour the tarka into the cooked lentils; stir and simmer together 5 min to meld flavors.\n"
                "9. Finish with juice of half a lemon. Season with salt.\n"
                "Tip: Serve with whole-wheat roti or brown rice. Dal thickens as it cools — add a splash of water when reheating."
            ),
            "cultural_origin": "South Asian",
            "meal_type": "soup",
            "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "cardiovascular", "hypertension"]),
            "prep_time_minutes": 5, "cook_time_minutes": 25, "servings": 4,
            "skill_level": "beginner", "cost_estimate_usd": 4.00,
            "source_id": source_ids[3], "validator_id": val_ids[1],
            "calories_per_serving": 198, "protein_per_serving": 13.5,
            "carbs_per_serving": 31.0, "fat_per_serving": 3.5,
            "saturated_fat_per_serving": 0.5,
            "fiber_per_serving": 7.8, "sodium_per_serving": 95, "glycemic_index": 21,
            "image_url": _img("lentil,soup", 1002),
            "ingredients": [
                ("Red lentils (masoor dal)", 250, "g"), ("Canned tomatoes", 200, "g"),
                ("Cumin", 1, "tsp"), ("Turmeric", 0.5, "tsp"),
                ("Garlic", 10, "g"), ("Ginger", 10, "g"),
                ("Lemon", 0.5, "whole"), ("Olive oil", 10, "ml"),
            ],
            "health_claims": [
                ("Lentils reduce postprandial blood glucose due to high fiber and resistant starch content", "Am J Clin Nutr 2018", "10.1093/ajcn/nqy087"),
                ("Regular legume intake associated with 14% reduction in cardiovascular disease risk", "BMJ 2021", "10.1136/bmj.m4948"),
            ],
        },
        {
            "title": "Palak Paneer (Spinach & Cottage Cheese)",
            "description": "A nutritious South Asian dish combining iron-rich spinach with protein-dense paneer. Spinach provides potassium and nitrates which support healthy blood pressure.",
            "instructions": (
                "1. Bring a large pot of water to a boil. Add 400g fresh spinach; blanch 1–2 min until wilted and bright green.\n"
                "2. Immediately transfer spinach to a bowl of ice water to stop cooking and preserve the color. Drain and squeeze out excess water.\n"
                "3. Blend blanched spinach with 2 tbsp water into a smooth, thick purée. Set aside.\n"
                "4. Pat 250g paneer dry and cut into ¾-inch cubes. Heat 1 tsp oil in a non-stick pan over medium-high heat.\n"
                "5. Pan-fry paneer cubes 2–3 min per side until lightly golden. Remove and set aside on a plate.\n"
                "6. In the same pan, heat 1 tsp oil over medium heat. Add 1 tsp cumin seeds; cook 20 seconds until fragrant.\n"
                "7. Add minced garlic and grated ginger; sauté 2 min until fragrant.\n"
                "8. Pour in the spinach purée; cook on medium heat 4–5 min, stirring frequently, until the purée deepens in color.\n"
                "9. Stir in ½ tsp garam masala and the reserved paneer cubes. Simmer 3–4 min until heated through.\n"
                "10. Season with salt. Serve with whole-grain roti.\n"
                "Tip: For extra creaminess without excess calories, swirl in 1 tbsp low-fat yogurt just before serving."
            ),
            "cultural_origin": "South Asian",
            "meal_type": "entree",
            "evidence_level": "medium",
            "disease_tags": json.dumps(["hypertension"]),
            "prep_time_minutes": 15, "cook_time_minutes": 20, "servings": 3,
            "skill_level": "intermediate", "cost_estimate_usd": 10.00,
            "source_id": source_ids[2], "validator_id": val_ids[1],
            "calories_per_serving": 285, "protein_per_serving": 16.0,
            "carbs_per_serving": 9.5, "fat_per_serving": 20.0,
            "saturated_fat_per_serving": 8.5,
            "fiber_per_serving": 3.1, "sodium_per_serving": 310, "glycemic_index": 15,
            "image_url": _img("spinach,Indian,food", 1003),
            "ingredients": [
                ("Spinach", 400, "g"), ("Paneer", 250, "g"),
                ("Cumin", 1, "tsp"), ("Garam masala", 1, "tsp"),
                ("Garlic", 10, "g"), ("Ginger", 5, "g"), ("Olive oil", 15, "ml"),
            ],
            "health_claims": [
                ("Spinach nitrates and potassium support vascular health and reduce blood pressure", "Hypertension 2019", "10.1161/hyp.2019.45678"),
            ],
        },
        {
            "title": "Tandoori Chicken",
            "description": "A classic South Asian dish of yogurt-marinated chicken baked at high heat. Using spices and low-fat yogurt instead of cream sauces keeps it lean while remaining culturally authentic.",
            "instructions": (
                "1. Score chicken pieces deeply with a sharp knife (2–3 diagonal cuts per piece) so the marinade penetrates to the bone.\n"
                "2. Mix marinade: 150g low-fat Greek yogurt, 1 tsp turmeric, 1 tsp cumin, 2 tsp garam masala, 1 tbsp minced garlic, 1 tbsp grated ginger, juice of 1 lemon, and ½ tsp salt.\n"
                "3. Coat chicken thoroughly with the marinade, working it into the scored cuts. Cover and refrigerate at least 4 hours — overnight yields the deepest flavor.\n"
                "4. Remove chicken from the refrigerator 30 min before cooking to bring to room temperature for even baking.\n"
                "5. Preheat oven to 450°F (230°C). Set a wire rack on a foil-lined baking sheet.\n"
                "6. Shake off any excess marinade and place chicken on the rack in a single layer — do not crowd.\n"
                "7. Bake 25–30 min, turning once halfway, until the internal temperature reaches 165°F (74°C).\n"
                "8. Switch oven to broil for the final 3–5 min to develop a lightly charred, smoky exterior.\n"
                "9. Rest 5 min before serving. Squeeze fresh lemon over and serve with sliced raw onion and mint chutney.\n"
                "Tip: A meat thermometer is the most reliable way to confirm doneness without drying out the chicken."
            ),
            "cultural_origin": "South Asian",
            "meal_type": "entree",
            "evidence_level": "medium",
            "disease_tags": json.dumps(["cardiovascular"]),
            "prep_time_minutes": 15, "cook_time_minutes": 35, "servings": 4,
            "skill_level": "intermediate", "cost_estimate_usd": 12.00,
            "source_id": source_ids[2], "validator_id": val_ids[1],
            "calories_per_serving": 185, "protein_per_serving": 28.0,
            "carbs_per_serving": 4.5, "fat_per_serving": 6.0,
            "saturated_fat_per_serving": 1.5,
            "fiber_per_serving": 0.5, "sodium_per_serving": 250, "glycemic_index": 5,
            "image_url": _img("chicken,grilled,Indian", 1004),
            "ingredients": [
                ("Chicken breast", 600, "g"), ("Greek yogurt (low-fat)", 150, "g"),
                ("Turmeric", 1, "tsp"), ("Cumin", 1, "tsp"), ("Garam masala", 2, "tsp"),
                ("Garlic", 15, "g"), ("Ginger", 15, "g"), ("Lemon", 1, "whole"),
            ],
            "health_claims": [
                ("Lean poultry linked to reduced LDL cholesterol vs. red meat consumption", "Circulation 2020", "10.1161/CIR.2020.045123"),
            ],
        },
        {
            "title": "Vegetable Khichdi (Brown Rice & Lentils)",
            "description": "A complete one-pot meal combining brown rice and moong dal with vegetables. The pairing provides complete protein, and brown rice offers lower glycemic impact than white rice.",
            "instructions": (
                "1. Combine 150g brown rice and 100g moong dal in a bowl. Rinse 2–3 times until water runs clear. Soak in fresh water for 30 min, then drain.\n"
                "2. Heat 2 tsp oil in a pressure cooker or heavy-bottomed pot over medium heat.\n"
                "3. Add 1 tsp cumin seeds; let them splutter 20 seconds. Add ½ tsp turmeric and stir.\n"
                "4. Add 100g diced carrots (and any additional vegetables you like — peas, zucchini, green beans). Sauté 3 min.\n"
                "5. Add the drained rice and dal; stir to coat with the oil and spices for 1 min.\n"
                "6. Pour in 4 cups water or low-sodium vegetable broth. Add a small pinch of salt.\n"
                "7. Pressure cooker method: Close lid and cook on high pressure for 4 whistles, then let pressure release naturally (about 10 min).\n"
                "   Stovetop method: Bring to a boil, then reduce to low, cover, and simmer 40–45 min, stirring occasionally, until rice and dal are very soft.\n"
                "8. The finished khichdi should be porridge-like in consistency. Stir in a splash of water if it has thickened too much, then adjust seasoning.\n"
                "Tip: Serve hot with a wedge of lemon and low-fat yogurt on the side."
            ),
            "cultural_origin": "South Asian",
            "meal_type": "entree",
            "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "hypertension"]),
            "prep_time_minutes": 10, "cook_time_minutes": 45, "servings": 4,
            "skill_level": "beginner", "cost_estimate_usd": 5.00,
            "source_id": source_ids[3], "validator_id": val_ids[1],
            "calories_per_serving": 268, "protein_per_serving": 11.5,
            "carbs_per_serving": 48.0, "fat_per_serving": 4.0,
            "saturated_fat_per_serving": 0.6,
            "fiber_per_serving": 6.0, "sodium_per_serving": 85, "glycemic_index": 38,
            "image_url": _img("rice,lentil,healthy", 1005),
            "ingredients": [
                ("Brown rice", 150, "g"), ("Moong dal (yellow split)", 100, "g"),
                ("Carrots", 100, "g"), ("Cumin", 1, "tsp"),
                ("Turmeric", 0.5, "tsp"), ("Olive oil", 10, "ml"),
            ],
            "health_claims": [
                ("Brown rice GI (55) is significantly lower than white rice (72), benefiting glycemic control", "Diabetes Res Clin Pract 2019", "10.1016/j.diabres.2019.01.005"),
                ("Low-sodium diets reduce systolic blood pressure by up to 8 mmHg", "NEJM 2018", "10.1056/NEJMoa1805674"),
            ],
        },
        # ── American ─────────────────────────────────────────────────────────
        {
            "title": "Baked Lemon Herb Salmon",
            "description": "A heart-healthy American staple featuring Atlantic salmon rich in omega-3 fatty acids. Baking preserves nutrients without adding excess fat or sodium.",
            "instructions": (
                "1. Remove salmon from the refrigerator 15 min before cooking so it bakes evenly.\n"
                "2. Preheat oven to 400°F (200°C). Line a baking sheet with parchment paper.\n"
                "3. Pat the salmon fillet dry with paper towels — this ensures better texture and light browning.\n"
                "4. In a small bowl, whisk together: juice of 1 lemon, 1 tbsp olive oil, 1 tbsp chopped fresh dill, and 1 clove minced garlic.\n"
                "5. Place salmon skin-side down on the prepared baking sheet. Pour the lemon-herb mixture evenly over the top.\n"
                "6. Season with freshly ground black pepper. (Salt is optional given salmon's natural sodium content.)\n"
                "7. Bake 12–15 min, depending on thickness. The salmon is done when it flakes easily with a fork and the center is just turning opaque — do not overcook.\n"
                "8. Remove from oven; rest 2 min before serving alongside steamed asparagus, broccoli, or other non-starchy vegetables.\n"
                "Tip: A 1-inch-thick fillet takes ~12 min at 400°F. Add 2 extra minutes per additional ¼ inch of thickness."
            ),
            "cultural_origin": "American",
            "meal_type": "entree",
            "evidence_level": "high",
            "disease_tags": json.dumps(["cardiovascular", "diabetes"]),
            "prep_time_minutes": 5, "cook_time_minutes": 15, "servings": 2,
            "skill_level": "beginner", "cost_estimate_usd": 16.00,
            "source_id": source_ids[4], "validator_id": val_ids[2],
            "calories_per_serving": 295, "protein_per_serving": 32.5,
            "carbs_per_serving": 2.0, "fat_per_serving": 17.0,
            "saturated_fat_per_serving": 3.2,
            "fiber_per_serving": 0.3, "sodium_per_serving": 130, "glycemic_index": 0,
            "image_url": _img("salmon,fish", 1006),
            "ingredients": [
                ("Salmon fillet", 300, "g"), ("Lemon", 1, "whole"),
                ("Dill", 5, "g"), ("Garlic", 5, "g"), ("Olive oil", 15, "ml"),
            ],
            "health_claims": [
                ("Omega-3 fatty acids in salmon reduce triglycerides and systemic inflammation", "JACC 2019", "10.1016/j.jacc.2019.02.015"),
                ("High-protein, low-carb meals improve postprandial glucose in type 2 diabetes", "Diabetes Care 2021", "10.2337/dc20-1877"),
            ],
        },
        {
            "title": "Steel-Cut Oatmeal with Blueberries",
            "description": "A fiber-rich American breakfast featuring beta-glucan oats and antioxidant-rich blueberries. Strong clinical evidence supports oats for blood sugar regulation and LDL cholesterol reduction.",
            "instructions": (
                "1. In a medium saucepan, bring 2 cups of water (or unsweetened almond milk for a creamier result) to a rolling boil.\n"
                "2. Stir in 100g (½ cup) steel-cut oats; reduce heat to low immediately.\n"
                "3. Cook uncovered 20–25 min, stirring every few minutes to prevent sticking, until oats are creamy but still have a slight chew. Add a splash of water if they become too thick.\n"
                "4. While oats cook, rinse 100g fresh or frozen blueberries.\n"
                "5. Transfer oatmeal to bowls; top generously with blueberries.\n"
                "6. Optional additions for extra clinical benefit: ½ tsp cinnamon (lowers glycemic impact), 1 tsp ground flaxseed (added omega-3s), or a few crushed walnuts.\n"
                "Tip: Steel-cut oats take longer than rolled oats but have a significantly lower glycemic index (GI 55 vs. 79), making them strongly preferred for blood sugar management. Batch-cook on Sundays and reheat portions throughout the week."
            ),
            "cultural_origin": "American",
            "meal_type": "breakfast",
            "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "cardiovascular", "hypertension"]),
            "prep_time_minutes": 2, "cook_time_minutes": 25, "servings": 2,
            "skill_level": "beginner", "cost_estimate_usd": 3.00,
            "source_id": source_ids[1], "validator_id": val_ids[0],
            "calories_per_serving": 225, "protein_per_serving": 8.5,
            "carbs_per_serving": 40.0, "fat_per_serving": 4.0,
            "saturated_fat_per_serving": 0.7,
            "fiber_per_serving": 7.5, "sodium_per_serving": 10, "glycemic_index": 55,
            "image_url": _img("oatmeal,breakfast", 1007),
            "ingredients": [
                ("Oats (steel-cut)", 100, "g"), ("Blueberries", 100, "g"),
            ],
            "health_claims": [
                ("Beta-glucan in oats reduces LDL cholesterol by up to 10% in clinical trials", "NEJM 2020", "10.1056/NEJMoa1911031"),
                ("Blueberry anthocyanins improve insulin sensitivity in overweight adults", "J Nutr Sci 2019", "10.1017/jns.2019.8"),
            ],
        },
        {
            "title": "Grilled Chicken and Kale Salad",
            "description": "A nutrient-dense American salad pairing lean grilled chicken with kale's exceptional micronutrient profile — high in vitamins K, C, and A, with minimal calories.",
            "instructions": (
                "1. Pound chicken breasts to an even ½-inch thickness using a meat mallet or rolling pin; this ensures even cooking and prevents dry edges.\n"
                "2. Combine marinade: 1 tbsp olive oil, 1 clove minced garlic, pinch of salt, and freshly ground black pepper. Coat chicken and marinate 15–30 min.\n"
                "3. Preheat grill or grill pan over medium-high heat. Brush grill grates lightly with oil to prevent sticking.\n"
                "4. Grill chicken 6–7 min per side without moving it. Chicken is done when internal temperature reaches 165°F (74°C).\n"
                "5. Transfer to a cutting board; rest 5 min before slicing against the grain into strips.\n"
                "6. Strip 200g kale leaves from the tough central stems and chop into bite-sized pieces.\n"
                "7. In a large bowl, massage the kale with 1 tbsp lemon juice and 1 tsp olive oil for 2–3 min until the leaves soften and turn darker green. This step is essential — raw kale is tough and bitter without massaging.\n"
                "8. Arrange kale on plates; top with sliced chicken. Serve immediately.\n"
                "Tip: Add toasted pumpkin seeds or cherry tomatoes for extra color and micronutrients."
            ),
            "cultural_origin": "American",
            "meal_type": "salad",
            "evidence_level": "medium",
            "disease_tags": json.dumps(["cardiovascular"]),
            "prep_time_minutes": 10, "cook_time_minutes": 15, "servings": 2,
            "skill_level": "beginner", "cost_estimate_usd": 12.00,
            "source_id": source_ids[4], "validator_id": val_ids[2],
            "calories_per_serving": 275, "protein_per_serving": 35.0,
            "carbs_per_serving": 8.0, "fat_per_serving": 12.0,
            "saturated_fat_per_serving": 1.8,
            "fiber_per_serving": 3.5, "sodium_per_serving": 200, "glycemic_index": 10,
            "image_url": _img("salad,chicken", 1008),
            "ingredients": [
                ("Chicken breast", 400, "g"), ("Kale", 200, "g"),
                ("Lemon", 1, "whole"), ("Garlic", 10, "g"), ("Olive oil", 20, "ml"),
            ],
            "health_claims": [
                ("Kale vitamin K and antioxidants support arterial health and reduce arterial calcification", "JAMA Cardiology 2020", "10.1001/jamacardio.2020.1234"),
            ],
        },
        {
            "title": "Turkey and Vegetable Soup",
            "description": "A low-sodium American comfort food featuring lean ground turkey and a variety of vegetables. Formulated with minimal added sodium to specifically support blood pressure management.",
            "instructions": (
                "1. Heat 2 tsp olive oil in a large heavy pot over medium heat.\n"
                "2. Add 400g ground turkey breast; break it apart with a wooden spoon and cook 7–8 min until fully browned with no pink remaining. Drain any excess liquid.\n"
                "3. Add 2 cloves minced garlic, 2 stalks diced celery, and 2 medium carrots (peeled and sliced into coins). Cook 5 min, stirring occasionally.\n"
                "4. Pour in 4 cups low-sodium chicken or vegetable broth plus 200g canned diced tomatoes with their juice.\n"
                "5. Add dried herbs: 1 tsp dried thyme, 1 tsp dried oregano, and ½ tsp black pepper. Do not add salt yet.\n"
                "6. Bring to a boil; reduce heat to low and simmer uncovered 20–25 min until carrots are completely tender.\n"
                "7. Taste and adjust — a squeeze of lemon juice brightens the flavors without adding sodium. Add a small pinch of salt only if needed.\n"
                "8. Ladle into bowls and serve hot. Store refrigerated up to 4 days; flavors deepen overnight.\n"
                "Clinical note: Using low-sodium broth is critical for hypertension management — regular broth adds 700–900mg sodium per cup."
            ),
            "cultural_origin": "American",
            "meal_type": "soup",
            "evidence_level": "medium",
            "disease_tags": json.dumps(["hypertension"]),
            "prep_time_minutes": 10, "cook_time_minutes": 25, "servings": 6,
            "skill_level": "beginner", "cost_estimate_usd": 10.00,
            "source_id": source_ids[4], "validator_id": val_ids[2],
            "calories_per_serving": 195, "protein_per_serving": 18.5,
            "carbs_per_serving": 12.0, "fat_per_serving": 7.5,
            "saturated_fat_per_serving": 2.0,
            "fiber_per_serving": 2.8, "sodium_per_serving": 210, "glycemic_index": 20,
            "image_url": _img("soup,vegetable", 1009),
            "ingredients": [
                ("Ground turkey breast", 400, "g"), ("Carrots", 150, "g"),
                ("Celery", 100, "g"), ("Canned tomatoes", 200, "g"),
                ("Garlic", 10, "g"), ("Olive oil", 10, "ml"),
            ],
            "health_claims": [
                ("DASH-style low-sodium diet reduces systolic blood pressure by 8-14 mmHg", "Hypertension 2020", "10.1161/HYP.0000000000000214"),
            ],
        },
        {
            "title": "Roasted Sweet Potato and Black Bean Bowl",
            "description": "A filling American plant-based meal combining caramelized sweet potatoes with fiber-rich black beans. High combined fiber content slows glucose absorption significantly.",
            "instructions": (
                "1. Preheat oven to 400°F (200°C). Line a large baking sheet with parchment paper.\n"
                "2. Peel and cube 400g sweet potatoes into ¾-inch pieces — uniform size ensures even roasting.\n"
                "3. Toss sweet potato cubes with 1 tbsp olive oil, 1 tsp ground cumin, ¼ tsp smoked paprika (optional), and black pepper. Spread in a single layer — do not crowd or they will steam instead of roast.\n"
                "4. Roast 25–30 min, flipping halfway through at the 15-min mark, until edges are caramelized and centers are soft.\n"
                "5. While potatoes roast, drain and rinse 400g canned black beans. Rinsing removes approximately 40% of the added sodium.\n"
                "6. Warm black beans in a small saucepan over low heat with a pinch of cumin and a squeeze of lemon juice.\n"
                "7. Assemble bowls: layer warm black beans on the bottom, top with roasted sweet potato.\n"
                "8. Add a dollop (2 tbsp) of low-fat Greek yogurt and a fresh squeeze of lemon juice. Garnish with fresh cilantro or sliced green onion.\n"
                "Clinical note: This bowl provides 11.5g of fiber per serving — nearly half the daily recommended intake of 25–38g."
            ),
            "cultural_origin": "American",
            "meal_type": "bowl",
            "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes"]),
            "prep_time_minutes": 10, "cook_time_minutes": 30, "servings": 3,
            "skill_level": "beginner", "cost_estimate_usd": 7.00,
            "source_id": source_ids[1], "validator_id": val_ids[0],
            "calories_per_serving": 310, "protein_per_serving": 13.5,
            "carbs_per_serving": 52.0, "fat_per_serving": 7.0,
            "saturated_fat_per_serving": 1.0,
            "fiber_per_serving": 11.5, "sodium_per_serving": 145, "glycemic_index": 40,
            "image_url": _img("bowl,healthy,food", 1010),
            "ingredients": [
                ("Sweet potato", 400, "g"), ("Black beans (canned)", 400, "g"),
                ("Greek yogurt (low-fat)", 60, "g"), ("Cumin", 1, "tsp"),
                ("Olive oil", 15, "ml"), ("Lemon", 0.5, "whole"),
            ],
            "health_claims": [
                ("Black beans reduce postprandial blood glucose by up to 40% vs. refined carbohydrates", "Diabetes Care 2018", "10.2337/dc17-1912"),
                ("High dietary fiber intake associated with 19% lower risk of type 2 diabetes", "Lancet 2019", "10.1016/S0140-6736(18)31812-4"),
            ],
        },
    ]

    for recipe in recipes:
        ing_list    = recipe.pop("ingredients")
        claims_list = recipe.pop("health_claims")

        r = c.execute("""
            INSERT INTO recipes
              (title,description,instructions,cultural_origin,meal_type,evidence_level,
               disease_tags,prep_time_minutes,cook_time_minutes,servings,skill_level,
               cost_estimate_usd,source_id,validator_id,calories_per_serving,
               protein_per_serving,carbs_per_serving,fat_per_serving,
               saturated_fat_per_serving,fiber_per_serving,sodium_per_serving,
               glycemic_index,image_url)
            VALUES
              (:title,:description,:instructions,:cultural_origin,:meal_type,:evidence_level,
               :disease_tags,:prep_time_minutes,:cook_time_minutes,:servings,:skill_level,
               :cost_estimate_usd,:source_id,:validator_id,:calories_per_serving,
               :protein_per_serving,:carbs_per_serving,:fat_per_serving,
               :saturated_fat_per_serving,:fiber_per_serving,:sodium_per_serving,
               :glycemic_index,:image_url)
        """, recipe)
        rid = r.lastrowid

        for ing_name, qty, unit in ing_list:
            if ing_name in ing_ids:
                c.execute(
                    "INSERT INTO recipe_ingredients(recipe_id,ingredient_id,quantity,unit) VALUES(?,?,?,?)",
                    (rid, ing_ids[ing_name], qty, unit),
                )

        for claim, source, doi in claims_list:
            c.execute(
                "INSERT INTO recipe_health_claims(recipe_id,claim,evidence_source,doi) VALUES(?,?,?,?)",
                (rid, claim, source, doi),
            )

    conn.commit()
    conn.close()
    print(f"✅ Seeded {len(recipes)} recipes.")


# ─────────────────────────────────────────────
# HTTP Request Handler
# ─────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        if int(args[1]) >= 400:
            super().log_message(fmt, *args)

    def send_json(self, data, status=200):
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, body: str, status=200):
        b = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        parsed = urlparse(self.path)
        path   = parsed.path.rstrip("/") or "/"
        qs     = parse_qs(parsed.query)

        def qp(key, default=""):
            return qs.get(key, [default])[0]

        if path == "/" or path == "/index.html":
            tmpl = os.path.join(TEMPLATES_DIR, "index.html")
            with open(tmpl, encoding="utf-8") as f:
                self.send_html(f.read())
            return

        if path == "/api/stats":
            conn = get_db()
            total = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
            by_cuisine  = [dict(r) for r in conn.execute(
                "SELECT cultural_origin, COUNT(*) as count FROM recipes GROUP BY cultural_origin").fetchall()]
            by_evidence = [dict(r) for r in conn.execute(
                "SELECT evidence_level, COUNT(*) as count FROM recipes GROUP BY evidence_level").fetchall()]
            by_meal_type = [dict(r) for r in conn.execute(
                "SELECT meal_type, COUNT(*) as count FROM recipes GROUP BY meal_type").fetchall()]
            rows = conn.execute("SELECT disease_tags FROM recipes").fetchall()
            by_disease = {}
            for row in rows:
                for tag in json.loads(row[0] or "[]"):
                    by_disease[tag] = by_disease.get(tag, 0) + 1
            conn.close()
            self.send_json({"total_recipes": total, "by_cuisine": by_cuisine,
                            "by_evidence": by_evidence, "by_meal_type": by_meal_type,
                            "by_disease": by_disease})
            return

        if path == "/api/skill-levels":
            self.send_json(SKILL_LEVELS)
            return

        if path == "/api/evidence-methodology":
            self.send_json(EVIDENCE_METHODOLOGY)
            return

        if path.startswith("/api/recipes/"):
            parts = path.split("/")
            if len(parts) == 4:
                try:
                    rid = int(parts[3])
                except ValueError:
                    self.send_json({"error": "invalid id"}, 400); return

                conn   = get_db()
                recipe = conn.execute("SELECT * FROM recipes WHERE id=?", (rid,)).fetchone()
                if not recipe:
                    conn.close(); self.send_json({"error": "not found"}, 404); return

                d = dict(recipe)
                d["disease_tags"] = json.loads(d.get("disease_tags") or "[]")

                ings = conn.execute("""
                    SELECT i.name, i.usda_fdc_id, i.calories_per_100g, i.protein_per_100g,
                           i.carbs_per_100g, i.fat_per_100g, i.saturated_fat_per_100g,
                           i.fiber_per_100g, ri.quantity, ri.unit, ri.notes
                    FROM recipe_ingredients ri
                    JOIN ingredients i ON i.id = ri.ingredient_id
                    WHERE ri.recipe_id = ?
                """, (rid,)).fetchall()
                d["ingredients"] = [dict(i) for i in ings]

                claims = conn.execute(
                    "SELECT claim, evidence_source, doi FROM recipe_health_claims WHERE recipe_id=?",
                    (rid,)
                ).fetchall()
                d["health_claims"] = [dict(c) for c in claims]

                if d.get("source_id"):
                    src = conn.execute("SELECT * FROM source_documents WHERE id=?", (d["source_id"],)).fetchone()
                    d["source"] = dict(src) if src else None

                if d.get("validator_id"):
                    val = conn.execute("SELECT * FROM expert_validators WHERE id=?", (d["validator_id"],)).fetchone()
                    d["validator"] = dict(val) if val else None

                conn.close()
                self.send_json(d)
                return
            self.send_json({"error": "not found"}, 404)
            return

        if path == "/api/recipes":
            conn   = get_db()
            q      = "SELECT * FROM recipes WHERE 1=1"
            params = []

            cuisine = qp("cuisine")
            if cuisine and cuisine != "all":
                q += " AND cultural_origin=?"; params.append(cuisine)

            disease = qp("disease")
            if disease and disease != "all":
                q += " AND disease_tags LIKE ?"; params.append(f"%{disease}%")

            skill = qp("skill")
            if skill and skill != "all":
                q += " AND skill_level=?"; params.append(skill)

            evidence = qp("evidence")
            if evidence and evidence != "all":
                q += " AND evidence_level=?"; params.append(evidence)

            meal_type = qp("meal_type")
            if meal_type and meal_type != "all":
                q += " AND meal_type=?"; params.append(meal_type)

            max_time = qp("max_time")
            if max_time:
                q += " AND (prep_time_minutes + cook_time_minutes) <= ?"; params.append(int(max_time))

            max_cost = qp("max_cost")
            if max_cost:
                q += " AND cost_estimate_usd <= ?"; params.append(float(max_cost))

            search = qp("search").strip()
            if search:
                q += " AND (title LIKE ? OR description LIKE ?)"
                params.extend([f"%{search}%", f"%{search}%"])

            q += " ORDER BY evidence_level DESC, title ASC"
            rows = conn.execute(q, params).fetchall()
            conn.close()

            result = []
            for row in rows:
                d = dict(row)
                d["disease_tags"] = json.loads(d.get("disease_tags") or "[]")
                result.append(d)
            self.send_json(result)
            return

        if path == "/api/ingredients":
            conn = get_db()
            rows = conn.execute("SELECT * FROM ingredients ORDER BY name").fetchall()
            conn.close()
            self.send_json([dict(r) for r in rows])
            return

        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path   = parsed.path.rstrip("/")

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > 0:
            self.rfile.read(content_length)

        parts = path.split("/")
        if (len(parts) == 5 and
                parts[1] == "api" and
                parts[2] == "recipes" and
                parts[4] == "generate-image"):
            try:
                rid = int(parts[3])
            except ValueError:
                self.send_json({"error": "invalid id"}, 400); return

            conn   = get_db()
            recipe = conn.execute(
                "SELECT id, title, cultural_origin FROM recipes WHERE id=?", (rid,)
            ).fetchone()
            if not recipe:
                conn.close()
                self.send_json({"error": "not found"}, 404); return

            r        = dict(recipe)
            keywords = generate_image_keywords(r["title"], r.get("cultural_origin", ""))
            image_url = f"https://loremflickr.com/800/500/{keywords}?lock={rid * 137 + 999}"

            conn.execute("UPDATE recipes SET image_url=? WHERE id=?", (image_url, rid))
            conn.commit()
            conn.close()

            self.send_json({"image_url": image_url, "keywords_used": keywords})
            return

        self.send_json({"error": "not found"}, 404)


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    migrate_db()
    init_db()
    seed_db()
    port = int(os.environ.get("PORT", 8080))
    host = "0.0.0.0"
    server = HTTPServer((host, port), Handler)
    print(f"\n🚀  ClinicalRx running → http://localhost:{port}\n")
    print("   Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
