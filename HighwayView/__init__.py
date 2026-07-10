"""HighwayView package."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("HighwayView")
except PackageNotFoundError:
    __version__ = "dev"
