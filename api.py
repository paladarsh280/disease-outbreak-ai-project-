from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import json
import os

app = FastAPI(title="Disease Outbreak Prediction API - V3")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(__file__)
DATA_PATH = os.path.join(BASE_DIR, "predictions_result.csv")
MODEL_DIR = os.path.join(BASE_DIR, "models")


@app.get("/api/predictions")
def get_predictions():
    if not os.path.exists(DATA_PATH):
        raise HTTPException(status_code=404, detail="Predictions file not found")

    try:
        df = pd.read_csv(DATA_PATH)
        result = {}
        for state in df['state'].unique():
            state_df = df[df['state'] == state].copy()
            state_df = state_df.sort_values(by='total_4w', ascending=False)
            top_df = state_df.head(10)
            result[state] = top_df.to_dict(orient='records')

        return {
            "status": "success",
            "data": result,
            "states": sorted(df['state'].unique().tolist())
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/model-info")
def get_model_info():
    """Serve model metrics, feature importances, and SHAP values."""
    metrics = {}
    importances = {}
    shap_data = {}
    thresholds = {}

    for fname, target in [
        ("metrics.json", "metrics"),
        ("feature_importances.json", "importances"),
        ("shap_importances.json", "shap"),
        ("alert_thresholds.json", "thresholds"),
    ]:
        fpath = os.path.join(MODEL_DIR, fname)
        if os.path.exists(fpath):
            with open(fpath, 'r') as f:
                data = json.load(f)
                if target == "metrics":
                    metrics = data
                elif target == "importances":
                    importances = data
                elif target == "shap":
                    shap_data = data
                elif target == "thresholds":
                    thresholds = data

    return {
        "status": "success",
        "metrics": metrics,
        "feature_importances": importances,
        "shap_importances": shap_data,
        "alert_thresholds": thresholds,
        "model_type": metrics.get("xgboost", {}).get("model_type", "XGBoost"),
        "cv_strategy": metrics.get("xgboost", {}).get("cv_strategy", "TimeSeriesSplit"),
    }


@app.get("/api/geo-predictions")
def get_geo_predictions():
    """Serve geo-located predictions for the map."""
    geo_path = os.path.join(MODEL_DIR, "predictions_geo.json")
    if not os.path.exists(geo_path):
        return {"status": "success", "data": []}
    
    with open(geo_path, 'r') as f:
        data = json.load(f)
    return {"status": "success", "data": data}


@app.get("/api/alerts")
def get_alerts():
    """Serve active outbreak alerts with thresholds."""
    geo_path = os.path.join(MODEL_DIR, "predictions_geo.json")
    thresh_path = os.path.join(MODEL_DIR, "alert_thresholds.json")
    
    alerts = []
    if os.path.exists(geo_path):
        with open(geo_path, 'r') as f:
            preds = json.load(f)
        alerts = [p for p in preds if p.get('is_outbreak')]
    
    thresholds = {}
    if os.path.exists(thresh_path):
        with open(thresh_path, 'r') as f:
            thresholds = json.load(f)
    
    return {
        "status": "success",
        "active_alerts": len(alerts),
        "alerts": sorted(alerts, key=lambda x: x.get('pred_cases', 0), reverse=True),
        "thresholds": thresholds,
    }


@app.get("/api/model-comparison")
def get_model_comparison():
    """Serve XGBoost vs LSTM vs Prophet vs ARIMA side-by-side."""
    metrics_path = os.path.join(MODEL_DIR, "metrics.json")
    if not os.path.exists(metrics_path):
        return {"status": "success", "comparison": []}
    with open(metrics_path, 'r') as f:
        m = json.load(f)

    xgb = m.get('xgboost', {})
    arima = m.get('arima', {})
    lstm_dict = m.get('lstm', {})
    prophet_dict = m.get('prophet', {})

    best_lstm = max(lstm_dict.items(), key=lambda x: x[1].get('r2',-999)) if lstm_dict else ('N/A', {'r2':None,'mae':None})
    best_prophet = max(prophet_dict.items(), key=lambda x: x[1].get('r2',-999)) if prophet_dict else ('N/A', {'r2':None,'mae':None})

    comparison = [
        {"model": "XGBoost", "type": "Regression + Classification",
         "r2": xgb.get('r2_mean'), "mae": xgb.get('mae_mean'),
         "f1": xgb.get('f1_mean'), "precision": xgb.get('precision_mean'),
         "recall": xgb.get('recall_mean'), "accuracy": xgb.get('accuracy_mean'),
         "cv": xgb.get('cv_strategy','TimeSeriesSplit'), "note": "Primary model"},
        {"model": f"LSTM ({best_lstm[0]})", "type": "Deep Learning Time-Series",
         "r2": best_lstm[1].get('r2'), "mae": best_lstm[1].get('mae'),
         "f1": None, "precision": None, "recall": None, "accuracy": None,
         "cv": "80/20 chronological", "note": f"Best disease: {best_lstm[0]}"},
        {"model": f"Prophet ({best_prophet[0]})", "type": "Bayesian Seasonal Decomposition",
         "r2": best_prophet[1].get('r2'), "mae": best_prophet[1].get('mae'),
         "f1": None, "precision": None, "recall": None, "accuracy": None,
         "cv": "80/20 chronological", "note": "Multiplicative seasonality"},
        {"model": "ARIMA(2,1,2)", "type": "Statistical Baseline",
         "r2": arima.get('r2'), "mae": arima.get('mae'),
         "f1": None, "precision": None, "recall": None, "accuracy": None,
         "cv": "80/20 chronological", "note": "National aggregate baseline"},
    ]
    return {"status": "success", "comparison": comparison, "full_metrics": m}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
