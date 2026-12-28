"""Render dynamic 1080x1920 IG-Story weather forecast poster with Liquid Glass styling."""

from __future__ import annotations

import io
import os
import urllib.parse
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .fetcher import format_date_id, format_short_date_id
from .maritim_map import (
    WAVE_CATEGORY_RANGES,
    extract_bilingual_name,
    render_maritim_region_map,
)

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
ASSETS_ICONS_DIR = ASSETS_DIR / "icons"
LEGACY_ICONS_DIR = BASE_DIR / "ikon_cuaca"

TEMPLATE_CANDIDATES = [
    ASSETS_DIR / "template_base.png",
    BASE_DIR / "3.png",
]

WEATHER_DESC_FALLBACK = {
    "cerah": "cerah",
    "cerah berawan": "cerah berawan",
    "berawan": "berawan",
    "berawan tebal": "berawan tebal",
    "udara kabur": "udara kabur",
    "kabut": "kabut",
    "petir": "petir",
    "hujan ringan": "hujan ringan",
    "hujan sedang": "hujan sedang",
    "hujan lebat": "hujan lebat",
    "hujan petir": "hujan petir",
    "hujan lokal": "hujan ringan",
}


def _load_font(bold: bool = False, size: int = 30) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            FONTS_DIR / "DejaVuSans-Bold.ttf",
            Path("C:/Windows/Fonts/segoeuib.ttf"),
            Path("C:/Windows/Fonts/arialbd.ttf"),
        ]
        if bold
        else [
            FONTS_DIR / "DejaVuSans.ttf",
            Path("C:/Windows/Fonts/Bahnschrift.ttf"),
            Path("C:/Windows/Fonts/segoeui.ttf"),
            Path("C:/Windows/Fonts/arial.ttf"),
        ]
    )
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _resolve_template_path(template_path: Path | None = None) -> Path:
    if template_path and Path(template_path).exists():
        return Path(template_path)
    for candidate in TEMPLATE_CANDIDATES:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("No template image found (expected assets/template_base.png or 3.png)")


def _is_daytime(jam: str) -> bool:
    try:
        hour = int(jam.split(":")[0])
        return 6 <= hour < 18
    except (ValueError, IndexError):
        return True


def _resolve_weather_icon_path(file_ikon: str, cuaca: str, jam: str) -> Path | None:
    candidates: list[str] = []
    if file_ikon:
        decoded = urllib.parse.unquote(file_ikon).strip()
        stem = os.path.splitext(decoded)[0]
        candidates.append(f"{stem}.png")
        candidates.append(f"{stem.lower()}.png")

    desc_key = WEATHER_DESC_FALLBACK.get(cuaca.strip().lower())
    if desc_key:
        period = "am" if _is_daytime(jam) else "pm"
        candidates.append(f"{desc_key}-{period}.png")
        candidates.append(f"{desc_key}-am.png")

    for icon_dir in (ASSETS_ICONS_DIR, LEGACY_ICONS_DIR):
        if not icon_dir.exists():
            continue
        for name in candidates:
            p = icon_dir / name
            if p.exists():
                return p
    return None


@lru_cache(maxsize=48)
def _load_icon_cached(path_str: str) -> Image.Image:
    return Image.open(path_str).convert("RGBA")


