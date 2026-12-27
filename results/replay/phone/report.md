# Evaluation report

- Trials per scenario type: **100** (types: normal, jump, drift, speed, jam)
- Duration per trial: **150 s**, seed **2026**
- Every trial randomises: vehicle speed/turn, GPS and INS noise, attack start, length, size and direction.

## Attack detection
| mode | attack | trials | detected | detection_rate_pct | delay_mean_s | delay_median_s | delay_p95_s | gps_only_err_mean_m | our_nav_err_mean_m | our_nav_err_max_m | recovery_mean_s | post_attack_flag_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1069.2 | 3.0 | 14.8 | 6.0 | 1.0 |
| rules+kalman | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1069.2 | 3.0 | 15.0 | 6.0 | 1.4 |
| rules+kalman+ml | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1069.2 | 3.0 | 14.8 | 6.0 | 1.0 |
| rules+kalman-sensitive | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1069.2 | 3.0 | 15.1 | 6.0 | 1.5 |
| rules | drift | 100 | 41 | 41.0 | 13.6 | 13.0 | 25.0 | 34.1 | 10.8 | 85.1 | 6.0 | 14.5 |
| rules+kalman | drift | 100 | 66 | 66.0 | 9.1 | 6.0 | 21.8 | 34.1 | 7.7 | 50.7 | 8.6 | 15.2 |
| rules+kalman+ml | drift | 100 | 83 | 83.0 | 10.6 | 8.0 | 22.9 | 34.1 | 6.7 | 35.2 | 4.9 | 3.0 |
| rules+kalman-sensitive | drift | 100 | 70 | 70.0 | 9.3 | 6.0 | 22.6 | 34.1 | 7.5 | 50.7 | 8.9 | 12.8 |
| rules | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 2.5 | 2.6 | 13.7 | 5.0 | 0.1 |
| rules+kalman | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 2.5 | 2.6 | 13.7 | 5.1 | 0.4 |
| rules+kalman+ml | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 2.5 | 2.6 | 13.7 | 5.1 | 0.2 |
| rules+kalman-sensitive | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 2.5 | 2.6 | 13.7 | 5.0 | 0.3 |
| rules | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 2.2 | 13.6 | 5.0 | 0.0 |
| rules+kalman | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 2.2 | 13.6 | 5.1 | 0.7 |
| rules+kalman+ml | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 2.2 | 13.6 | 5.0 | 0.1 |
| rules+kalman-sensitive | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 2.2 | 13.6 | 5.5 | 0.8 |

`gps_only_err_mean_m` = average position error if the vehicle simply trusted GPS (no defence). `our_nav_err_*` = error of our navigation solution (INS corrected by trusted GPS).

## False alarms
| mode | clean_seconds | false_alarm_seconds | false_alarms_per_1000s | normal_runs | normal_runs_with_alarm_pct | normal_nav_err_mean_m | normal_nav_err_max_m | alarm_seconds_with_good_gps | alarm_seconds_on_real_gps_fault | real_gps_fault_seconds | false_alarms_per_1000s_good_gps |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | 33997 | 2 | 0.1 | 100 | 0.0 | 1.8 | 10.7 | 2 | 0 | 0 | 0.1 |
| rules+kalman | 33997 | 231 | 6.8 | 100 | 16.0 | 1.7 | 10.3 | 231 | 0 | 0 | 6.8 |
| rules+kalman-sensitive | 33997 | 278 | 8.2 | 100 | 18.0 | 1.8 | 10.7 | 278 | 0 | 0 | 8.2 |
| rules+kalman+ml | 33997 | 9 | 0.3 | 100 | 4.0 | 1.8 | 10.5 | 9 | 0 | 0 | 0.3 |

`false_alarms_per_1000s` counts flagged seconds in attack-free time (normal runs + the time before each attack).

## Slow drift by drift rate
| mode | drift_rate_m_per_s | trials | detection_rate_pct | delay_mean_s |
|---|---|---|---|---|
| rules | 0.3-0.6 | 22 | 0.0 | - |
| rules | 1.2-2.5 | 24 | 62.5 | 19.5 |
| rules | 0.6-1.2 | 28 | 0.0 | - |
| rules | 2.5-5 | 26 | 100.0 | 10.2 |
| rules+kalman | 0.3-0.6 | 22 | 22.7 | 16.2 |
| rules+kalman | 1.2-2.5 | 24 | 95.8 | 9.9 |
| rules+kalman | 0.6-1.2 | 28 | 42.9 | 15.2 |
| rules+kalman | 2.5-5 | 26 | 100.0 | 4.1 |
| rules+kalman-sensitive | 0.3-0.6 | 22 | 31.8 | 13.6 |
| rules+kalman-sensitive | 1.2-2.5 | 24 | 95.8 | 10.3 |
| rules+kalman-sensitive | 0.6-1.2 | 28 | 50.0 | 14.9 |
| rules+kalman-sensitive | 2.5-5 | 26 | 100.0 | 4.4 |
| rules+kalman+ml | 0.3-0.6 | 22 | 36.4 | 23.1 |
| rules+kalman+ml | 1.2-2.5 | 24 | 100.0 | 8.2 |
| rules+kalman+ml | 0.6-1.2 | 28 | 89.3 | 15.0 |
| rules+kalman+ml | 2.5-5 | 26 | 100.0 | 4.7 |

