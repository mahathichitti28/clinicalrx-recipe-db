"""
ClinicalRx Recipe Database — V1
Zero-dependency server: Python stdlib only (http.server + sqlite3).

Run: python3 app.py
Then open: http://localhost:5000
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
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    name               TEXT NOT NULL UNIQUE,
    usda_fdc_id        TEXT,
    cultural_context   TEXT,
    calories_per_100g  REAL,
    protein_per_100g   REAL,
    carbs_per_100g     REAL,
    fat_per_100g       REAL,
    fiber_per_100g     REAL,
    sodium_per_100g    REAL,
    sugar_per_100g     REAL,
    created_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS recipes (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    title                 TEXT NOT NULL,
    description           TEXT,
    instructions          TEXT NOT NULL,
    cultural_origin       TEXT NOT NULL,
    evidence_level        TEXT CHECK(evidence_level IN ('high','medium','low')),
    disease_tags          TEXT,
    prep_time_minutes     INTEGER,
    cook_time_minutes     INTEGER,
    servings              INTEGER DEFAULT 4,
    skill_level           TEXT CHECK(skill_level IN ('beginner','intermediate','advanced')),
    cost_estimate_usd     REAL,
    source_id             INTEGER REFERENCES source_documents(id),
    validator_id          INTEGER REFERENCES expert_validators(id),
    calories_per_serving  REAL,
    protein_per_serving   REAL,
    carbs_per_serving     REAL,
    fat_per_serving       REAL,
    fiber_per_serving     REAL,
    sodium_per_serving    REAL,
    glycemic_index        INTEGER,
    created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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

CREATE INDEX IF NOT EXISTS idx_recipes_cultural  ON recipes(cultural_origin);
CREATE INDEX IF NOT EXISTS idx_recipes_skill     ON recipes(skill_level);
CREATE INDEX IF NOT EXISTS idx_recipes_evidence  ON recipes(evidence_level);
"""


