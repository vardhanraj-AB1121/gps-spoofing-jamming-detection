# Evaluation report

- Trials per scenario type: **100** (types: normal, jump, drift, speed, jam)
- Duration per trial: **150 s**, seed **2026**
- Every trial randomises: vehicle speed/turn, GPS and INS noise, attack start, length, size and direction.

## Attack detection
| mode | attack | trials | detected | detection_rate_pct | delay_mean_s | delay_median_s | delay_p95_s | gps_only_err_mean_m | our_nav_err_mean_m | our_nav_err_max_m | recovery_mean_s | post_attack_flag_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1014.8 | 1.8 | 11.3 | 6.0 | 1.0 |
| rules+kalman | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1014.8 | 1.8 | 11.3 | 6.0 | 1.0 |
| rules+kalman+ml | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1014.8 | 1.8 | 11.3 | 6.0 | 1.0 |
| rules+kalman-sensitive | jump | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1014.8 | 1.8 | 11.3 | 6.1 | 1.1 |
| rules | drift | 100 | 46 | 46.0 | 13.8 | 12.0 | 23.8 | 35.7 | 9.6 | 56.8 | 5.5 | 11.1 |
| rules+kalman | drift | 100 | 80 | 80.0 | 7.1 | 4.0 | 15.1 | 35.7 | 5.1 | 32.8 | 8.8 | 8.1 |
| rules+kalman+ml | drift | 100 | 93 | 93.0 | 7.3 | 5.0 | 21.8 | 35.7 | 4.2 | 29.5 | 5.5 | 1.1 |
| rules+kalman-sensitive | drift | 100 | 83 | 83.0 | 7.2 | 5.0 | 16.9 | 35.7 | 4.9 | 32.8 | 7.6 | 8.2 |
| rules | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.8 | 1.9 | 18.6 | 5.0 | 0.0 |
| rules+kalman | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.8 | 1.9 | 18.6 | 5.0 | 0.5 |
| rules+kalman+ml | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.8 | 1.9 | 18.6 | 5.0 | 0.0 |
| rules+kalman-sensitive | speed | 100 | 100 | 100.0 | 0.0 | 0.0 | 0.0 | 1.8 | 1.9 | 18.6 | 5.0 | 1.1 |
| rules | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.0 | 5.0 | 0.0 |
| rules+kalman | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.0 | 5.0 | 0.0 |
| rules+kalman+ml | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.0 | 5.0 | 0.0 |
| rules+kalman-sensitive | jam | 100 | 100 | 100.0 | 1.0 | 1.0 | 1.0 | - | 1.3 | 6.0 | 5.0 | 0.0 |

`gps_only_err_mean_m` = average position error if the vehicle simply trusted GPS (no defence). `our_nav_err_*` = error of our navigation solution (INS corrected by trusted GPS).

## False alarms
| mode | clean_seconds | false_alarm_seconds | false_alarms_per_1000s | normal_runs | normal_runs_with_alarm_pct | normal_nav_err_mean_m | normal_nav_err_max_m | alarm_seconds_with_good_gps | alarm_seconds_on_real_gps_fault | real_gps_fault_seconds | false_alarms_per_1000s_good_gps |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | 34037 | 0 | 0.0 | 100 | 0.0 | 0.8 | 3.7 | 0 | 0 | 0 | 0.0 |
| rules+kalman | 34037 | 0 | 0.0 | 100 | 0.0 | 0.8 | 3.7 | 0 | 0 | 0 | 0.0 |
| rules+kalman-sensitive | 34037 | 28 | 0.8 | 100 | 2.0 | 0.8 | 10.8 | 28 | 0 | 0 | 0.8 |
| rules+kalman+ml | 34037 | 2 | 0.1 | 100 | 1.0 | 0.8 | 3.7 | 2 | 0 | 0 | 0.1 |

`false_alarms_per_1000s` counts flagged seconds in attack-free time (normal runs + the time before each attack).

