# Evaluation report

- Trials per scenario type: **100** (types: normal, jump, drift, speed, jam)
- Duration per trial: **150 s**, seed **2026**
- Every trial randomises: vehicle speed/turn, GPS and INS noise, attack start, length, size and direction.

## Attack detection
| mode | attack | trials | detected | detection_rate_pct | delay_mean_s | delay_median_s | delay_p95_s | gps_only_err_mean_m | our_nav_err_mean_m | our_nav_err_max_m | recovery_mean_s | post_attack_flag_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1036.1 | 1.6 | 6.8 | 6.0 | 1.0 |
| rules+kalman | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1036.1 | 1.6 | 6.8 | 6.0 | 1.0 |
| rules+kalman+ml | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1036.1 | 1.6 | 6.8 | 6.0 | 1.0 |
| rules+kalman-sensitive | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1036.1 | 1.6 | 6.8 | 6.0 | 1.0 |
| rules | drift | 100 | 40 | 40.0 | 17.3 | 14.0 | 43.4 | 33.9 | 10.8 | 74.3 | 5.1 | 14.0 |
| rules+kalman | drift | 100 | 80 | 80.0 | 8.1 | 7.0 | 18.0 | 33.9 | 5.2 | 26.7 | 9.9 | 9.2 |
| rules+kalman+ml | drift | 100 | 99 | 99.0 | 8.0 | 6.0 | 18.1 | 33.9 | 4.2 | 23.4 | 5.6 | 1.1 |
| rules+kalman-sensitive | drift | 100 | 85 | 85.0 | 8.5 | 7.0 | 18.0 | 33.9 | 4.9 | 24.6 | 6.0 | 9.1 |
| rules | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.9 | 1.6 | 6.8 | 5.0 | 0.0 |
| rules+kalman | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.9 | 1.6 | 6.8 | 5.0 | 0.0 |
| rules+kalman+ml | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.9 | 1.6 | 6.8 | 5.0 | 0.0 |
| rules+kalman-sensitive | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.9 | 1.6 | 6.8 | 5.0 | 0.0 |
| rules | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.1 | 5.0 | 0.0 |
| rules+kalman | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.1 | 5.0 | 0.0 |
| rules+kalman+ml | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.1 | 5.0 | 0.0 |
| rules+kalman-sensitive | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.1 | 5.0 | 0.1 |

`gps_only_err_mean_m` = average position error if the vehicle simply trusted GPS (no defence). `our_nav_err_*` = error of our navigation solution (INS corrected by trusted GPS).

## False alarms
| mode | clean_seconds | false_alarm_seconds | false_alarms_per_1000s | normal_runs | normal_runs_with_alarm_pct | normal_nav_err_mean_m | normal_nav_err_max_m |
|---|---|---|---|---|---|---|---|
| rules | 34518 | 0 | 0.0 | 100 | 0.0 | 0.8 | 3.0 |
| rules+kalman | 34518 | 0 | 0.0 | 100 | 0.0 | 0.8 | 3.0 |
| rules+kalman-sensitive | 34518 | 0 | 0.0 | 100 | 0.0 | 0.8 | 3.0 |
| rules+kalman+ml | 34518 | 2 | 0.1 | 100 | 1.0 | 0.8 | 3.0 |

`false_alarms_per_1000s` counts flagged seconds in attack-free time (normal runs + the time before each attack).

## Slow drift by drift rate
| mode | drift_rate_m_per_s | trials | detection_rate_pct | delay_mean_s |
|---|---|---|---|---|
| rules | 2.5-5 | 19 | 100.0 | 8.5 |
| rules | 0.6-1.2 | 29 | 3.5 | 32.0 |
| rules | 1.2-2.5 | 28 | 71.4 | 24.9 |
| rules | 0.3-0.6 | 24 | 0.0 | - |
| rules+kalman | 2.5-5 | 19 | 100.0 | 3.0 |
| rules+kalman | 0.6-1.2 | 29 | 96.5 | 12.2 |
| rules+kalman | 1.2-2.5 | 28 | 100.0 | 5.9 |
| rules+kalman | 0.3-0.6 | 24 | 20.8 | 16.2 |
| rules+kalman-sensitive | 2.5-5 | 19 | 100.0 | 3.3 |
| rules+kalman-sensitive | 0.6-1.2 | 29 | 96.5 | 11.5 |
| rules+kalman-sensitive | 1.2-2.5 | 28 | 100.0 | 6.1 |
| rules+kalman-sensitive | 0.3-0.6 | 24 | 41.7 | 16.2 |
| rules+kalman+ml | 2.5-5 | 19 | 100.0 | 2.3 |
| rules+kalman+ml | 0.6-1.2 | 29 | 100.0 | 8.3 |
| rules+kalman+ml | 1.2-2.5 | 28 | 100.0 | 4.9 |
| rules+kalman+ml | 0.3-0.6 | 24 | 95.8 | 16.0 |

## Confusion matrix (per second) - rules
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 59254 | 1502 | 0 |
| true SPOOFING | 3111 | 8951 | 0 |
| true JAMMING | 100 | 0 | 2082 |

Recall / precision: NORMAL: 0.975 / 0.949, SPOOFING: 0.742 / 0.856, JAMMING: 0.954 / 1.000

## Confusion matrix (per second) - rules+kalman
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 59736 | 1020 | 0 |
| true SPOOFING | 1610 | 10452 | 0 |
| true JAMMING | 100 | 0 | 2082 |

Recall / precision: NORMAL: 0.983 / 0.972, SPOOFING: 0.867 / 0.911, JAMMING: 0.954 / 1.000

## Confusion matrix (per second) - rules+kalman-sensitive
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 59736 | 1020 | 0 |
| true SPOOFING | 1472 | 10590 | 0 |
| true JAMMING | 100 | 0 | 2082 |

Recall / precision: NORMAL: 0.983 / 0.974, SPOOFING: 0.878 / 0.912, JAMMING: 0.954 / 1.000

## Confusion matrix (per second) - rules+kalman+ml
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 60540 | 216 | 0 |
| true SPOOFING | 1202 | 10860 | 0 |
| true JAMMING | 100 | 0 | 2082 |

Recall / precision: NORMAL: 0.996 / 0.979, SPOOFING: 0.900 / 0.980, JAMMING: 0.954 / 1.000

## Charts
detection_rate.png, detection_delay.png, drift_rate_vs_delay.png, navigation_error.png, confusion_matrices.png

## Honest notes
- All data is simulated with Gaussian noise; real recorded data (Order 4) can behave differently.
- Per-second confusion matrices count the few seconds after an attack ends while a detector's window clears.
- Very slow drifts (below ~0.6 m/s) are the hardest case; the table above shows how each detector copes.