from .experts import ExpertStrategy
from .index import IndexStrategy
from .quality import QualityStrategy
from .trend import TrendStrategy

# Alle aktive depoter. Nye strategier tilføjes her.
STRATEGIES = [TrendStrategy(), QualityStrategy(), ExpertStrategy(), IndexStrategy()]