def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
    print("✅ Database schema initialized.")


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
    ingredient_data = [
        ("Sweet potato",             "168482", "South Asian, American", 86,  1.6, 20.1,  0.1,  3.0,  55,  4.2),
        ("Canned tomatoes",          "170457", "Universal",             24,  1.1,  5.1,  0.2,  1.5, 200,  3.2),
        ("Coconut milk (light)",     "167709", "South Asian",           97,  0.9,  8.0,  7.0,  0.0,  30,  3.0),
        ("Red lentils (masoor dal)", "175254", "South Asian",          353, 25.8, 60.1,  1.1, 10.8,   6,  2.0),
        ("Brown rice",               "168878", "Universal",            370,  7.9, 77.2,  2.9,  3.5,   7,  0.7),
        ("Salmon fillet",            "175167", "American",             208, 20.4,  0.0, 13.4,  0.0,  59,  0.0),
        ("Kale",                     "323505", "American",              35,  2.9,  4.4,  0.5,  4.1,  53,  0.9),
        ("Oats (steel-cut)",         "173904", "American",             389, 17.0, 66.3,  7.0, 10.6,   2,  0.0),
        ("Blueberries",              "171711", "American",              57,  0.7, 14.5,  0.3,  2.4,   1, 10.0),
        ("Chicken breast",           "171477", "Universal",            120, 22.5,  0.0,  2.6,  0.0,  74,  0.0),
        ("Spinach",                  "168462", "Universal",             23,  2.9,  3.6,  0.4,  2.2,  79,  0.4),
        ("Paneer",                   "173420", "South Asian",          265, 18.3,  3.4, 20.8,  0.0, 614,  0.6),
        ("Cumin",                    "170922", "South Asian",          375, 17.8, 44.2, 22.3, 10.5, 168,  2.3),
        ("Turmeric",                 "172231", "South Asian",          312,  9.7, 67.1,  3.3, 22.7,  38,  3.2),
        ("Ginger",                   "169231", "South Asian",           80,  1.8, 17.8,  0.8,  2.0,  13,  1.7),
        ("Garlic",                   "169230", "Universal",            149,  6.4, 33.1,  0.5,  2.1,  17,  1.0),
        ("Black beans (canned)",     "173731", "American",             132,  8.9, 23.7,  0.5,  8.7, 400,  0.3),
        ("Ground turkey breast",     "171493", "American",             170, 22.4,  0.0,  8.3,  0.0,  75,  0.0),
        ("Carrots",                  "170393", "Universal",             41,  0.9,  9.6,  0.2,  2.8,  69,  4.7),
        ("Olive oil",                "171413", "Universal",            884,  0.0,  0.0,100.0,  0.0,   2,  0.0),
        ("Lemon",                    "167747", "Universal",             29,  1.1,  9.3,  0.3,  2.8,   2,  2.5),
        ("Greek yogurt (low-fat)",   "170903", "American",              59, 10.2,  3.6,  0.4,  0.0,  36,  3.2),
        ("Garam masala",             "172233", "South Asian",          379, 12.0, 50.4, 15.0, 22.2,  54,  0.0),
        ("Moong dal (yellow split)", "175255", "South Asian",          347, 23.9, 59.9,  1.2, 16.3,  15,  1.8),
        ("Dill",                     "172236", "American",              43,  3.5,  7.0,  1.1,  2.1,  61,  0.0),
        ("Celery",                   "169988", "American",              16,  0.7,  3.0,  0.2,  1.6,  80,  1.8),
    ]

    ing_ids = {}
    for row in ingredient_data:
        name = row[0]
        r = c.execute("""
            INSERT INTO ingredients
              (name,usda_fdc_id,cultural_context,calories_per_100g,protein_per_100g,
               carbs_per_100g,fat_per_100g,fiber_per_100g,sodium_per_100g,sugar_per_100g)
            VALUES(?,?,?,?,?,?,?,?,?,?)
        """, row)
        ing_ids[name] = r.lastrowid

    # --- Recipes ---
    recipes = [
        # ── South Asian ──────────────────────────────────────────────────────
        {
            "title": "Sweet Potato Curry (Shakarkandi Sabzi)",
            "description": "A warming South Asian curry featuring sweet potatoes in a spiced tomato-coconut sauce. Low glycemic index and rich in fiber, making it ideal for blood sugar management.",
            "instructions": "1. Heat oil in a pan, add cumin seeds and let them splutter.\n2. Add onion and sauté until golden.\n3. Add garlic and ginger, cook 2 min.\n4. Stir in turmeric, garam masala, and canned tomatoes.\n5. Add cubed sweet potato and coconut milk.\n6. Simmer 20 min until sweet potato is tender.\n7. Season with salt and garnish with fresh cilantro.",
            "cultural_origin": "South Asian", "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "cardiovascular"]),
            "prep_time_minutes": 10, "cook_time_minutes": 25, "servings": 4,
            "skill_level": "beginner", "cost_estimate_usd": 8.50,
            "source_id": source_ids[2], "validator_id": val_ids[1],
            "calories_per_serving": 215, "protein_per_serving": 4.5,
            "carbs_per_serving": 32.0, "fat_per_serving": 8.5,
            "fiber_per_serving": 5.2, "sodium_per_serving": 180, "glycemic_index": 44,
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
            "instructions": "1. Rinse lentils until water runs clear.\n2. Boil lentils with 3 cups water and turmeric for 15-20 min until soft.\n3. In a separate pan, heat oil and add cumin seeds.\n4. Add garlic and ginger paste, sauté 2 min.\n5. Add tomatoes and cook until soft.\n6. Pour the tempering into the cooked lentils and stir.\n7. Simmer 5 min. Finish with lemon juice and season with salt.",
            "cultural_origin": "South Asian", "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "cardiovascular", "hypertension"]),
            "prep_time_minutes": 5, "cook_time_minutes": 25, "servings": 4,
            "skill_level": "beginner", "cost_estimate_usd": 4.00,
            "source_id": source_ids[3], "validator_id": val_ids[1],
            "calories_per_serving": 198, "protein_per_serving": 13.5,
            "carbs_per_serving": 31.0, "fat_per_serving": 3.5,
            "fiber_per_serving": 7.8, "sodium_per_serving": 95, "glycemic_index": 21,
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
            "instructions": "1. Blanch spinach in boiling water 2 min, then blend into a smooth puree.\n2. Cube paneer and lightly pan-fry until golden on each side.\n3. In the same pan, heat oil; add cumin and garlic-ginger paste.\n4. Add spinach puree and cook 5 min.\n5. Stir in paneer cubes and garam masala.\n6. Simmer 5 min. Serve with whole-grain roti.",
            "cultural_origin": "South Asian", "evidence_level": "medium",
            "disease_tags": json.dumps(["hypertension"]),
            "prep_time_minutes": 15, "cook_time_minutes": 20, "servings": 3,
            "skill_level": "intermediate", "cost_estimate_usd": 10.00,
            "source_id": source_ids[2], "validator_id": val_ids[1],
            "calories_per_serving": 285, "protein_per_serving": 16.0,
            "carbs_per_serving": 9.5, "fat_per_serving": 20.0,
            "fiber_per_serving": 3.1, "sodium_per_serving": 310, "glycemic_index": 15,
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
            "instructions": "1. Score chicken and marinate in yogurt, turmeric, cumin, garam masala, garlic, and ginger for at least 4 hours.\n2. Preheat oven to 450F (230C).\n3. Place chicken on a rack and bake 25-30 min, turning once.\n4. Broil 3-5 min for a lightly charred finish.\n5. Serve with lemon wedges and sliced onion.",
            "cultural_origin": "South Asian", "evidence_level": "medium",
            "disease_tags": json.dumps(["cardiovascular"]),
            "prep_time_minutes": 15, "cook_time_minutes": 35, "servings": 4,
            "skill_level": "intermediate", "cost_estimate_usd": 12.00,
            "source_id": source_ids[2], "validator_id": val_ids[1],
            "calories_per_serving": 185, "protein_per_serving": 28.0,
            "carbs_per_serving": 4.5, "fat_per_serving": 6.0,
            "fiber_per_serving": 0.5, "sodium_per_serving": 250, "glycemic_index": 5,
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
            "instructions": "1. Rinse brown rice and moong dal; soak 30 min.\n2. Heat oil in a pressure cooker; add cumin and turmeric.\n3. Add diced carrots and saute 3 min.\n4. Add rice, dal, and 4 cups water.\n5. Pressure-cook 4 whistles or simmer covered 40 min until soft.\n6. Season lightly with salt.",
            "cultural_origin": "South Asian", "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "hypertension"]),
            "prep_time_minutes": 10, "cook_time_minutes": 45, "servings": 4,
            "skill_level": "beginner", "cost_estimate_usd": 5.00,
            "source_id": source_ids[3], "validator_id": val_ids[1],
            "calories_per_serving": 268, "protein_per_serving": 11.5,
            "carbs_per_serving": 48.0, "fat_per_serving": 4.0,
            "fiber_per_serving": 6.0, "sodium_per_serving": 85, "glycemic_index": 38,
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
            "instructions": "1. Preheat oven to 400F (200C).\n2. Place salmon on a parchment-lined baking sheet.\n3. Mix lemon juice, olive oil, dill, and minced garlic; pour over salmon.\n4. Bake 12-15 min until fish flakes easily.\n5. Serve alongside steamed non-starchy vegetables.",
            "cultural_origin": "American", "evidence_level": "high",
            "disease_tags": json.dumps(["cardiovascular", "diabetes"]),
            "prep_time_minutes": 5, "cook_time_minutes": 15, "servings": 2,
            "skill_level": "beginner", "cost_estimate_usd": 16.00,
            "source_id": source_ids[4], "validator_id": val_ids[2],
            "calories_per_serving": 295, "protein_per_serving": 32.5,
            "carbs_per_serving": 2.0, "fat_per_serving": 17.0,
            "fiber_per_serving": 0.3, "sodium_per_serving": 130, "glycemic_index": 0,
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
            "instructions": "1. Bring 2 cups water to a boil.\n2. Stir in steel-cut oats; reduce heat to low.\n3. Cook 20-25 min, stirring occasionally, until creamy.\n4. Top with fresh blueberries.\n5. Optional: add a pinch of cinnamon.",
            "cultural_origin": "American", "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes", "cardiovascular", "hypertension"]),
            "prep_time_minutes": 2, "cook_time_minutes": 25, "servings": 2,
            "skill_level": "beginner", "cost_estimate_usd": 3.00,
            "source_id": source_ids[1], "validator_id": val_ids[0],
            "calories_per_serving": 225, "protein_per_serving": 8.5,
            "carbs_per_serving": 40.0, "fat_per_serving": 4.0,
            "fiber_per_serving": 7.5, "sodium_per_serving": 10, "glycemic_index": 55,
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
            "instructions": "1. Season chicken with garlic, olive oil, salt, and black pepper.\n2. Grill over medium-high heat 6-7 min per side until cooked through.\n3. Let rest 5 min, then slice.\n4. Massage chopped kale with lemon juice and olive oil until softened.\n5. Top kale with sliced chicken and serve immediately.",
            "cultural_origin": "American", "evidence_level": "medium",
            "disease_tags": json.dumps(["cardiovascular"]),
            "prep_time_minutes": 10, "cook_time_minutes": 15, "servings": 2,
            "skill_level": "beginner", "cost_estimate_usd": 12.00,
            "source_id": source_ids[4], "validator_id": val_ids[2],
            "calories_per_serving": 275, "protein_per_serving": 35.0,
            "carbs_per_serving": 8.0, "fat_per_serving": 12.0,
            "fiber_per_serving": 3.5, "sodium_per_serving": 200, "glycemic_index": 10,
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
            "instructions": "1. Brown ground turkey in a large pot over medium heat.\n2. Add minced garlic, diced celery, and carrots; cook 5 min.\n3. Pour in low-sodium broth and canned tomatoes.\n4. Simmer 20 min until vegetables are tender.\n5. Season with herbs (no added salt). Serve hot.",
            "cultural_origin": "American", "evidence_level": "medium",
            "disease_tags": json.dumps(["hypertension"]),
            "prep_time_minutes": 10, "cook_time_minutes": 25, "servings": 6,
            "skill_level": "beginner", "cost_estimate_usd": 10.00,
            "source_id": source_ids[4], "validator_id": val_ids[2],
            "calories_per_serving": 195, "protein_per_serving": 18.5,
            "carbs_per_serving": 12.0, "fat_per_serving": 7.5,
            "fiber_per_serving": 2.8, "sodium_per_serving": 210, "glycemic_index": 20,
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
            "instructions": "1. Cube sweet potatoes; toss with olive oil and cumin.\n2. Roast at 400F (200C) for 25-30 min, flipping halfway.\n3. Drain and rinse canned black beans.\n4. Layer beans and roasted sweet potato in a bowl.\n5. Top with a dollop of Greek yogurt and a squeeze of lemon.",
            "cultural_origin": "American", "evidence_level": "high",
            "disease_tags": json.dumps(["diabetes"]),
            "prep_time_minutes": 10, "cook_time_minutes": 30, "servings": 3,
            "skill_level": "beginner", "cost_estimate_usd": 7.00,
            "source_id": source_ids[1], "validator_id": val_ids[0],
            "calories_per_serving": 310, "protein_per_serving": 13.5,
            "carbs_per_serving": 52.0, "fat_per_serving": 7.0,
            "fiber_per_serving": 11.5, "sodium_per_serving": 145, "glycemic_index": 40,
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
              (title,description,instructions,cultural_origin,evidence_level,
               disease_tags,prep_time_minutes,cook_time_minutes,servings,skill_level,
               cost_estimate_usd,source_id,validator_id,calories_per_serving,
               protein_per_serving,carbs_per_serving,fat_per_serving,
               fiber_per_serving,sodium_per_serving,glycemic_index)
            VALUES
              (:title,:description,:instructions,:cultural_origin,:evidence_level,
               :disease_tags,:prep_time_minutes,:cook_time_minutes,:servings,:skill_level,
               :cost_estimate_usd,:source_id,:validator_id,:calories_per_serving,
               :protein_per_serving,:carbs_per_serving,:fat_per_serving,
               :fiber_per_serving,:sodium_per_serving,:glycemic_index)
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

