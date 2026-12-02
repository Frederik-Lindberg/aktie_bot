from .index import IndexStrategy
from .trend import TrendStrategy

# Alle aktive depoter. Nye strategier tilføjes her.
STRATEGIES = [TrendStrategy(), IndexStrategy()]
