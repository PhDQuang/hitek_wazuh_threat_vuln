# Experiment summary

| dataset | features | model | split | test rows | accuracy | balanced accuracy | macro F1 | attack precision | attack recall | PR-AUC | threshold |
|---|---|---|---|---|---|---|---|---|---|---|---|
| raw | full | histgb | day | 32600 | 0.5300 | 0.6207 | 0.5038 | 0.9980 | 0.2422 | 0.8489 | default |
| raw | full | histgb | day | 32600 | 0.5347 | 0.6228 | 0.5114 | 0.9773 | 0.2552 | 0.8489 | 0.007297 |
| raw | full | histgb | random | 20000 | 0.9983 | 0.9984 | 0.9983 | 0.9977 | 0.9990 | 0.9999 | default |
| raw | full | logistic_regression | random | 20000 | 0.9377 | 0.9377 | 0.9377 | 0.9224 | 0.9558 | 0.9673 | 0.493169 |
| raw | full | random_forest | random | 20000 | 0.9978 | 0.9977 | 0.9977 | 0.9974 | 0.9981 | 0.9998 | 0.421935 |
| clean | suricata | histgb | day | 35183 | 0.6438 | 0.7038 | 0.6395 | 0.9602 | 0.4361 | 0.8089 | 0.001402 |
| clean | suricata | histgb | random | 20000 | 0.9909 | 0.9909 | 0.9909 | 0.9866 | 0.9953 | 0.9995 | 0.528437 |
| clean | suricata | logistic_regression | random | 20000 | 0.7861 | 0.7861 | 0.7842 | 0.7418 | 0.8776 | 0.8464 | 0.430457 |
| clean | suricata | random_forest | random | 20000 | 0.9905 | 0.9905 | 0.9904 | 0.9878 | 0.9932 | 0.9995 | 0.542963 |
