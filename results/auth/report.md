# Signed GPS packets - evaluation

- detector layers: **rules + Kalman + ML**; 40 random trials per attack and setting; 150 s each; seed 2026
- *fix compromised* = the fix handed to the detector was > 20 m from the truth (or > 20 m/s too fast)
- *stopped by signature* = forged/stale/replayed packets were rejected and no false fix got through

## Results
| attack | authentication | trials | fix_compromised_pct | compromised_seconds_mean | stopped_by_signature_pct | caught_by_layers_pct | detected_pct | delay_mean_s | nav_err_mean_m | nav_err_max_m |
|---|---|---|---|---|---|---|---|---|---|---|
| forged jump (no key) | off (legacy) | 40 | 100.0 | 40.1 | 0.0 | 100.0 | 100.0 | 0.0 | 1.8 | 7.7 |
| forged jump (no key) | ON | 40 | 0.0 | 0.0 | 100.0 | 0.0 | 100.0 | 0.0 | 0.8 | 2.7 |
| forged drift (no key) | off (legacy) | 40 | 100.0 | 35.7 | 0.0 | 100.0 | 100.0 | 2.3 | 2.5 | 6.7 |
| forged drift (no key) | ON | 40 | 0.0 | 0.0 | 100.0 | 0.0 | 100.0 | 0.0 | 0.8 | 2.5 |
| forged speed (no key) | off (legacy) | 40 | 100.0 | 41.0 | 0.0 | 100.0 | 100.0 | 0.0 | 1.7 | 5.9 |
| forged speed (no key) | ON | 40 | 0.0 | 0.0 | 100.0 | 0.0 | 100.0 | 0.0 | 0.8 | 3.1 |
| jamming | off (legacy) | 40 | 0.0 | 0.0 | 0.0 | 100.0 | 100.0 | 1.0 | 1.7 | 8.6 |
| jamming | ON | 40 | 0.0 | 0.0 | 0.0 | 100.0 | 100.0 | 1.0 | 1.7 | 8.6 |
| replay of old packets | off (legacy) | 40 | 100.0 | 41.4 | 0.0 | 100.0 | 100.0 | 0.0 | 1.4 | 6.3 |
| replay of old packets | ON | 40 | 0.0 | 0.0 | 100.0 | 2.5 | 100.0 | 0.0 | 0.8 | 2.8 |
| STOLEN KEY jump | off (legacy) | 40 | 100.0 | 39.6 | 0.0 | 100.0 | 100.0 | 0.0 | 1.7 | 5.5 |
| STOLEN KEY jump | ON | 40 | 100.0 | 39.6 | 0.0 | 100.0 | 100.0 | 0.0 | 1.7 | 5.5 |
| STOLEN KEY drift | off (legacy) | 40 | 100.0 | 35.5 | 0.0 | 100.0 | 100.0 | 2.3 | 2.5 | 7.5 |
| STOLEN KEY drift | ON | 40 | 100.0 | 35.5 | 0.0 | 100.0 | 100.0 | 2.3 | 2.5 | 7.5 |
| meaconing (jam + delayed replay) | off (legacy) | 40 | 47.5 | 12.2 | 0.0 | 70.0 | 70.0 | 4.0 | 4.0 | 16.8 |
| meaconing (jam + delayed replay) | ON | 40 | 47.5 | 12.0 | 52.5 | 92.5 | 100.0 | 0.0 | 4.0 | 16.8 |

## False alarms without any attack
| authentication | clean_seconds | false_alarm_seconds | false_alarms_per_1000s |
|---|---|---|---|
| off (legacy) | 6000 | 1 | 0.17 |
| ON | 6000 | 1 | 0.17 |

## What signing cannot do
- **Jamming** is physical: nothing is authenticated if nothing arrives. The rules layer still detects it.
- **Stolen key**: a validly signed fake passes the signature check; the Kalman / ML layers must catch it.
- **Meaconing**: replaying the previous genuine packet stays inside the 2 s freshness window, so it is accepted; the damage is limited to about speed x 1 s.
- Simulation caveat: civil GPS is not signed today (Galileo OSNMA authenticates the navigation message); this models that idea at the data level.
