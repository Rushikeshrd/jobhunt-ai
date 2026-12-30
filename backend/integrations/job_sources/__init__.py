from .greenhouse import GreenhouseCollector
from .himalayas import HimalayasCollector
from .lever import LeverCollector

# To add a source: write a Collector subclass, list it here, and describe its settings
# in apps/jobs/serializers.py.
COLLECTORS = {c.key: c for c in (GreenhouseCollector, LeverCollector, HimalayasCollector)}
