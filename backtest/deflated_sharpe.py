import math
import statistics

# Standard library only: math + statistics.NormalDist
# No numpy, no scipy.

EULER_GAMMA = 0.5772156649015329

def _phi(x):
    """Standard normal CDF Phi(x)."""
    return statistics.NormalDist().cdf(x)

def _phi_inv(p):
    """Inverse standard normal CDF Phi^-1(p)."""
    # NormalDist.inv_cdf exists in Python 3.8+
    return statistics.NormalDist().inv_cdf(p)

def _skew_kurtosis(returns):
    """
    Returns (skew, raw_kurtosis).
    Raw kurtosis: Normal = 3.0.
    Uses population moments, not sample correction, and documents it.
    """
    n = len(returns)
    if n < 4:
        raise ValueError("Need at least 4 returns for skew/kurtosis")
    mean = sum(returns) / n
    m2 = sum((x - mean) ** 2 for x in returns) / n
    m3 = sum((x - mean) ** 3 for x in returns) / n
    m4 = sum((x - mean) ** 4 for x in returns) / n
    if m2 == 0:
        raise ValueError("Zero variance")
    sd = math.sqrt(m2)
    skew = m3 / (sd ** 3)
    kurt_raw = m4 / (m2 ** 2)  # Normal = 3
    return skew, kurt_raw

def deflated_sharpe_ratio(sr_per_obs, N, T, var_sr, skew, kurt_raw):
    """
    Bailey & Lopez de Prado (2014), Eq. 1 and Eq. 2.
    sr_per_obs: Sharpe per observation (NOT annualized).
    N: number of independent trials.
    T: number of observations.
    var_sr: variance of Sharpe across trials, V[SR].
    skew: skewness gamma3.
    kurt_raw: raw kurtosis gamma4, Normal = 3.
    Returns (SR0, DSR).
    DSR is a probability in [0, 1].
    """
    if N < 1:
        raise ValueError("N must be >= 1")
    if T < 2:
        raise ValueError("T must be >= 2")
    if var_sr <= 0:
        raise ValueError("var_sr must be > 0")

    # Eq. 1: expected maximum Sharpe under null
    z1 = _phi_inv(1.0 - 1.0 / N)
    z2 = _phi_inv(1.0 - 1.0 / (N * math.e))
    sr0 = math.sqrt(var_sr) * ((1.0 - EULER_GAMMA) * z1 + EULER_GAMMA * z2)

    # Eq. 2: DSR
    denom_inside = 1.0 - skew * sr_per_obs + ((kurt_raw - 1.0) / 4.0) * (sr_per_obs ** 2)
    if denom_inside <= 0:
        raise ValueError(f"Denominator inside sqrt <= 0: {denom_inside}")
    numerator = (sr_per_obs - sr0) * math.sqrt(T - 1)
    denominator = math.sqrt(denom_inside)
    dsr = _phi(numerator / denominator)
    return sr0, dsr

def test_paper_example():
    """
    Paper worked example, as reproduced in secondary sources:
    Annualized SR = 2.5, N = 100, T = 1250, skew = -3, raw kurt = 10,
    annualized variance = 0.5.
    Convert to per-observation: SR / sqrt(250), Var / 250.
    Expected DSR ~ 0.9004.
    """
    sr_annual = 2.5
    var_annual = 0.5
    obs_per_year = 250
    sr_per_obs = sr_annual / math.sqrt(obs_per_year)
    var_per_obs = var_annual / obs_per_year
    sr0, dsr = deflated_sharpe_ratio(
        sr_per_obs=sr_per_obs,
        N=100,
        T=1250,
        var_sr=var_per_obs,
        skew=-3.0,
        kurt_raw=10.0,
    )
    print(f"SR per-obs = {sr_per_obs:.6f}")
    print(f"SR0 per-obs = {sr0:.6f}")
    print(f"DSR = {dsr:.4f}  (expected ~0.9004)")
    # Manual check: if DSR is far from 0.9004, the code is wrong.
    assert 0.89 < dsr < 0.91, f"DSR out of expected range: {dsr}"
    print("PASS: matches paper example within tolerance")

if __name__ == "__main__":
    test_paper_example()
