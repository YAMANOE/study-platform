"""S12 Agent and tool operations. Owns task distribution, tool limits, the log of attempts and their cost.

PostgreSQL schema: ``s12_agent_ops`` (D200, D250). No other module writes to it.
"""

SCHEMA = "s12_agent_ops"
