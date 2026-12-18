"""Contact sheets: every post a competitor's grid showed, as one labelled picture, for looking at the visual style.

Nothing here describes the pictures: a person (or the agent in the session) looks at the sheet. Each cell is the
post's whole first frame (a carousel's first slide, a reel's cover), fitted without cropping, numbered in profile
grid order (pinned posts first, then newest) with its date, likes and format.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from agency_common.models import PostData

LOGGER = logging.getLogger(__name__)

COLUMNS = 5
CELL_WIDTH, IMAGE_HEIGHT, LABEL_HEIGHT, PAD, HEADER = 216, 270, 46, 12, 64
BACKGROUND, FRAME, INK, MUTED = (255, 255, 255), (238, 238, 238), (34, 34, 34), (110, 110, 110)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow without FreeType: the small bitmap font
        return ImageFont.load_default()


def _fit(text: str, draw: ImageDraw.ImageDraw, font, width: int) -> str:
    """``text`` shortened with "..." until it fits ``width`` pixels."""
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "...", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "..."


def build_contact_sheet(posts: list[PostData], path: Path, title: str) -> str:
    """Write the sheet for ``posts`` (in grid order) as a JPEG; return its path, or "" when no post has a picture."""
    if not any(p.image_file and Path(p.image_file).is_file() for p in posts):
        return ""
    columns = min(COLUMNS, len(posts))
    rows = -(-len(posts) // columns)
    width = PAD + columns * (CELL_WIDTH + PAD)
    height = HEADER + rows * (IMAGE_HEIGHT + LABEL_HEIGHT + PAD) + PAD
    sheet = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    big, small = _font(20), _font(14)
    draw.text((PAD, 12), _fit(title, draw, big, width - 2 * PAD), font=big, fill=INK)
    draw.text((PAD, 40), f"{len(posts)} posts in profile grid order (pinned first, then newest)", font=small, fill=MUTED)

    for index, post in enumerate(posts):
        left = PAD + (index % columns) * (CELL_WIDTH + PAD)
        top = HEADER + (index // columns) * (IMAGE_HEIGHT + LABEL_HEIGHT + PAD)
        draw.rectangle((left, top, left + CELL_WIDTH - 1, top + IMAGE_HEIGHT - 1), fill=FRAME)
        try:
            with Image.open(post.image_file) as picture:
                picture = picture.convert("RGB")
                picture.thumbnail((CELL_WIDTH, IMAGE_HEIGHT), Image.Resampling.LANCZOS)
                sheet.paste(picture, (left + (CELL_WIDTH - picture.width) // 2, top + (IMAGE_HEIGHT - picture.height) // 2))
        except (OSError, ValueError):
            draw.text((left + 10, top + IMAGE_HEIGHT // 2 - 8), "no picture", font=small, fill=MUTED)
        when = post.timestamp or ""
        line_one = f"{index + 1}" + (f"  {when}" if when else "")
        # likes and date come from the same line of the post page: neither there means the post was not read
        if post.likes_hidden:
            likes = "likes hidden"
        elif not when and not post.likes:
            likes = "likes not read"
        else:
            likes = f"{post.likes:,} likes"
        line_two = likes + (f" · {post.media_type}" if post.media_type else "")
        draw.text((left, top + IMAGE_HEIGHT + 6), _fit(line_one, draw, small, CELL_WIDTH), font=small, fill=INK)
        draw.text((left, top + IMAGE_HEIGHT + 24), _fit(line_two, draw, small, CELL_WIDTH), font=small, fill=MUTED)

    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, "JPEG", quality=82)
    return str(path)
