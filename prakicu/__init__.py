"""Core package for BMKG weather forecast extraction, maritim API, and poster rendering."""

from .fetcher import (
    BMKG_API_URL,
    DEFAULT_ADM4,
    ForecastFetchError,
    build_instagram_caption,
    fetch_forecast,
    kmh_to_knots,
    load_forecast_csv,
    save_forecast_csv,
)
from .maritim import (
    MaritimFetchError,
    fetch_maritim_catalog,
    fetch_maritim_forecast,
    fetch_maritim_warning,
)
from .renderer import (
    render_cap_poster,
    render_maritim_poster,
    render_pm25_poster,
    render_poster,
)

__all__ = [
    "BMKG_API_URL",
    "DEFAULT_ADM4",
    "ForecastFetchError",
    "MaritimFetchError",
    "build_instagram_caption",
    "fetch_forecast",
    "fetch_maritim_catalog",
    "fetch_maritim_forecast",
    "fetch_maritim_warning",
    "kmh_to_knots",
    "load_forecast_csv",
    "render_cap_poster",
    "render_maritim_poster",
    "render_pm25_poster",
    "render_poster",
    "save_forecast_csv",
]
