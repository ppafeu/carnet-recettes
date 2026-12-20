import html
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECIPES_DIR = ROOT / "recettes"
INDEX_FILE = ROOT / "index.html"

KNOWN_MACROS = {
    "johan": "Recettes de Johan",
    "autres": "Autres Recettes",
}

KNOWN_CATEGORIES = {
    "plats": "Plats",
    "desserts": "Desserts",
    "recettes": "Desserts",
    "biscuits": "Biscuits",
    "gateaux": "Gâteaux",
}


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFD", text.lower())
    ascii_txt = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", ascii_txt).strip("-") or "divers"


def clean_text(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", "", raw)
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def normalize_macro(raw_title: str, explicit_slug: str = "") -> tuple[str, str]:
    title = raw_title.strip()
    slug = explicit_slug.strip() or slugify(title)
    if slug in ("recettes-de-johan", "johan") or "johan" in slug:
        return "johan", title or KNOWN_MACROS["johan"]
    if slug in ("autres-recettes", "autres") or slug == "autres":
        return "autres", title or KNOWN_MACROS["autres"]
    return slug, title or KNOWN_MACROS.get(slug, slug.replace("-", " ").capitalize())


def normalize_category(raw_title: str, explicit_slug: str = "") -> tuple[str, str]:
    title = raw_title.strip()
    slug = explicit_slug.strip() or slugify(title)
    if slug in ("recettes", "desserts"):
        return "desserts", title or "Desserts"
    if slug == "plats":
        return "plats", title or "Plats"
    if slug == "biscuits":
        return "biscuits", title or "Biscuits"
    if slug == "gateaux":
        return "gateaux", title or "Gâteaux"
    return slug, title or KNOWN_CATEGORIES.get(slug, slug.replace("-", " ").capitalize())


def parse_recipe_html(path: Path) -> dict:
    content = path.read_text(encoding="utf-8")
    recipe_id = path.stem

    body_id = re.search(r'<body[^>]*data-recipe-id="([^"]*)"', content)
    if body_id and body_id.group(1).strip():
        recipe_id = body_id.group(1).strip()

    # 1. Attributs explicites optionnels sur <body> (ex: data-macro="..." data-category="...")
    body_macro = re.search(r'<body[^>]*data-macro="([^"]*)"', content)
    body_cat = re.search(r'<body[^>]*data-category="([^"]*)"', content)
    explicit_macro_slug = body_macro.group(1).strip() if body_macro else ""
    explicit_cat_slug = body_cat.group(1).strip() if body_cat else ""

    # 2. Extraction depuis <span class="breadcrumb-badge">Macro • Catégorie</span>
    raw_macro_title = ""
    raw_cat_title = ""
    badge_m = re.search(r'<span class="breadcrumb-badge">(.*?)</span>', content, re.S)
    if badge_m:
        badge_txt = clean_text(badge_m.group(1))
        parts = [p.strip() for p in re.split(r"[•|/\u2022]", badge_txt) if p.strip()]
        if len(parts) >= 2:
            raw_macro_title, raw_cat_title = parts[0], parts[1]
        elif len(parts) == 1:
            raw_cat_title = parts[0]

    macro_slug, macro_title = normalize_macro(raw_macro_title or "Recettes de Johan", explicit_macro_slug)
    cat_slug, cat_title = normalize_category(raw_cat_title or "Plats", explicit_cat_slug)

    title_m = re.search(r'<h1 class="recipe-title[^"]*">(.*?)</h1>', content, re.S)
    title = clean_text(title_m.group(1)) if title_m else recipe_id

    portions_m = re.search(r'<div class="portions-banner">(.*?)</div>', content, re.S)
    portions_raw = clean_text(portions_m.group(1)) if portions_m else ""
    portions = re.sub(r"^Portions\s*:\s*", "", portions_raw, flags=re.I)

    macro_vals = re.findall(r'<span class="macro-value[^"]*">(.*?)</span>', content, re.S)
    kcal = clean_text(macro_vals[0]) if len(macro_vals) > 0 else ""
    p = clean_text(macro_vals[1]) if len(macro_vals) > 1 else ""
    g = clean_text(macro_vals[2]) if len(macro_vals) > 2 else ""
    l = clean_text(macro_vals[3]) if len(macro_vals) > 3 else ""
    estimated = '<div class="macro-note">' in content

    ingredients = {}
    for grp_m in re.finditer(
        r'<div class="ingredient-group">(.*?)</div>\s*(?=(?:<div class="ingredient-group">|</section>))',
        content,
        re.S,
    ):
        grp_html = grp_m.group(1)
        gt_m = re.search(r'<h3 class="ingredient-group-title">(.*?)</h3>', grp_html, re.S)
        group_name = clean_text(gt_m.group(1)) if gt_m else "Ingrédients"
        items = [clean_text(li) for li in re.findall(r"<li>(.*?)</li>", grp_html, re.S)]
        ingredients[group_name] = items

    steps_m = re.search(r'<ol class="steps-list">(.*?)</ol>', content, re.S)
    steps = []
    if steps_m:
        for li in re.findall(r"<li>(.*?)</li>", steps_m.group(1), re.S):
            steps.append(re.sub(r"\s+", " ", li).strip())

    notes_m = re.search(r'<aside class="recipe-notes"><strong>Notes[^<]*:</strong>\s*(.*?)</aside>', content, re.S)
    notes = clean_text(notes_m.group(1)) if notes_m else ""

    return {
        "id": recipe_id,
        "macro": macro_slug,
        "macroTitle": macro_title,
        "category": cat_slug,
        "categoryTitle": cat_title,
        "title": title,
        "portions": portions,
        "macros": {
            "kcal": kcal,
            "p": p,
            "g": g,
            "l": l,
            "estimated": estimated,
        },
        "ingredients": ingredients,
        "steps": steps,
        "notes": notes,
    }


def main() -> None:
    files = sorted(RECIPES_DIR.glob("*.html"))
    recipes = [parse_recipe_html(p) for p in files]

    # Ordre d'affichage : butter-chicken-vegan en tête par défaut, puis alphabétique par titre
    recipes.sort(key=lambda r: (0 if r["id"] == "butter-chicken-vegan" else 1, r["title"].lower()))

    index_txt = INDEX_FILE.read_text(encoding="utf-8")
    new_array = "const RECIPES = " + json.dumps(recipes, ensure_ascii=False, indent=2) + ";"
    updated, count = re.subn(
        r"const RECIPES = \[.*?\];",
        lambda _: new_array,
        index_txt,
        count=1,
        flags=re.S,
    )
    if count != 1:
        raise RuntimeError("Bloc 'const RECIPES = [...];' introuvable dans index.html")

    INDEX_FILE.write_text(updated, encoding="utf-8")
    macros_found = sorted({r["macroTitle"] for r in recipes})
    cats_found = sorted({f'{r["macroTitle"]} > {r["categoryTitle"]}' for r in recipes})
    print(f"Synchronisé {len(recipes)} recettes dans index.html.")
    print("Macro-sections :", ", ".join(macros_found))
    print("Catégories :", ", ".join(cats_found))


if __name__ == "__main__":
    main()
