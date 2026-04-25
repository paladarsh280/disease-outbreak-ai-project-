import pandas as pd
import numpy as np
import joblib
import tensorflow as tf
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import os

def evaluate_models():
    print("Loading data...")
    df = pd.read_csv('c:/Users/navneetpal/Downloads/disesase-data/data/csv/features_outbreaks.csv')
    
    feature_cols = [
        'week_clean', 'week_sin', 'week_cos',
        'cases_lag_1', 'cases_lag_2', 'cases_lag_4',
        'cases_rolling_4w_mean',
        'season_Winter', 'season_Summer', 'season_Monsoon', 'season_Post-Monsoon'
    ]
    target_cols = ['target_cases_tplus_1', 'target_cases_tplus_2', 'target_cases_tplus_3', 'target_cases_tplus_4']
    
    df = df.dropna(subset=target_cols)
    
    X = df[feature_cols].values
    y = df[target_cols].values
    
    # Needs the exact same split as train_models.py to evaluate test accurately
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    model_dir = 'c:/Users/navneetpal/Downloads/disesase-data/models'
    
    print("\n--- XGBoost Performance ---")
    xgb_preds = []
    for h in [1, 2, 3, 4]:
        model = joblib.load(f'{model_dir}/xgb_h{h}.joblib')
        pred = model.predict(X_test)
        
        y_test_h = y_test[:, h-1]
        mae = mean_absolute_error(y_test_h, pred)
        r2 = r2_score(y_test_h, pred)
        print(f"Horizon T+{h} - MAE: {mae:.2f} | R2: {r2:.2f}")
        xgb_preds.append(pred)
        
    # Overall XGBoost MAE
    xgb_all_preds = np.column_stack(xgb_preds)
    xgb_overall_mae = mean_absolute_error(y_test, xgb_all_preds)
    print(f"**XGBoost Overall MAE**: {xgb_overall_mae:.2f}")

if __name__ == "__main__":
    evaluate_models()
