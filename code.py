import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECIPES_DIR = ROOT / "recettes"
INDEX_FILE = ROOT / "index.html"


def clean_text(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", "", raw)
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def parse_recipe_html(path: Path) -> dict:
    content = path.read_text(encoding="utf-8")
    recipe_id = path.stem

    body_match = re.search(r'<body[^>]*data-recipe-id="([^"]*)"', content)
    if body_match and body_match.group(1).strip():
        recipe_id = body_match.group(1).strip()

    # Macro & catégorie depuis le badge (ex: "Autres Recettes • Biscuits")
    macro = "johan"
    category = "plats"
    badge_m = re.search(r'<span class="breadcrumb-badge">([^<]+)</span>', content)
    if badge_m:
        badge_txt = html.unescape(badge_m.group(1)).lower()
        if "autres" in badge_txt:
            macro = "autres"
        if "biscuit" in badge_txt:
            category = "biscuits"
        elif "dessert" in badge_txt:
            category = "recettes"
        elif "plat" in badge_txt:
            category = "plats"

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
    for grp_m in re.finditer(r'<div class="ingredient-group">(.*?)</div>\s*(?=(?:<div class="ingredient-group">|</section>))', content, re.S):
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
        "macro": macro,
        "category": category,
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

    # Garder butter-chicken-vegan en premier si présent, puis tri alphabétique sur le titre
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
    print(f"Synchronisé {len(recipes)} recettes dans index.html.")


if __name__ == "__main__":
    main()
