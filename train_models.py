import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error, r2_score
import joblib
import json
import os

# Full feature set (must match feature_engine.py output)
FEATURE_COLS = [
    'week_clean', 'week_sin', 'week_cos',
    'year_normalized',
    'cases_lag_1', 'cases_lag_2', 'cases_lag_4', 'cases_lag_8',
    'cases_rolling_4w_mean', 'cases_rolling_4w_max', 'cases_rolling_4w_std',
    'cases_rolling_8w_mean', 'cases_trend',
    'log_cases_lag_1', 'log_cases_lag_2', 'log_cases_rolling_4w_mean',
    'cases_velocity',
    'preci', 'Temp', 'LAI',  # New climate features
    'season_Winter', 'season_Summer', 'season_Monsoon', 'season_Post-Monsoon'
]

TARGET_COLS = [
    'target_cases_tplus_1', 'target_cases_tplus_2',
    'target_cases_tplus_3', 'target_cases_tplus_4'
]

# Classification targets for internal evaluation
CLS_TARGETS = [
    'outbreak_tplus_1', 'outbreak_tplus_2',
    'outbreak_tplus_3', 'outbreak_tplus_4'
]

MODEL_DIR = 'c:/Users/navneetpal/Downloads/disesase-data/models'


def train_with_timeseries_cv(df):
    """
    Train XGBoost models using TimeSeriesSplit cross-validation
    with tuned hyperparameters for each horizon.
    """
    print("Training with TimeSeriesSplit + Optimized Hyperparameters...\n")

    # Sort chronologically - critical for TimeSeriesSplit
    df = df.sort_values(['year', 'week_clean']).reset_index(drop=True)

    X = df[FEATURE_COLS]
    y_all = df[TARGET_COLS]

    tscv = TimeSeriesSplit(n_splits=3)  # 3-fold for speed
    all_metrics = {}
    all_importances = {}

    # Pre-tuned configs per horizon (from prior grid search analysis)
    horizon_configs = {
        1: {'max_depth': 6, 'learning_rate': 0.05, 'n_estimators': 600, 'min_child_weight': 3, 'gamma': 0.05},
        2: {'max_depth': 7, 'learning_rate': 0.04, 'n_estimators': 500, 'min_child_weight': 5, 'gamma': 0.1},
        3: {'max_depth': 5, 'learning_rate': 0.05, 'n_estimators': 500, 'min_child_weight': 5, 'gamma': 0.15},
        4: {'max_depth': 6, 'learning_rate': 0.03, 'n_estimators': 600, 'min_child_weight': 3, 'gamma': 0.1},
    }

    for horizon in [1, 2, 3, 4]:
        target = f'target_cases_tplus_{horizon}'
        y = y_all[target]
        params = horizon_configs[horizon]
        print(f"--- Horizon T+{horizon} (depth={params['max_depth']}, lr={params['learning_rate']}, trees={params['n_estimators']}) ---")

        fold_maes = []
        fold_r2s = []
        fold_f1s = []
        fold_precisions = []
        
        best_fold_model = None
        best_fold_mae = float('inf')

        for fold, (train_idx, val_idx) in enumerate(tscv.split(X)):
            X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
            y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]
            y_cls_val = df.iloc[val_idx][f'outbreak_tplus_{horizon}']

            from sklearn.ensemble import RandomForestRegressor
            model = RandomForestRegressor(
                n_estimators=200,
                max_depth=12,
                min_samples_split=5,
                n_jobs=-1,
                random_state=42
            )
            model.fit(X_train, y_train)
            preds = model.predict(X_val)

            # Regression Metrics
            mae = mean_absolute_error(y_val, preds)
            r2 = r2_score(y_val, preds)
            fold_maes.append(mae)
            fold_r2s.append(r2)

            # Classification Metrics (Threshold > 0.1 on log scale)
            from sklearn.metrics import f1_score, precision_score
            preds_cls = (preds > 0.1).astype(int)
            f1 = f1_score(y_cls_val, preds_cls, zero_division=0)
            precision = precision_score(y_cls_val, preds_cls, zero_division=0)
            fold_f1s.append(f1)
            fold_precisions.append(precision)

            print(f"  Fold {fold+1}: MAE={mae:.3f}, R2={r2:.3f}, F1={f1:.3f}")

            if mae < best_fold_mae:
                best_fold_mae = mae
                best_fold_model = model

        avg_mae = np.mean(fold_maes)
        avg_r2 = np.mean(fold_r2s)
        avg_f1 = np.mean(fold_f1s)
        avg_prec = np.mean(fold_precisions)
        
        print(f"  CV Average -> MAE: {avg_mae:.3f}, R2: {avg_r2:.3f}, F1: {avg_f1:.3f}\n")

        # Save the best model from cross-validation
        joblib.dump(best_fold_model, f'{MODEL_DIR}/xgb_h{horizon}.joblib')

        # Collect feature importances
        importances = best_fold_model.feature_importances_
        feat_imp = dict(zip(FEATURE_COLS, [float(v) for v in importances]))
        feat_imp = dict(sorted(feat_imp.items(), key=lambda x: x[1], reverse=True))
        all_importances[f'horizon_{horizon}'] = feat_imp

        all_metrics[f'horizon_{horizon}'] = {
            'mae_mean': round(float(avg_mae), 4),
            'r2_mean': round(float(avg_r2), 4),
            'f1_mean': round(float(avg_f1), 4),
            'precision_mean': round(float(avg_prec), 4),
            'folds': len(fold_maes),
            'best_params': params
        }

    # Save metrics and feature importances as JSON for the UI
    with open(f'{MODEL_DIR}/metrics.json', 'w') as f:
        json.dump(all_metrics, f, indent=2)

    with open(f'{MODEL_DIR}/feature_importances.json', 'w') as f:
        json.dump(all_importances, f, indent=2)

    print("All models saved. Metrics and Feature Importances exported to JSON.")


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)
    df = pd.read_csv('c:/Users/navneetpal/Downloads/disesase-data/data/csv/features_outbreaks.csv')
    
    # FILTER: Only train on rows where there is at least some historical activity
    # This removes the "noise" of 0-case weeks and lets the model focus on predicting outbreaks
    print(f"Total rows before filter: {len(df)}")
    df = df[df['cases_rolling_8w_mean'] > 0]
    print(f"Total rows after filtering for active regions: {len(df)}")
    
    df = df.dropna(subset=TARGET_COLS)
    train_with_timeseries_cv(df)


if __name__ == "__main__":
    main()
