"""asrci: statistical rigor for agent attack-success-rate claims."""

from .power import compute_power_plan
from .sprt import compute_sprt_plan
from .stats import (
    agresti_coull_interval,
    betainc,
    betainc_inv,
    binomial_cdf,
    clopper_pearson_interval,
    gate_pass_probability,
    required_zero_event_runs,
    wilson_interval,
    zero_event_upper_exact,
)

__version__ = "0.1.0"

__all__ = [
    "agresti_coull_interval",
    "betainc",
    "betainc_inv",
    "binomial_cdf",
    "clopper_pearson_interval",
    "compute_power_plan",
    "compute_sprt_plan",
    "gate_pass_probability",
    "required_zero_event_runs",
    "wilson_interval",
    "zero_event_upper_exact",
]