## Slow drift by drift rate
| mode | drift_rate_m_per_s | trials | detection_rate_pct | delay_mean_s |
|---|---|---|---|---|
| rules | 0.6-1.2 | 26 | 0.0 | - |
| rules | 1.2-2.5 | 24 | 54.2 | 21.8 |
| rules | 2.5-5 | 33 | 100.0 | 10.6 |
| rules | 0.3-0.6 | 17 | 0.0 | - |
| rules+kalman | 0.6-1.2 | 26 | 80.8 | 12.1 |
| rules+kalman | 1.2-2.5 | 24 | 100.0 | 6.3 |
| rules+kalman | 2.5-5 | 33 | 100.0 | 3.2 |
| rules+kalman | 0.3-0.6 | 17 | 11.8 | 27.0 |
| rules+kalman-sensitive | 0.6-1.2 | 26 | 84.6 | 11.2 |
| rules+kalman-sensitive | 1.2-2.5 | 24 | 100.0 | 6.2 |
| rules+kalman-sensitive | 2.5-5 | 33 | 100.0 | 3.4 |
| rules+kalman-sensitive | 0.3-0.6 | 17 | 23.5 | 23.8 |
| rules+kalman+ml | 0.6-1.2 | 26 | 96.2 | 9.0 |
| rules+kalman+ml | 1.2-2.5 | 24 | 100.0 | 5.1 |
| rules+kalman+ml | 2.5-5 | 33 | 100.0 | 2.6 |
| rules+kalman+ml | 0.3-0.6 | 17 | 64.7 | 22.4 |

## Confusion matrix (per second) - rules
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 59509 | 1206 | 0 |
| true SPOOFING | 2645 | 9444 | 0 |
| true JAMMING | 100 | 0 | 2096 |

Recall / precision: NORMAL: 0.980 / 0.956, SPOOFING: 0.781 / 0.887, JAMMING: 0.954 / 1.000

## Confusion matrix (per second) - rules+kalman
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 59755 | 960 | 0 |
| true SPOOFING | 1442 | 10647 | 0 |
| true JAMMING | 100 | 0 | 2096 |

Recall / precision: NORMAL: 0.984 / 0.975, SPOOFING: 0.881 / 0.917, JAMMING: 0.954 / 1.000

## Confusion matrix (per second) - rules+kalman-sensitive
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 59644 | 1071 | 0 |
| true SPOOFING | 1383 | 10706 | 0 |
| true JAMMING | 100 | 0 | 2096 |

Recall / precision: NORMAL: 0.982 / 0.976, SPOOFING: 0.886 / 0.909, JAMMING: 0.954 / 1.000

## Confusion matrix (per second) - rules+kalman+ml
|  | pred NORMAL | pred SPOOFING | pred JAMMING |
|---|---|---|---|
| true NORMAL | 60506 | 209 | 0 |
| true SPOOFING | 1101 | 10988 | 0 |
| true JAMMING | 100 | 0 | 2096 |

Recall / precision: NORMAL: 0.997 / 0.981, SPOOFING: 0.909 / 0.981, JAMMING: 0.954 / 1.000

## Charts
detection_rate.png, detection_delay.png, drift_rate_vs_delay.png, navigation_error.png, confusion_matrices.png

## Honest notes
- All data is simulated with Gaussian noise; real recorded data (Order 4) can behave differently.
- Per-second confusion matrices count the few seconds after an attack ends while a detector's window clears.
- Very slow drifts (below ~0.6 m/s) are the hardest case; the table above shows how each detector copes.

## Data source
GeoLife: real motion, simulated GPS noise. Windows: **clean** (a recorded GPS fix more than 20 m from the reference path counts as a real GPS fault).

