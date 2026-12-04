"""Self-hosted cost per call minute, with every assumption printed next to the number.

  python scripts/cost_model.py --gpu-usd-per-hour 0.40 --concurrency 4 --utilisation 0.3
  python scripts/cost_model.py --hardware-usd 1500 --amortise-months 36 --power-watts 350 \
      --usd-per-kwh 0.15 --concurrency 4 --utilisation 0.3

There are no default prices: pass real, sourced values. The figures above only show the syntax.
Excludes telephony, messaging fees, hosted ASR and staff time (add the first three with --other-usd-per-min).
"""
import argparse

CLOSED_USD_PER_MIN = (0.07, 0.31)  # range quoted in the project proposal
HOURS_PER_MONTH = 730


def per_minute(gpu_usd_per_hour, concurrency, utilisation, other=0.0):
    if concurrency <= 0 or not 0 < utilisation <= 1:
        raise ValueError("concurrency must be > 0 and utilisation in (0, 1]")
    return gpu_usd_per_hour / (60 * concurrency * utilisation) + other


def owned_hourly(hardware_usd, months, watts, usd_per_kwh):
    # Amortised over wall-clock hours; the machine is assumed to be powered all the time.
    return hardware_usd / (months * HOURS_PER_MONTH) + watts / 1000 * usd_per_kwh


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpu-usd-per-hour", type=float)
    ap.add_argument("--hardware-usd", type=float)
    ap.add_argument("--amortise-months", type=float)
    ap.add_argument("--power-watts", type=float)
    ap.add_argument("--usd-per-kwh", type=float)
    ap.add_argument("--concurrency", type=float, required=True, help="simultaneous calls one GPU serves (measure it)")
    ap.add_argument("--utilisation", type=float, required=True, help="share of that capacity actually used, 0-1")
    ap.add_argument("--other-usd-per-min", type=float, default=0.0)
    a = ap.parse_args()
    owned = [a.hardware_usd, a.amortise_months, a.power_watts, a.usd_per_kwh]
    if a.gpu_usd_per_hour is not None:
        hourly = a.gpu_usd_per_hour
    elif None not in owned:
        hourly = owned_hourly(*owned)
    else:
        ap.error("give --gpu-usd-per-hour, or all four owned-hardware options")
    cost = per_minute(hourly, a.concurrency, a.utilisation, a.other_usd_per_min)
    for k, v in vars(a).items():
        if v is not None:
            print(f"assumption  {k} = {v}")
    print(f"GPU cost per hour: ${hourly:.4f}")
    print(f"cost per minute:   ${cost:.5f}")
    lo, hi = CLOSED_USD_PER_MIN
    print(f"closed platforms ${lo}-{hi}/min: {lo / cost:.1f}x to {hi / cost:.1f}x more expensive")


if __name__ == "__main__":
    main()
