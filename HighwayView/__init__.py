"""HighwayView package."""
from importlib.metadata import version, PackageNotFoundError

try:
    __version__ = version("HighwayView")
except PackageNotFoundError:
    __version__ = "dev"