## Results by speed class
| mode | speed_class | kind | trials | detection_rate_pct | delay_mean_s |
|---|---|---|---|---|---|
| rules | slow | jump | 31 | 100.0 | 0.0 |
| rules | walk | jump | 28 | 100.0 | 0.0 |
| rules | fast | jump | 41 | 100.0 | 0.0 |
| rules | walk | drift | 33 | 45.5 | 13.3 |
| rules | fast | drift | 44 | 47.7 | 14.6 |
| rules | slow | drift | 23 | 43.5 | 12.6 |
| rules | walk | speed | 31 | 100.0 | 0.0 |
| rules | fast | speed | 41 | 100.0 | 0.0 |
| rules | slow | speed | 28 | 100.0 | 0.0 |
| rules | slow | jam | 26 | 100.0 | 1.0 |
| rules | fast | jam | 37 | 100.0 | 1.0 |
| rules | walk | jam | 37 | 100.0 | 1.0 |
| rules+kalman | slow | jump | 31 | 100.0 | 0.0 |
| rules+kalman | walk | jump | 28 | 100.0 | 0.0 |
| rules+kalman | fast | jump | 41 | 100.0 | 0.0 |
| rules+kalman | walk | drift | 33 | 72.7 | 6.7 |
| rules+kalman | fast | drift | 44 | 77.3 | 7.2 |
| rules+kalman | slow | drift | 23 | 95.7 | 7.2 |
| rules+kalman | walk | speed | 31 | 100.0 | 0.0 |
| rules+kalman | fast | speed | 41 | 100.0 | 0.0 |
| rules+kalman | slow | speed | 28 | 100.0 | 0.0 |
| rules+kalman | slow | jam | 26 | 100.0 | 1.0 |
| rules+kalman | fast | jam | 37 | 100.0 | 1.0 |
| rules+kalman | walk | jam | 37 | 100.0 | 1.0 |
| rules+kalman-sensitive | slow | jump | 31 | 100.0 | 0.0 |
| rules+kalman-sensitive | walk | jump | 28 | 100.0 | 0.0 |
| rules+kalman-sensitive | fast | jump | 41 | 100.0 | 0.0 |
| rules+kalman-sensitive | walk | drift | 33 | 75.8 | 7.0 |
| rules+kalman-sensitive | fast | drift | 44 | 81.8 | 8.1 |
| rules+kalman-sensitive | slow | drift | 23 | 95.7 | 6.2 |
| rules+kalman-sensitive | walk | speed | 31 | 100.0 | 0.0 |
| rules+kalman-sensitive | fast | speed | 41 | 100.0 | 0.0 |
| rules+kalman-sensitive | slow | speed | 28 | 100.0 | 0.0 |
| rules+kalman-sensitive | slow | jam | 26 | 100.0 | 1.0 |
| rules+kalman-sensitive | fast | jam | 37 | 100.0 | 1.0 |
| rules+kalman-sensitive | walk | jam | 37 | 100.0 | 1.0 |
| rules+kalman+ml | slow | jump | 31 | 100.0 | 0.0 |
| rules+kalman+ml | walk | jump | 28 | 100.0 | 0.0 |
| rules+kalman+ml | fast | jump | 41 | 100.0 | 0.0 |
| rules+kalman+ml | walk | drift | 33 | 84.8 | 6.4 |
| rules+kalman+ml | fast | drift | 44 | 97.7 | 8.7 |
| rules+kalman+ml | slow | drift | 23 | 95.7 | 5.6 |
| rules+kalman+ml | walk | speed | 31 | 100.0 | 0.0 |
| rules+kalman+ml | fast | speed | 41 | 100.0 | 0.0 |
| rules+kalman+ml | slow | speed | 28 | 100.0 | 0.0 |
| rules+kalman+ml | slow | jam | 26 | 100.0 | 1.0 |
| rules+kalman+ml | fast | jam | 37 | 100.0 | 1.0 |
| rules+kalman+ml | walk | jam | 37 | 100.0 | 1.0 |