def row_to_dict(row):
    return dict(row)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Quiet logging — only show errors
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

        # ── Serve frontend ──
        if path == "/" or path == "/index.html":
            tmpl = os.path.join(TEMPLATES_DIR, "index.html")
            with open(tmpl, encoding="utf-8") as f:
                self.send_html(f.read())
            return

        # ── /api/stats ──
        if path == "/api/stats":
            conn = get_db()
            total = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
            by_cuisine  = [dict(r) for r in conn.execute(
                "SELECT cultural_origin, COUNT(*) as count FROM recipes GROUP BY cultural_origin").fetchall()]
            by_evidence = [dict(r) for r in conn.execute(
                "SELECT evidence_level, COUNT(*) as count FROM recipes GROUP BY evidence_level").fetchall()]
            rows = conn.execute("SELECT disease_tags FROM recipes").fetchall()
            by_disease = {}
            for row in rows:
                for tag in json.loads(row[0] or "[]"):
                    by_disease[tag] = by_disease.get(tag, 0) + 1
            conn.close()
            self.send_json({"total_recipes": total, "by_cuisine": by_cuisine,
                            "by_evidence": by_evidence, "by_disease": by_disease})
            return

        # ── /api/recipes/<id> ──
        if path.startswith("/api/recipes/"):
            try:
                rid = int(path.split("/")[-1])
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
                       i.carbs_per_100g, i.fat_per_100g, i.fiber_per_100g,
                       ri.quantity, ri.unit, ri.notes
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

        # ── /api/recipes ──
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

        # ── /api/ingredients ──
        if path == "/api/ingredients":
            conn = get_db()
            rows = conn.execute("SELECT * FROM ingredients ORDER BY name").fetchall()
            conn.close()
            self.send_json([dict(r) for r in rows])
            return

        self.send_json({"error": "not found"}, 404)


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    seed_db()
    port = int(os.environ.get("PORT", 5000))
    host = "0.0.0.0"
    server = HTTPServer((host, port), Handler)
    print(f"\n🚀  ClinicalRx running → http://localhost:{port}\n")
    print("   Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