## Confusion matrix (per second) - rules
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 58993 | 1564 | 0 |
| true SPOOFING | 2982 | 9373 | 0 |
| true JAMMING | 100 | 0 | 1988 |

Recall / precision: NORMAL: 0.974 / 0.950, SPOOFING: 0.759 / 0.857, JAMMING: 0.952 / 1.000

## Confusion matrix (per second) - rules+kalman
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 58553 | 2004 | 0 |
| true SPOOFING | 2082 | 10273 | 0 |
| true JAMMING | 100 | 0 | 1988 |

Recall / precision: NORMAL: 0.967 / 0.964, SPOOFING: 0.831 / 0.837, JAMMING: 0.952 / 1.000

## Confusion matrix (per second) - rules+kalman-sensitive
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 58737 | 1820 | 0 |
| true SPOOFING | 1992 | 10363 | 0 |
| true JAMMING | 100 | 0 | 1988 |

Recall / precision: NORMAL: 0.970 / 0.966, SPOOFING: 0.839 / 0.851, JAMMING: 0.952 / 1.000

## Confusion matrix (per second) - rules+kalman+ml
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 60120 | 437 | 0 |
| true SPOOFING | 1822 | 10533 | 0 |
| true JAMMING | 100 | 0 | 1988 |

Recall / precision: NORMAL: 0.993 / 0.969, SPOOFING: 0.853 / 0.960, JAMMING: 0.952 / 1.000

## Charts
detection_rate.png, detection_delay.png, drift_rate_vs_delay.png, navigation_error.png, confusion_matrices.png

## Honest notes
- All data is simulated with Gaussian noise; real recorded data (Order 4) can behave differently.
- Per-second confusion matrices count the few seconds after an attack ends while a detector's window clears.
- Very slow drifts (below ~0.6 m/s) are the hardest case; the table above shows how each detector copes.

## Data source
Smartphone Decimeter: real motion AND real GPS noise. Windows: **clean** (a recorded GPS fix more than 20 m from the reference path counts as a real GPS fault).

## Results by speed class
| mode | speed_class | kind | trials | detection_rate_pct | delay_mean_s |
|---|---|---|---|---|---|
| rules | fast | jump | 92 | 100.0 | 0.0 |
| rules | slow | jump | 8 | 100.0 | 0.0 |
| rules | fast | drift | 91 | 38.5 | 14.5 |
| rules | slow | drift | 9 | 66.7 | 8.3 |
| rules | fast | speed | 84 | 100.0 | 0.0 |
| rules | slow | speed | 16 | 100.0 | 0.0 |
| rules | fast | jam | 92 | 100.0 | 1.0 |
| rules | slow | jam | 8 | 100.0 | 1.0 |
| rules+kalman | fast | jump | 92 | 100.0 | 0.0 |
| rules+kalman | slow | jump | 8 | 100.0 | 0.0 |
| rules+kalman | fast | drift | 91 | 65.9 | 9.5 |
| rules+kalman | slow | drift | 9 | 66.7 | 4.7 |
| rules+kalman | fast | speed | 84 | 100.0 | 0.0 |
| rules+kalman | slow | speed | 16 | 100.0 | 0.0 |
| rules+kalman | fast | jam | 92 | 100.0 | 1.0 |
| rules+kalman | slow | jam | 8 | 100.0 | 1.0 |
| rules+kalman-sensitive | fast | jump | 92 | 100.0 | 0.0 |
| rules+kalman-sensitive | slow | jump | 8 | 100.0 | 0.0 |
| rules+kalman-sensitive | fast | drift | 91 | 70.3 | 9.8 |
| rules+kalman-sensitive | slow | drift | 9 | 66.7 | 4.7 |
| rules+kalman-sensitive | fast | speed | 84 | 100.0 | 0.0 |
| rules+kalman-sensitive | slow | speed | 16 | 100.0 | 0.0 |
| rules+kalman-sensitive | fast | jam | 92 | 100.0 | 1.0 |
| rules+kalman-sensitive | slow | jam | 8 | 100.0 | 1.0 |
| rules+kalman+ml | fast | jump | 92 | 100.0 | 0.0 |
| rules+kalman+ml | slow | jump | 8 | 100.0 | 0.0 |
| rules+kalman+ml | fast | drift | 91 | 82.4 | 10.8 |
| rules+kalman+ml | slow | drift | 9 | 88.9 | 8.9 |
| rules+kalman+ml | fast | speed | 84 | 100.0 | 0.0 |
| rules+kalman+ml | slow | speed | 16 | 100.0 | 0.0 |
| rules+kalman+ml | fast | jam | 92 | 100.0 | 1.0 |
| rules+kalman+ml | slow | jam | 8 | 100.0 | 1.0 |
