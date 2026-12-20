"""Render visual diagnostics without writing private images to static files."""
import base64
from html import escape

import cv2
import numpy as np
from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup

from app.config import get_settings
from app.services.image_store import ensure_local_image
from app.services.matcher import ImageMatcher
from app.services.search import match_decision, metadata_bonuses
from app.services.segmentation import isolate

templates = Environment(loader=PackageLoader("app"), autoescape=select_autoescape())


def picture(image):
    data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1]
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def palette(image, mask):
    # The same 8 x 4 x 4 bins as ImageMatcher, before L2 normalization.
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV).astype(np.int32)
    h, s, v = cv2.split(hsv)
    bins = (h * 8 // 180 * 4 + s // 64) * 4 + v // 64
    bins = bins[mask > 0]
    image = image[mask > 0]
    freq = np.bincount(bins.ravel(), minlength=128)
    result = []
    for i in freq.argsort()[::-1][:4]:
        if not freq[i]:
            break
        rgb = image[bins == i].mean(axis=0)[::-1].round().astype(int)
        result.append(dict(bin=int(i), color="#%02x%02x%02x" % tuple(rgb),
                           percent=round(100 * int(freq[i]) / bins.size, 2)))
    return result


def card(name, image, sig, colors):
    foreground = isolate(image, sig.mask)
    dots = foreground.copy()
    for x, y in sig.points.astype(int):
        cv2.circle(dots, (x, y), 4, (20, 40, 40), 2)
        cv2.circle(dots, (x, y), 3, (0, 235, 255), 1)
    swatches = "".join(
        f'<div><i style="background:{c["color"]}"></i>{c["color"]}<br>{c["percent"]:.1f} %</div>'
        for c in colors
    )
    return f"""<article><h3>{escape(name)}</h3>
    <div class="photo"><img class="original" src="{picture(image)}" alt="Photo">
    <img class="cut" src="{picture(foreground)}" alt="Objet isolé">
    <img class="dots" src="{picture(dots)}" alt="Points ORB"></div>
    <p>{sig.segmentation} · {np.count_nonzero(sig.mask)/sig.mask.size:.1%} de la photo<br>{sig.keypoint_count} points ORB · {image.shape[1]} × {image.shape[0]} px</p>
    <div class="colors">{swatches}</div></article>"""


def draw_pairs(images, signatures, pairs, mask):
    height = max(im.shape[0] for im in images)
    offset = images[0].shape[1] + 22
    canvas = np.full((height, offset + images[1].shape[1], 3), 30, np.uint8)
    for x, im in zip([0, offset], images):
        canvas[:im.shape[0], x:x + im.shape[1]] = im
    for k, (i, j) in enumerate(pairs):
        a = tuple(signatures[0].points[i].astype(int))
        b = tuple(signatures[1].points[j].astype(int) + [offset, 0])
        color = (10, 205, 255) if mask is None else ((110, 245, 40) if mask[k] else (70, 70, 255))
        cv2.line(canvas, a, b, color, 3, cv2.LINE_AA)
        for point in (a, b):
            cv2.circle(canvas, point, 7, color, 3)
    return canvas



def render_report(item, found=None):
    matcher = ImageMatcher()
    rows = [item, found] if found else [item]
    paths = [ensure_local_image(row) for row in rows]
    signatures = [matcher.file_signature(path) for path in paths]
    images = [matcher.load_image(path) for path in paths]
    cards = []
    for index, sig in enumerate(signatures):
        colors = palette(images[index], sig.mask)
        if index:
            # Do not embed another user's photo, even in hidden HTML.
            rgb = bytes.fromhex(colors[0]["color"][1:])
            images[index] = np.full_like(images[index], tuple(rgb[::-1]))
            images[index] = isolate(images[index], sig.mask)
        label = "Objet trouvé · silhouette" if index else item["title"]
        cards.append(Markup(card(label, images[index], sig, colors)))

    context = dict(cards=cards, title=item["title"], kind=item["kind"],
                   dino=signatures[0].embedding is not None)
    if found:
        score = matcher.compare(*signatures)
        pairs, mask = matcher.geometric_matches(*signatures)
        isolated = [isolate(im, sig.mask) for im, sig in zip(images, signatures)]
        bonus = metadata_bonuses(item, found)
        total, retained = match_decision(item, found, score)
        threshold = get_settings().match_threshold
        context.update(score=score, total=total, threshold=threshold,
                       retained=retained,
                       bonus=bonus, estimated=mask is not None,
                       lines=picture(draw_pairs(isolated, signatures, pairs, mask)))
    return templates.get_template("report.html").render(**context)
