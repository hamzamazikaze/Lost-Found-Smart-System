"""Local diagnostic only. No report is sent to the web application."""
import argparse
import json
from html import escape
from pathlib import Path

from app.services.report import picture, palette, card, draw_pairs

from app.config import get_settings
from app.services.segmentation import isolate
from app.repository import get_item, list_items
from app.services.matcher import ImageMatcher
from app.services.search import _combined_score, metadata_bonuses, passes_visual_filter

OUT = Path(__file__).resolve().parent / "work" / "vision"


def run():
    parser = argparse.ArgumentParser(description="Recovr | Diagnostic de deux photos")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--ids", nargs=2, metavar=("LOST", "FOUND"))
    parser.add_argument("--photos", nargs=2, type=Path)
    args = parser.parse_args()
    if args.list:
        for row in list_items(status=None, limit=100):
            print(row["kind"], row["title"], row["id"])
        return
    rows = None
    if args.photos:
        paths = args.photos
        names = [p.name for p in paths]
    else:
        rows = [get_item(i) for i in args.ids] if args.ids else [
            next(iter(list_items(kind=k, limit=1)), None) for k in ("lost", "found")]
        if any(not r for r in rows) or [r["kind"] for r in rows] != ["lost", "found"]:
            parser.error("Choisir une perte et une trouvaille avec --ids ou utiliser --photos.")
        paths = [Path(r["image_path"]) for r in rows]
        names = ["Perdu · " + rows[0]["title"], "Trouvé · " + rows[1]["title"]]
    matcher = ImageMatcher()
    images = [matcher.load_image(path) for path in paths]
    sigs = [matcher.signature(im) for im in images]
    score = matcher.compare(*sigs)
    pairs, mask = matcher.geometric_matches(*sigs)
    palettes = [palette(im, sig.mask) for im, sig in zip(images, sigs)]
    bonus = metadata_bonuses(*rows) if rows else {}
    total = _combined_score(*rows, score.score) if rows else score.score
    threshold = get_settings().match_threshold
    eligible = rows and rows[0]["owner_id"] != rows[1]["owner_id"] and all(
        r["status"] == "open" for r in rows)
    decision = "Photos seules" if not rows else (
        "Paire exclue" if not eligible else
        "Correspondance possible" if passes_visual_filter(score) and total >= threshold
        else "Correspondance non retenue")
    OUT.mkdir(parents=True, exist_ok=True)
    raw = dict(scores=vars(score), bonus=bonus, total=total, threshold=threshold,
               decision=decision, photos=[], pairs=[])
    for name, sig, colors in zip(names, sigs, palettes):
        raw["photos"].append(dict(name=name, segmentation=sig.segmentation, colors=colors, hsv=sig.histogram.tolist(),
            hash64=f"{sig.average_hash:064b}", points=sig.points.tolist(),
            orb=sig.descriptors.tolist() if sig.descriptors is not None else [],
            dino=sig.embedding.tolist() if sig.embedding is not None else None))
    for k, (i, j) in enumerate(pairs):
        raw["pairs"].append([i, j, bool(mask[k]) if mask is not None else None])
    (OUT / "features.json").write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf8")
    cards = "".join(card(*values) for values in zip(names, images, sigs, palettes))
    hybrid = score.dino_score is not None
    weight = score.weights
    criteria = [
        ("ORB + RANSAC", score.feature_score, weight["orb"]),
        ("Luminosité · hash 8 × 8", score.hash_score, weight["luminosity"]),
        ("Couleur · HSV + HS", score.color_score, weight["color"])]
    if hybrid:
        criteria.insert(0, ("DINOv2 · similarité cosinus", score.dino_score, weight["dino"]))
    bars = "".join(f"""<tr><td>{label}</td><td><meter value="{value}"></meter> {value:.2%}</td>
        <td>{w:.2%}</td><td>+{value*w*100:.2f}</td></tr>""" for label, value, w in criteria)
    meta = ""
    for field, label in zip(bonus, ["Catégorie", "Zone", "Date"]):
        a, b = [escape(str(r[field])) for r in rows]
        meta += f"<tr><td>{label}</td><td>{a}</td><td>{b}</td><td>+{bonus[field]*100:.0f}</td></tr>"
    geometry = (f"{score.inliers} paires validées par RANSAC." if mask is not None else
        "RANSAC non exécuté, 4 paires minimum." if len(pairs) < 4 else "Transformation non estimable.")
    mode = "DINOv2 + OpenCV" if hybrid else "OpenCV seul · DINOv2 indisponible"
    note = ("Le filtre visuel est passé." if passes_visual_filter(score)
            else "Filtre bloquant : DINOv2 inférieur à 0,60 sans confirmation ORB.")
    html = f"""<!doctype html><html lang="fr"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Recovr | Comparaison locale</title><style>
    *{{box-sizing:border-box}}body{{font:16px/1.5 'Segoe UI',sans-serif;color:#18323b;background:#eff3ef;
    max-width:1040px;margin:auto;padding:3vw}}header,section,article{{padding:22px;border-radius:16px;background:white}}
    header{{background:#103e42;color:white}}h1,h2,h3,p{{margin:0 0 10px}}strong{{color:#a3e6bb;font-size:36px}}
    main,.colors{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}main,section{{margin:16px 0}}
    .colors{{grid-template-columns:repeat(4,1fr);font:13px/1.6 monospace;gap:6px}}
    i{{display:block;height:34px;border:1px solid #ddd;border-radius:6px}}
    img,table{{width:100%}}.photo img{{object-fit:contain;height:330px;background:#eef1ef}}
    .photo img{{display:none}}
    #orb:checked~main .dots,#original:checked~main .original,#cut:checked~main .cut{{display:block}}
    label{{cursor:pointer;font-weight:bold}}td,th{{text-align:left;padding:10px 4px;border-bottom:1px solid #ddd}}
    th,a{{color:#156656}}section{{overflow:auto}}meter{{accent-color:#156656}}article{{min-width:0;overflow-wrap:anywhere}}
    @media(max-width:740px){{main{{grid-template-columns:1fr}}meter{{display:none}}body{{font-size:14px}}}}
    </style><header>RECOVR &nbsp; / &nbsp; DIAGNOSTIC LOCAL &nbsp; · &nbsp; {mode}
    <h1>{decision}</h1><strong>{total:.2%}</strong> &nbsp; Score visuel {score.score:.2%}
    · Bonus +{sum(bonus.values())*100:.0f} pts · Seuil {threshold:.0%}</header>
    <section><h2>01 &nbsp; Photos et couleurs</h2>
    <input id="original" name="view" type="radio"><label for="original"> Original</label>
    <input id="cut" name="view" type="radio" checked><label for="cut"> Objet isolé</label>
    <input id="orb" name="view" type="radio"><label for="orb"> Points ORB</label>
    <main>{cards}</main>Les quatre classes HSV les plus fréquentes sont représentées par leur couleur moyenne.
    Les pourcentages indiquent leur part des pixels de l’objet uniquement. Le fond gris est exclu de la palette et du score HSV. Le calcul utilise les 128 classes.</section>
    <section><h2>02 &nbsp; Correspondances locales</h2>
    <p>{len(pairs)} paires réciproques après le test de ratio (0,75). {geometry}</p>
    <img src="{picture(draw_pairs([isolate(im,s.mask) for im,s in zip(images,sigs)],sigs,pairs,mask))}" alt="Paires ORB">
    <p>Jaune = non vérifiée · Vert = validée · Rouge = rejetée.</p>
    Le score ORB exige au moins 8 paires validées et 40 % de cohérence géométrique.</section>
    <section><h2>03 &nbsp; Origine du score</h2><table><tr><th>Mesure</th><th>Similarité</th><th>Poids</th><th>Points</th></tr>
    {bars}</table><p>{note} Le score mesure une ressemblance, sans prouver l’identité de l’objet.</p>
    <table>{meta}</table><p>Les valeurs identiques donnent un bonus, sauf pour la zone générique « other ».
    Le résultat est plafonné à 100 %. Le titre et la couleur saisie ne participent pas au calcul.</p>
    <a href="features.json">Voir les vecteurs, les descripteurs et les coordonnées au format JSON</a></section></html>"""
    (OUT / "comparison.html").write_text(html, encoding="utf8")
    print(score.explanation, bonus, total, OUT / "comparison.html")


if __name__ == "__main__":
    run()