def _draw_liquid_glass_panel(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    blur_radius: int = 18,
    tint_rgba: tuple[int, int, int, int] = (12, 54, 102, 118),
    top_sheen_alpha: int = 44,
    border_alpha: int = 135,
    shadow_alpha: int = 90,
) -> Image.Image:
    """Apply frosted backdrop blur, liquid specular sheen, and rim lighting onto canvas."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1

    # 1) Soft outer drop shadow
    if shadow_alpha > 0:
        pad = 24
        sh = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
        sh_draw = ImageDraw.Draw(sh)
        sh_draw.rounded_rectangle(
            [pad, pad + 6, pad + w, pad + h + 6],
            radius=radius,
            fill=(0, 10, 28, shadow_alpha),
        )
        sh = sh.filter(ImageFilter.GaussianBlur(12))
        canvas.paste(sh, (x1 - pad, y1 - pad), sh)

    # 2) Frosted backdrop blur sampled from canvas with edge padding
    blur_pad = blur_radius * 2
    cx1 = max(0, x1 - blur_pad)
    cy1 = max(0, y1 - blur_pad)
    cx2 = min(canvas.width, x2 + blur_pad)
    cy2 = min(canvas.height, y2 + blur_pad)

    crop = canvas.crop((cx1, cy1, cx2, cy2)).filter(ImageFilter.GaussianBlur(blur_radius))
    crop = ImageEnhance.Brightness(crop).enhance(1.06)
    glass_bg = crop.crop((x1 - cx1, y1 - cy1, x1 - cx1 + w, y1 - cy1 + h)).convert("RGBA")

    # 3) Tint + liquid top-gloss sheen inside rounded mask
    tint_layer = Image.new("RGBA", (w, h), tint_rgba)
    glass = Image.alpha_composite(glass_bg, tint_layer)

    if top_sheen_alpha > 0:
        sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sheen_draw = ImageDraw.Draw(sheen)
        sheen_h = max(12, int(h * 0.28))
        for sy in range(sheen_h):
            t = 1.0 - (sy / sheen_h)
            a = int(top_sheen_alpha * (t ** 1.7))
            sheen_draw.line([(0, sy), (w, sy)], fill=(255, 255, 255, a))
        glass = Image.alpha_composite(glass, sheen)

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    canvas.paste(glass, (x1, y1), mask)

    # 4) Specular glass rim border (bright top-left reflection + soft cyan ambient rim)
    rim_layer = Image.new("RGBA", (w + 4, h + 4), (0, 0, 0, 0))
    rim_draw = ImageDraw.Draw(rim_layer)
    # Soft outer ambient rim
    rim_draw.rounded_rectangle(
        [2, 2, w + 1, h + 1],
        radius=radius,
        outline=(165, 224, 255, max(35, border_alpha // 2)),
        width=2,
    )
    # Crisp top-edge specular highlight clipped to upper half
    spec_layer = Image.new("RGBA", (w + 4, h + 4), (0, 0, 0, 0))
    spec_draw = ImageDraw.Draw(spec_layer)
    spec_draw.rounded_rectangle(
        [2, 2, w + 1, h + 1],
        radius=radius,
        outline=(255, 255, 255, border_alpha),
        width=2,
    )
    spec_mask = Image.new("L", (w + 4, h + 4), 0)
    sm_draw = ImageDraw.Draw(spec_mask)
    fade_h = max(24, int(h * 0.55))
    for sy in range(fade_h):
        a = int(255 * (1.0 - sy / fade_h) ** 1.3)
        sm_draw.line([(0, sy), (w + 4, sy)], fill=a)
    spec_layer.putalpha(
        Image.composite(spec_layer.split()[3], Image.new("L", (w + 4, h + 4), 0), spec_mask)
    )

    rim_combined = Image.alpha_composite(rim_layer, spec_layer)
    canvas.paste(rim_combined, (x1 - 2, y1 - 2), rim_combined)
    return canvas


def _paste_fitted_icon(base_img: Image.Image, icon_path: Path, center_xy: tuple[int, int], max_w: int, max_h: int) -> None:
    icon = _load_icon_cached(str(icon_path))
    bbox = icon.getbbox()
    if bbox:
        icon = icon.crop(bbox)
    scale = min(max_w / icon.width, max_h / icon.height)
    new_w = max(1, int(round(icon.width * scale)))
    new_h = max(1, int(round(icon.height * scale)))
    resized = icon.resize((new_w, new_h), Image.Resampling.LANCZOS)
    px = center_xy[0] - new_w // 2
    py = center_xy[1] - new_h // 2
    base_img.paste(resized, (px, py), resized)


def _paste_wind_arrow(base_img: Image.Image, arrow_path: Path, center_xy: tuple[int, int], wd_deg: float, size: int = 34) -> None:
    """Rotate upward-pointing arrow so tail=origin (wd_deg) and tip=destination (wd_deg+180)."""
    arrow = _load_icon_cached(str(arrow_path)).resize((size, size), Image.Resampling.LANCZOS)
    target_clockwise_deg = (wd_deg + 180.0) % 360.0
    rotated = arrow.rotate(-target_clockwise_deg, resample=Image.Resampling.BICUBIC, expand=True)
    px = center_xy[0] - rotated.width // 2
    py = center_xy[1] - rotated.height // 2
    base_img.paste(rotated, (px, py), rotated)


def _draw_centered_value_unit(
    draw: ImageDraw.ImageDraw,
    center_xy: tuple[int, int],
    value: str,
    unit: str,
    val_font: ImageFont.ImageFont,
    unit_font: ImageFont.ImageFont,
    val_color: tuple[int, int, int, int] = (255, 255, 255, 255),
    unit_color: tuple[int, int, int, int] = (178, 224, 255, 255),
    gap: int = 6,
) -> None:
    val_text = value if value else "-"
    v_box = draw.textbbox((0, 0), val_text, font=val_font)
    u_box = draw.textbbox((0, 0), unit, font=unit_font)
    v_w = v_box[2] - v_box[0]
    u_w = u_box[2] - u_box[0]
    total_w = v_w + (gap + u_w if value else 0)

    start_x = center_xy[0] - total_w / 2
    draw.text((start_x, center_xy[1]), val_text, font=val_font, fill=val_color, anchor="lm")
    if value:
        draw.text((start_x + v_w + gap, center_xy[1] + 2), unit, font=unit_font, fill=unit_color, anchor="lm")


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> str:
    if not text:
        return ""
    box = draw.textbbox((0, 0), text, font=font)
    if box[2] - box[0] <= max_width:
        return text
    trimmed = text
    while len(trimmed) > 3:
        trimmed = trimmed[:-1]
        candidate = trimmed.rstrip() + "…"
        c_box = draw.textbbox((0, 0), candidate, font=font)
        if c_box[2] - c_box[0] <= max_width:
            return candidate
    return text[:3]


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int, max_lines: int = 3) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        box = draw.textbbox((0, 0), candidate, font=font)
        if box[2] - box[0] <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) >= max_lines - 1:
                break
    remaining_idx = sum(len(l.split()) for l in lines)
    tail = " ".join(words[remaining_idx:]) if lines else current
    if len(lines) < max_lines and tail:
        lines.append(_truncate_text(draw, tail, font, max_width))
    return lines[:max_lines]


def _finalize_png(composed: Image.Image, output_path: Path | None = None) -> bytes:
    buf = io.BytesIO()
    composed.convert("RGB").save(buf, format="PNG", optimize=True)
    png_bytes = buf.getvalue()
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(png_bytes)
    return png_bytes


def _draw_row_capsules(composed: Image.Image, row_count: int, row_start_y: int, row_height: int, row_gap: int) -> Image.Image:
    row_overlay = Image.new("RGBA", composed.size, (0, 0, 0, 0))
    row_draw = ImageDraw.Draw(row_overlay)
    for idx in range(row_count):
        ry1 = row_start_y + idx * (row_height + row_gap)
        ry2 = ry1 + row_height
        fill_rgba = (255, 255, 255, 24) if idx % 2 == 0 else (12, 74, 138, 48)
        row_draw.rounded_rectangle(
            [76, ry1, 1004, ry2],
            radius=20,
            fill=fill_rgba,
            outline=(195, 232, 255, 72),
            width=1,
        )
        row_draw.line(
            [(98, ry1 + 2), (982, ry1 + 2)],
            fill=(255, 255, 255, 78 if idx % 2 == 0 else 56),
            width=2,
        )
    return Image.alpha_composite(composed, row_overlay)


def render_poster(
    slots: list[dict[str, Any]],
    lokasi: dict[str, str] | None = None,
    output_path: Path | None = None,
    template_path: Path | None = None,
) -> bytes:
    """Render the 1080x1920 Liquid Glass forecast poster and return PNG bytes."""
    if not slots:
        raise ValueError("Cannot render poster without forecast slots")

    composed = Image.open(_resolve_template_path(template_path)).convert("RGBA")

    # Typography
    font_period = _load_font(bold=True, size=23)
    font_loc = _load_font(bold=False, size=20)
    font_header = _load_font(bold=True, size=26)
    font_time = _load_font(bold=True, size=31)
    font_date_sub = _load_font(bold=False, size=18)
    font_weather_sub = _load_font(bold=False, size=17)
    font_val = _load_font(bold=True, size=31)
    font_unit = _load_font(bold=False, size=22)
    font_wind_val = _load_font(bold=True, size=27)
    font_wind_unit = _load_font(bold=False, size=20)

    displayed = slots[:8]
    start_slot = displayed[0]
    end_slot = slots[8] if len(slots) > 8 else displayed[-1]

    # 1) Liquid Glass Period Pill
    _draw_liquid_glass_panel(
        composed,
        box=(58, 376, 1022, 446),
        radius=24,
        blur_radius=14,
        tint_rgba=(8, 42, 82, 130),
        top_sheen_alpha=48,
        border_alpha=155,
        shadow_alpha=85,
    )

    # 2) Liquid Glass Location Pill
    _draw_liquid_glass_panel(
        composed,
        box=(200, 460, 880, 504),
        radius=18,
        blur_radius=12,
        tint_rgba=(10, 48, 92, 115),
        top_sheen_alpha=36,
        border_alpha=115,
        shadow_alpha=65,
    )

    # 3) Main Liquid Glass Card Container
    _draw_liquid_glass_panel(
        composed,
        box=(52, 526, 1028, 1590),
        radius=40,
        blur_radius=22,
        tint_rgba=(8, 48, 96, 110),
        top_sheen_alpha=42,
        border_alpha=175,
        shadow_alpha=110,
    )

    # 4) Inner Glass Table Header Capsule
    _draw_liquid_glass_panel(
        composed,
        box=(76, 548, 1004, 622),
        radius=20,
        blur_radius=8,
        tint_rgba=(255, 255, 255, 34),
        top_sheen_alpha=44,
        border_alpha=145,
        shadow_alpha=35,
    )

    # 5) Floating Glass Row Capsules
    row_start_y = 638
    row_height = 106
    row_gap = 10

    row_overlay = Image.new("RGBA", composed.size, (0, 0, 0, 0))
    row_draw = ImageDraw.Draw(row_overlay)
    for idx in range(len(displayed)):
        ry1 = row_start_y + idx * (row_height + row_gap)
        ry2 = ry1 + row_height
        fill_rgba = (255, 255, 255, 24) if idx % 2 == 0 else (12, 74, 138, 48)
        row_draw.rounded_rectangle(
            [76, ry1, 1004, ry2],
            radius=20,
            fill=fill_rgba,
            outline=(195, 232, 255, 72),
            width=1,
        )
        # Subtle top specular glint line inside each glass capsule
        row_draw.line(
            [(98, ry1 + 2), (982, ry1 + 2)],
            fill=(255, 255, 255, 78 if idx % 2 == 0 else 56),
            width=2,
        )

    composed = Image.alpha_composite(composed, row_overlay)
    draw = ImageDraw.Draw(composed)

    # Period & location text
    start_txt = f"{format_date_id(start_slot['tanggal'])} {start_slot['jam']}"
    end_txt = f"{format_date_id(end_slot['tanggal'])} {end_slot['jam']}"
    period_label = f"{start_txt} WIB   →   {end_txt} WIB"
    draw.text((540, 411), period_label, font=font_period, fill=(255, 255, 255, 255), anchor="mm")

    loc_parts = []
    if lokasi:
        for key in ("desa", "kotkab"):
            if lokasi.get(key):
                loc_parts.append(lokasi[key])
        if not loc_parts and lokasi.get("kecamatan"):
            loc_parts.append(lokasi["kecamatan"])
    if lokasi and lokasi.get("adm4") == "36.71.01.1003":
        loc_str = "STMKG • " + (", ".join(loc_parts) if loc_parts else "Tanah Tinggi, Kota Tangerang")
    elif loc_parts:
        loc_str = ", ".join(loc_parts)
    else:
        loc_str = "STMKG • Tanah Tinggi, Kota Tangerang"
    draw.text((540, 482), f"Wilayah: {loc_str}", font=font_loc, fill=(212, 238, 255, 255), anchor="mm")

    # Column center X positions
    col_waktu_x = 154
    col_cuaca_x = 342
    col_suhu_x = 532
    col_hum_x = 706
    col_angin_x = 884

    headers = [
        (col_waktu_x, "Waktu"),
        (col_cuaca_x, "Cuaca"),
        (col_suhu_x, "Suhu"),
        (col_hum_x, "Kelembapan"),
        (col_angin_x, "Angin"),
    ]
    for hx, htext in headers:
        draw.text((hx, 585), htext, font=font_header, fill=(245, 250, 255, 255), anchor="mm")

    arrow_path = None
    for candidate_dir in (ASSETS_ICONS_DIR, LEGACY_ICONS_DIR):
        p = candidate_dir / "ikon_arah_angin.png"
        if p.exists():
            arrow_path = p
            break

    # Draw dynamic rows
    for idx, slot in enumerate(displayed):
        ry1 = row_start_y + idx * (row_height + row_gap)
        cy = ry1 + row_height // 2

        jam = slot.get("jam", "") or "--:--"
        tanggal = slot.get("tanggal", "")
        cuaca = slot.get("cuaca", "")
        suhu = slot.get("suhu", "")
        kelembapan = slot.get("kelembapan", "")
        angin_knots = slot.get("angin_knots", "")
        arah_deg_raw = slot.get("arah_angin_deg", "")
        file_ikon = slot.get("file_ikon", "")

        # Column 1: Dynamic time + date badge
        draw.text((col_waktu_x, cy - 13), jam, font=font_time, fill=(255, 255, 255, 255), anchor="mm")
        date_badge = format_short_date_id(tanggal) if tanggal else ""
        if date_badge:
            draw.text((col_waktu_x, cy + 20), date_badge, font=font_date_sub, fill=(182, 224, 255, 255), anchor="mm")

        # Column 2: Weather icon + label
        ikon_path = _resolve_weather_icon_path(file_ikon, cuaca, jam)
        if ikon_path:
            _paste_fitted_icon(composed, ikon_path, (col_cuaca_x, cy - 11), max_w=76, max_h=54)
        cuaca_label = _truncate_text(draw, cuaca, font_weather_sub, max_width=170)
        if cuaca_label:
            draw.text((col_cuaca_x, cy + 31), cuaca_label, font=font_weather_sub, fill=(228, 244, 255, 255), anchor="mm")

        # Column 3: Temperature
        _draw_centered_value_unit(draw, (col_suhu_x, cy), suhu, "°C", font_val, font_unit)

        # Column 4: Humidity
        _draw_centered_value_unit(draw, (col_hum_x, cy), kelembapan, "%", font_val, font_unit)

        # Column 5: Wind direction arrow + speed
        arrow_cx = 825
        if arrow_path and arah_deg_raw:
            try:
                _paste_wind_arrow(composed, arrow_path, (arrow_cx, cy), float(arah_deg_raw), size=34)
            except ValueError:
                pass

        speed_x = 856
        val_txt = angin_knots if angin_knots else "-"
        v_box = draw.textbbox((0, 0), val_txt, font=font_wind_val)
        v_w = v_box[2] - v_box[0]
        draw.text((speed_x, cy), val_txt, font=font_wind_val, fill=(255, 255, 255, 255), anchor="lm")
        if angin_knots:
            draw.text(
                (speed_x + v_w + 6, cy + 2),
                "Kt",
                font=font_wind_unit,
                fill=(178, 224, 255, 255),
                anchor="lm",
            )

    return _finalize_png(composed, output_path)


def _wave_color(wave_cat: str) -> tuple[int, int, int, int]:
    low = (wave_cat or "").lower()
    if "sangat tinggi" in low or "ekstrem" in low:
        return (239, 68, 68, 220)
    if "tinggi" in low:
        return (249, 115, 22, 220)
    if "sedang" in low:
        return (234, 179, 8, 220)
    if "rendah" in low:
        return (34, 197, 94, 210)
    return (56, 189, 248, 210)


def _select_maritim_slots(data: dict[str, Any], limit: int = 6) -> list[dict[str, Any]]:
    """Sample evenly across forecast_day1 (every 4h) so full 24h cycle is represented."""
    day1 = data.get("forecast_day1") if isinstance(data.get("forecast_day1"), list) else []
    day24 = data.get("forecast_day2-4") if isinstance(data.get("forecast_day2-4"), list) else []
    day4 = data.get("forecast_day4") if isinstance(data.get("forecast_day4"), list) else []

    if len(day1) >= 18:
        step = max(1, len(day1) // limit)
        sampled = [day1[i] for i in range(0, len(day1), step)][:limit]
        return sampled

    combined = list(day1) + list(day24) + list(day4)
    if len(combined) <= limit:
        return combined
    step = max(1, len(combined) // limit)
    return [combined[i] for i in range(0, len(combined), step)][:limit]


def _format_wave_subtext(slot: dict[str, Any], wave_cat: str) -> str:
    height = slot.get("wave_height")
    if height is not None and str(height).strip() not in ("", "-", "None"):
        try:
            return f"{float(height):.2g} m"
        except (TypeError, ValueError):
            return f"{height} m"
    desc = str(slot.get("wave_desc") or "").strip()
    if desc and desc != "-":
        return desc
    return WAVE_CATEGORY_RANGES.get((wave_cat or "").strip().lower(), "")


def render_maritim_poster(
    data: dict[str, Any],
    kind: str = "perairan",
    output_path: Path | None = None,
    template_path: Path | None = None,
) -> bytes:
    """Render 1080x1920 Liquid Glass Maritime Weather Story poster with regional map."""
    tpl = template_path or (ASSETS_DIR / "template_maritim.png")
    composed = Image.open(_resolve_template_path(tpl)).convert("RGBA")

    font_period = _load_font(bold=True, size=21)
    font_loc = _load_font(bold=True, size=21)
    font_header = _load_font(bold=True, size=23)
    font_time = _load_font(bold=True, size=27)
    font_sub = _load_font(bold=False, size=17)
    font_val = _load_font(bold=True, size=24)
    font_badge = _load_font(bold=True, size=20)
    font_stat_lbl = _load_font(bold=False, size=16)
    font_stat_val = _load_font(bold=True, size=21)

    code = str(data.get("code") or "").strip() or "M.01"
    area_name = extract_bilingual_name(data.get("name"), fallback=code)
    kind_label = "PERAIRAN" if kind == "perairan" else "PELABUHAN"

    # 1) Period & Area pills
    _draw_liquid_glass_panel(composed, (58, 360, 1022, 418), radius=22, blur_radius=14, tint_rgba=(6, 44, 74, 138))
    _draw_liquid_glass_panel(composed, (84, 428, 996, 474), radius=18, blur_radius=12, tint_rgba=(8, 56, 86, 128))

    # 2) Liquid Glass Regional Map + Summary Card
    _draw_liquid_glass_panel(composed, (52, 490, 1028, 766), radius=34, blur_radius=20, tint_rgba=(5, 44, 76, 125))
    map_img = render_maritim_region_map(
        code=code,
        kind=kind,
        width=622,
        height=244,
        font_path=FONTS_DIR / "DejaVuSans-Bold.ttf",
    )
    map_mask = Image.new("L", map_img.size, 0)
    ImageDraw.Draw(map_mask).rounded_rectangle([0, 0, map_img.width - 1, map_img.height - 1], radius=22, fill=255)
    composed.paste(map_img, (72, 506), map_mask)
    _draw_liquid_glass_panel(composed, (710, 506, 1006, 750), radius=22, blur_radius=8, tint_rgba=(255, 255, 255, 22), shadow_alpha=30)

    # 3) Main Forecast Glass Card
    _draw_liquid_glass_panel(composed, (52, 784, 1028, 1592), radius=38, blur_radius=22, tint_rgba=(5, 48, 82, 115))
    _draw_liquid_glass_panel(composed, (76, 804, 1004, 868), radius=18, blur_radius=8, tint_rgba=(255, 255, 255, 32), shadow_alpha=35)

    displayed = _select_maritim_slots(data, limit=6)
    row_start_y, row_height, row_gap = 882, 106, 10
    composed = _draw_row_capsules(composed, len(displayed), row_start_y, row_height, row_gap)
    draw = ImageDraw.Draw(composed)

    # Map border highlight
    draw.rounded_rectangle([72, 506, 694, 750], radius=22, outline=(145, 224, 255, 145), width=2)

    valid_from = str(data.get("valid_from") or "-")
    valid_to = str(data.get("valid_to") or "-")
    draw.text((540, 389), f"{valid_from}   →   {valid_to}", font=font_period, fill=(255, 255, 255, 255), anchor="mm")

    loc_text = _truncate_text(draw, f"{kind_label} • {area_name} ({code})", font_loc, max_width=860)
    draw.text((540, 451), loc_text, font=font_loc, fill=(190, 244, 255, 255), anchor="mm")

    # Right summary card metrics inside map section
    all_slots = (data.get("forecast_day1") or []) + (data.get("forecast_day2-4") or [])
    heights = [float(s["wave_height"]) for s in all_slots if s.get("wave_height") is not None]
    winds = [float(s["wind_speed"]) for s in all_slots if s.get("wind_speed") is not None]
    dom_wave = str(displayed[0].get("wave_cat") or "Rendah") if displayed else "-"
    cur_spd = displayed[0].get("current_speed") if displayed else None
    cur_to = displayed[0].get("current_to") if displayed else None
    summary_rows = [
        ("Kode Wilayah", code),
        ("Gelombang", f"{dom_wave}" + (f" ({max(heights):.1f} m)" if heights else "")),
        ("Angin Maks", f"{max(winds):g} Kt" if winds else "-"),
        ("Arus Laut", f"{cur_spd} Kt → {cur_to}" if cur_spd and cur_to else "-"),
    ]
    for i, (lbl, val) in enumerate(summary_rows):
        sy = 540 + i * 54
        draw.text((730, sy), lbl, font=font_stat_lbl, fill=(176, 224, 248, 255), anchor="lm")
        draw.text((730, sy + 22), _truncate_text(draw, val, font_stat_val, 258), font=font_stat_val, fill=(255, 255, 255, 255), anchor="lm")

    col_waktu, col_cuaca, col_wave, col_wind = 158, 355, 620, 875
    for hx, label in [(col_waktu, "Waktu"), (col_cuaca, "Cuaca"), (col_wave, "Gelombang"), (col_wind, "Angin")]:
        draw.text((hx, 836), label, font=font_header, fill=(242, 250, 255, 255), anchor="mm")

    for idx, slot in enumerate(displayed):
        ry1 = row_start_y + idx * (row_height + row_gap)
        cy = ry1 + row_height // 2

        time_raw = str(slot.get("time") or slot.get("valid_from") or "--:--")
        parts = time_raw.split()
        jam = parts[1][:5] if len(parts) > 1 else time_raw[:5]
        tgl = parts[0] if len(parts) > 1 else ""
        draw.text((col_waktu, cy - 13), f"{jam} UTC" if "UTC" in time_raw else jam, font=font_time, fill=(255, 255, 255, 255), anchor="mm")
        if tgl:
            draw.text((col_waktu, cy + 20), tgl, font=font_sub, fill=(176, 224, 248, 255), anchor="mm")

        cuaca = str(slot.get("weather") or slot.get("weather_desc") or "-")
        ikon_path = _resolve_weather_icon_path("", cuaca, jam)
        if ikon_path:
            _paste_fitted_icon(composed, ikon_path, (col_cuaca, cy - 13), max_w=68, max_h=46)
        draw.text((col_cuaca, cy + 29), _truncate_text(draw, cuaca, font_sub, 180), font=font_sub, fill=(228, 246, 255, 255), anchor="mm")

        wave_cat = str(slot.get("wave_cat") or "Tenang")
        wave_sub = _format_wave_subtext(slot, wave_cat)
        badge_col = _wave_color(wave_cat)
        if wave_sub:
            draw.rounded_rectangle([col_wave - 84, cy - 33, col_wave + 84, cy + 3], radius=14, fill=badge_col)
            draw.text((col_wave, cy - 15), _truncate_text(draw, wave_cat, font_badge, 152), font=font_badge, fill=(10, 22, 38, 255), anchor="mm")
            draw.text((col_wave, cy + 25), _truncate_text(draw, wave_sub, font_val, 195), font=font_val, fill=(255, 255, 255, 255), anchor="mm")
        else:
            draw.rounded_rectangle([col_wave - 88, cy - 22, col_wave + 88, cy + 22], radius=16, fill=badge_col)
            draw.text((col_wave, cy), _truncate_text(draw, wave_cat, font_badge, 160), font=font_badge, fill=(10, 22, 38, 255), anchor="mm")

        w_spd = slot.get("wind_speed")
        w_spd_txt = f"{w_spd} Kt" if w_spd not in (None, "", "-") else "-"
        w_dir = str(slot.get("wind_from") or "-")
        draw.text((col_wind, cy - 13), w_spd_txt, font=font_val, fill=(255, 255, 255, 255), anchor="mm")
        draw.text((col_wind, cy + 21), _truncate_text(draw, f"dari {w_dir}" if w_dir != "-" else "-", font_sub, 190), font=font_sub, fill=(176, 224, 248, 255), anchor="mm")

    return _finalize_png(composed, output_path)


def _pm25_style(value: float) -> tuple[str, tuple[int, int, int, int], str]:
    if value <= 15.5:
        return "BAIK", (34, 197, 94, 235), "Udara bersih. Aman untuk seluruh aktivitas luar ruang."
    if value <= 55.4:
        return "SEDANG", (56, 189, 248, 235), "Kualitas udara masih dapat diterima; kelompok sensitif harap waspada."
    if value <= 150.4:
        return "TIDAK SEHAT", (250, 204, 21, 235), "Kurangi aktivitas berat di luar ruangan & gunakan masker."
    if value <= 250.4:
        return "SANGAT TIDAK SEHAT", (239, 68, 68, 235), "Hindari aktivitas luar ruang; tutup ventilasi bila perlu."
    return "BERBAHAYA", (168, 85, 247, 235), "Kondisi darurat udara. Tetap berada di dalam ruangan."


def render_pm25_poster(
    data: dict[str, Any],
    output_path: Path | None = None,
    template_path: Path | None = None,
) -> bytes:
    """Render 1080x1920 Liquid Glass Air Quality (PM2.5) Story poster."""
    tpl = template_path or (ASSETS_DIR / "template_pm25.png")
    composed = Image.open(_resolve_template_path(tpl)).convert("RGBA")

    font_pill = _load_font(bold=True, size=22)
    font_hero_num = _load_font(bold=True, size=112)
    font_hero_unit = _load_font(bold=True, size=30)
    font_cat = _load_font(bold=True, size=26)
    font_body = _load_font(bold=False, size=22)
    font_row_bold = _load_font(bold=True, size=26)
    font_row_sub = _load_font(bold=False, size=19)

    _draw_liquid_glass_panel(composed, (58, 372, 1022, 442), radius=24, blur_radius=14, tint_rgba=(10, 42, 62, 130))
    _draw_liquid_glass_panel(composed, (140, 456, 940, 504), radius=18, blur_radius=12, tint_rgba=(12, 52, 74, 120))
    _draw_liquid_glass_panel(composed, (52, 530, 1028, 960), radius=40, blur_radius=22, tint_rgba=(8, 44, 68, 125))
    _draw_liquid_glass_panel(composed, (52, 988, 1028, 1588), radius=36, blur_radius=20, tint_rgba=(8, 40, 64, 118))

    hourly = data.get("hourly") or []
    composed = _draw_row_capsules(composed, min(4, len(hourly)), row_start_y=1076, row_height=112, row_gap=12)
    draw = ImageDraw.Draw(composed)

    station = str(data.get("station") or "Tangerang / Area STMKG Tanah Tinggi")
    updated_at = str(data.get("updated_at") or "Pembaruan Per Jam • WIB")
    draw.text((540, 407), updated_at, font=font_pill, fill=(255, 255, 255, 255), anchor="mm")
    draw.text((540, 480), _truncate_text(draw, f"Stasiun: {station}", font_pill, 750), font=font_pill, fill=(195, 245, 228, 255), anchor="mm")

    pm_val = float(data.get("pm25", 0.0))
    cat_label, cat_col, default_advice = _pm25_style(pm_val)
    advice = str(data.get("advice") or default_advice)

    draw.text((540, 642), f"{pm_val:.1f}", font=font_hero_num, fill=(255, 255, 255, 255), anchor="mm")
    draw.text((540, 720), "µg/m³  (Konsentrasi PM2.5)", font=font_hero_unit, fill=(192, 232, 248, 255), anchor="mm")

    draw.rounded_rectangle([300, 760, 780, 818], radius=22, fill=cat_col)
    draw.text((540, 789), cat_label, font=font_cat, fill=(8, 20, 32, 255), anchor="mm")

    for i, line in enumerate(_wrap_text(draw, advice, font_body, max_width=860, max_lines=2)):
        draw.text((540, 868 + i * 32), line, font=font_body, fill=(228, 246, 255, 255), anchor="mm")

    draw.text((540, 1034), "Tren Pengamatan & Stasiun Sekitar", font=font_pill, fill=(220, 244, 255, 255), anchor="mm")

    badge_font = _load_font(bold=True, size=17)
    for idx, item in enumerate(hourly[:4]):
        ry1 = 1076 + idx * 124
        cy = ry1 + 56
        label = str(item.get("label") or item.get("jam") or "-")
        sub = str(item.get("sub") or "Pengamatan Kualitas Udara")
        val = float(item.get("pm25", 0.0))
        c_lbl, c_col, _ = _pm25_style(val)

        draw.text((112, cy - 14), label, font=font_row_bold, fill=(255, 255, 255, 255), anchor="lm")
        draw.text((112, cy + 20), _truncate_text(draw, sub, font_row_sub, 430), font=font_row_sub, fill=(182, 224, 244, 255), anchor="lm")
        draw.rounded_rectangle([585, cy - 20, 785, cy + 20], radius=14, fill=c_col)
        draw.text((685, cy), c_lbl, font=badge_font, fill=(8, 20, 32, 255), anchor="mm")
        draw.text((965, cy), f"{val:.1f} µg/m³", font=font_row_bold, fill=(255, 255, 255, 255), anchor="rm")

    return _finalize_png(composed, output_path)


def _cap_severity_color(severity: str) -> tuple[str, tuple[int, int, int, int]]:
    low = (severity or "").lower()
    if "extreme" in low or "awas" in low:
        return "AWAS • EXTREME", (239, 68, 68, 235)
    if "severe" in low or "siaga" in low:
        return "SIAGA • SEVERE", (249, 115, 22, 235)
    return "WASPADA • MODERATE", (250, 204, 21, 235)


def render_cap_poster(
    data: dict[str, Any],
    output_path: Path | None = None,
    template_path: Path | None = None,
) -> bytes:
    """Render 1080x1920 Liquid Glass Early Warning (CAP) Story poster."""
    tpl = template_path or (ASSETS_DIR / "template_cap.png")
    composed = Image.open(_resolve_template_path(tpl)).convert("RGBA")

    font_pill = _load_font(bold=True, size=22)
    font_sev = _load_font(bold=True, size=26)
    font_headline = _load_font(bold=True, size=32)
    font_sec = _load_font(bold=True, size=22)
    font_body = _load_font(bold=False, size=22)

    _draw_liquid_glass_panel(composed, (58, 372, 1022, 442), radius=24, blur_radius=14, tint_rgba=(24, 26, 46, 145))
    _draw_liquid_glass_panel(composed, (140, 456, 940, 504), radius=18, blur_radius=12, tint_rgba=(28, 30, 52, 130))
    _draw_liquid_glass_panel(composed, (52, 528, 1028, 1588), radius=40, blur_radius=22, tint_rgba=(18, 24, 46, 130))
    _draw_liquid_glass_panel(composed, (80, 626, 1000, 864), radius=24, blur_radius=10, tint_rgba=(255, 255, 255, 26), shadow_alpha=45)
    _draw_liquid_glass_panel(composed, (80, 888, 1000, 1266), radius=24, blur_radius=10, tint_rgba=(255, 255, 255, 22), shadow_alpha=45)
    _draw_liquid_glass_panel(composed, (80, 1290, 1000, 1554), radius=24, blur_radius=10, tint_rgba=(245, 158, 11, 34), shadow_alpha=45)

    draw = ImageDraw.Draw(composed)

    effective = str(data.get("effective") or "Berlaku Segera (Nowcast 0–3 Jam)")
    province = str(data.get("province") or "Banten • Sekitar STMKG Tanah Tinggi")
    draw.text((540, 407), effective, font=font_pill, fill=(255, 255, 255, 255), anchor="mm")
    draw.text((540, 480), _truncate_text(draw, f"Provinsi / Zona: {province}", font_pill, 750), font=font_pill, fill=(253, 230, 138, 255), anchor="mm")

    sev_text, sev_col = _cap_severity_color(str(data.get("severity") or "Moderate"))
    draw.rounded_rectangle([320, 552, 760, 606], radius=20, fill=sev_col)
    draw.text((540, 579), sev_text, font=font_sev, fill=(16, 16, 24, 255), anchor="mm")

    headline = str(data.get("headline") or "Potensi Hujan Sedang–Lebat Disertai Kilat/Petir & Angin Kencang")
    desc = str(data.get("description") or "Terpantau pertumbuhan awan konvektif signifikan yang berpotensi memicu hujan lebat berdurasi singkat.")
    for i, line in enumerate(_wrap_text(draw, headline, font_headline, max_width=860, max_lines=2)):
        draw.text((540, 676 + i * 42), line, font=font_headline, fill=(255, 255, 255, 255), anchor="mm")
    for i, line in enumerate(_wrap_text(draw, desc, font_body, max_width=860, max_lines=2)):
        draw.text((540, 778 + i * 32), line, font=font_body, fill=(224, 234, 250, 255), anchor="mm")

    draw.text((112, 926), "Wilayah Berpotensi Terdampak:", font=font_sec, fill=(253, 224, 71, 255), anchor="lm")
    areas = str(data.get("areas") or "Kota Tangerang (Tangerang, Batuceper, Benda, Cipondoh, Karawaci, Neglasari), Kota Tangerang Selatan, Kab. Tangerang.")
    for i, line in enumerate(_wrap_text(draw, areas, font_body, max_width=856, max_lines=7)):
        draw.text((112, 976 + i * 38), line, font=font_body, fill=(244, 248, 255, 255), anchor="lm")

    draw.text((112, 1330), "Arahan & Langkah Antisipasi:", font=font_sec, fill=(253, 186, 116, 255), anchor="lm")
    instruction = str(data.get("instruction") or "Waspadai genangan air, jarak pandang berkurang, dan potensi pohon tumbang saat angin kencang. Pantau pembaruan nowcast BMKG.")
    for i, line in enumerate(_wrap_text(draw, instruction, font_body, max_width=856, max_lines=4)):
        draw.text((112, 1380 + i * 38), line, font=font_body, fill=(248, 250, 255, 255), anchor="lm")

    return _finalize_png(composed, output_path)
