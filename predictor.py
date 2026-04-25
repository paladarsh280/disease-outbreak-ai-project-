import pandas as pd
import numpy as np
import joblib
import os

FEATURE_COLS = [
    'week_clean', 'week_sin', 'week_cos',
    'year_normalized',
    'cases_lag_1', 'cases_lag_2', 'cases_lag_4', 'cases_lag_8',
    'cases_rolling_4w_mean', 'cases_rolling_4w_max', 'cases_rolling_4w_std',
    'cases_rolling_8w_mean', 'cases_trend',
    'log_cases_lag_1', 'log_cases_lag_2', 'log_cases_rolling_4w_mean',
    'cases_velocity',
    'preci', 'Temp', 'LAI',
    'season_Winter', 'season_Summer', 'season_Monsoon', 'season_Post-Monsoon'
]

def load_models(model_dir):
    xgb_models = {}
    for h in [1, 2, 3, 4]:
        model_path = f'{model_dir}/xgb_h{h}.joblib'
        if os.path.exists(model_path):
            xgb_models[h] = joblib.load(model_path)
    return xgb_models

def get_latest_data(feature_df):
    feature_df = feature_df.sort_values(['year', 'week_clean'], ascending=[False, False])
    latest_year = feature_df['year'].iloc[0]
    latest_week = feature_df['week_clean'].iloc[0]
    
    print(f"Executing Prediction Pipeline for Year {latest_year}, Week {latest_week}")
    latest_df = feature_df[(feature_df['year'] == latest_year) & (feature_df['week_clean'] == latest_week)]
    return latest_df

def make_predictions(latest_df, xgb_models, feature_cols):
    results = []
    
    xgb_preds = {}
    for h, model in xgb_models.items():
        # Predict on log scale then convert back
        log_preds = model.predict(latest_df[feature_cols])
        xgb_preds[h] = np.expm1(log_preds)
        
    for i, row in latest_df.iterrows():
        h_preds = []
        for h in [1, 2, 3, 4]:
            val = xgb_preds[h][latest_df.index.get_loc(i)]
            h_preds.append(max(0, val))  # Sanity clamp
            
        results.append({
            'state': row['state_clean'],
            'disease': row['disease_clean'],
            'pred_w1': h_preds[0],
            'pred_w2': h_preds[1],
            'pred_w3': h_preds[2],
            'pred_w4': h_preds[3],
            'total_4w': sum(h_preds)
        })
        
    return pd.DataFrame(results)

def main():
    model_dir = 'c:/Users/navneetpal/Downloads/disesase-data/models'
    feature_file = 'c:/Users/navneetpal/Downloads/disesase-data/data/csv/features_outbreaks.csv'
    
    if not os.path.exists(feature_file):
        print("Dataset missing.")
        return

    df = pd.read_csv(feature_file)
    latest_df = get_latest_data(df)
    
    xgb_models = load_models(model_dir)
    
    predictions = make_predictions(latest_df, xgb_models, FEATURE_COLS)
    
    state_totals = predictions.groupby('state')['total_4w'].transform('sum')
    predictions['percentage'] = (predictions['total_4w'] / (state_totals + 1e-6)) * 100
    
    predictions.to_csv('c:/Users/navneetpal/Downloads/disesase-data/predictions_result.csv', index=False)
    print("New Predictions Payload Written Out.")

if __name__ == "__main__":
    main()
