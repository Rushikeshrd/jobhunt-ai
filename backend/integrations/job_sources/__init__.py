from .amazon import AmazonCollector
from .ashby import AshbyCollector
from .eightfold import EightfoldCollector
from .greenhouse import GreenhouseCollector
from .himalayas import HimalayasCollector
from .lever import LeverCollector
from .oracle import OracleCollector
from .rippling import RipplingCollector
from .smartrecruiters import SmartRecruitersCollector
from .workday import WorkdayCollector

# To add a source: write a Collector subclass, list it here, and describe its settings
# in apps/jobs/serializers.py.
COLLECTORS = {
    c.key: c
    for c in (
        GreenhouseCollector,
        LeverCollector,
        AshbyCollector,
        SmartRecruitersCollector,
        WorkdayCollector,
        OracleCollector,
        EightfoldCollector,
        RipplingCollector,
        AmazonCollector,
        HimalayasCollector,
    )
}
