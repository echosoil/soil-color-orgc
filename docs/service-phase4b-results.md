# Phase 4B — exploratory model comparison results

Operator supplied aggregate model-comparison-summary.json after executing commit cbfa7bdca5e19ee13483cba40dbb946f560921de. Cached features SHA-256 960409fbbdfcc48743760dd77fb55358da4ce69dc4ee5125343ae0a779026fe1; NumPy 2.3.5, scikit-learn 1.9.0. No private sample records copied. Results not independently reproduced.

221 paired eligible out of 256 matched, 35 grey detector failures; all 256 usable raw. Sample-level groups equal sample IDs. Five outer folds; three inner folds tune by clipped MAE. Previously examined cohort, no independent geographic holdout.

| Model | Paired raw MAE | Paired corrected MAE | All raw MAE | All raw RMSE | All raw R2 |
|---|---:|---:|---:|---:|---:|
| Mean baseline | 2.499 | same | 2.561 | 4.864 | -0.016 |
| Median baseline | 2.182 | same | 2.215 | 5.020 | -0.082 |
| Linear Lab | 2.223 | 2.240 | 2.204 | 4.232 | 0.231 |
| Log-linear Lab | 1.752 | 1.756 | 1.782 | 4.191 | 0.246 |
| Polynomial ridge | 1.996 | 2.048 | 2.026 | 4.195 | 0.244 |
| Log-polynomial ridge | 1.771 | 1.856 | 1.767 | 4.123 | 0.270 |
| Huber boosting | 1.925 | 1.879 | 1.821 | 4.290 | 0.210 |

Errors in organic carbon percentage points. All raw log-polynomial ridge median absolute error 0.767 pp, mean bias -0.605 pp. MAE for >15% laboratory organic carbon 18.643 pp (6 samples). Best paired RMSE/R2 raw polynomial ridge 4.021 / 0.345; lowest paired MAE raw log-linear Lab. No consistent benefit of correction for carbon prediction. This does not establish physical colour accuracy.

Decision: retain exploratory raw log-linear and log-polynomial candidates; do not export/promote a prediction model. Verify lab units/high-carbon observations and assess richer image/environment features, independent spatial holdout and prediction intervals later. Proceed separately with restricted operational pilot for colour characterization. No claim of EOSC integration.
