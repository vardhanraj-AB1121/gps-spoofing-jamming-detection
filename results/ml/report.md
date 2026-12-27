# ML arbiter - training report

- rows: 436,439; split by whole groups (fit / calibration / test); model used: **xgb**
- thresholds: p_high = 0.844, p_low = 0.500

## Model comparison (unseen groups)
| model | calibration_AUC_PR | calibration_AUC_ROC | test_AUC_PR | test_AUC_ROC |
|---|---|---|---|---|
| xgb | 0.967 | 0.986 | 0.971 | 0.987 |
| rf | 0.965 | 0.985 | 0.969 | 0.985 |

## Per-second results on unseen groups
| source | detector | normal_seconds | false_alarms_per_1000s | attack_seconds | attack_seconds_flagged_pct |
|---|---|---|---|---|---|
| all | baseline (rules+Kalman) | 89951 | 27.27 | 18148 | 82.16 |
| all | with ML arbiter | 89951 | 8.74 | 18148 | 85.06 |
| geolife | baseline (rules+Kalman) | 28935 | 22.95 | 6282 | 81.50 |
| geolife | with ML arbiter | 28935 | 4.04 | 6282 | 84.08 |
| phone | baseline (rules+Kalman) | 30625 | 41.96 | 5882 | 80.77 |
| phone | with ML arbiter | 30625 | 16.03 | 5882 | 83.13 |
| sim | baseline (rules+Kalman) | 30391 | 16.58 | 5984 | 84.21 |
| sim | with ML arbiter | 30391 | 5.86 | 5984 | 87.98 |

## Top features
| feature | importance |
|---|---|
| nis_log | 0.279 |
| rep_gap | 0.175 |
| innov_len | 0.131 |
| pos_gap_log | 0.095 |
| innov_mean_len5 | 0.077 |
| pos_gap_mean5_log | 0.038 |
| innov_dir_ratio5 | 0.032 |
| nis_mean5_log | 0.028 |
| innov_mean_len15 | 0.020 |
| pos_gap_slope10 | 0.019 |
| innov_dir_ratio15 | 0.018 |
| win_stat_log | 0.018 |
