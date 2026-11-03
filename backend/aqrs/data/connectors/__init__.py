from .base import DataConnector, normalise
from .csv import CSVConnector
from .fred import FredConnector
from .synthetic import SyntheticConnector, cached_market
from .yahoo import YahooConnector


def get_connector(name: str, **kwargs) -> DataConnector:
    registry = {"synthetic": SyntheticConnector, "yahoo": YahooConnector, "fred": FredConnector, "csv": CSVConnector}
    if name not in registry:
        raise KeyError(f"Connecteur inconnu : {name} (disponibles : {sorted(registry)})")
    return registry[name](**kwargs)


__all__ = ["DataConnector", "normalise", "CSVConnector", "FredConnector", "SyntheticConnector", "YahooConnector",
           "cached_market", "get_connector"]
