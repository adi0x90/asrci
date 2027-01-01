"""asrci: statistical rigor for agent attack-success-rate claims."""

from importlib.metadata import PackageNotFoundError, version as _distribution_version

from .cluster import compute_cluster_design, compute_cluster_from_counts
from .correct import compute_correction_plan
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

try:
    __version__ = _distribution_version("asrci")
except PackageNotFoundError:  # uninstalled source checkout
    __version__ = "0.2.3"

__all__ = [
    "agresti_coull_interval",
    "betainc",
    "betainc_inv",
    "binomial_cdf",
    "clopper_pearson_interval",
    "compute_cluster_design",
    "compute_cluster_from_counts",
    "compute_correction_plan",
    "compute_power_plan",
    "compute_sprt_plan",
    "gate_pass_probability",
    "required_zero_event_runs",
    "wilson_interval",
    "zero_event_upper_exact",
]
