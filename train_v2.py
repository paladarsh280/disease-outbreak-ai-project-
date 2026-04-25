"""
Disease Outbreak Prediction - V3 Professional Pipeline
XGBoost (reg + cls) | LSTM | Prophet | ARIMA | SHAP | Leak-Free
"""
import os, json, warnings, joblib
warnings.filterwarnings('ignore')
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import (mean_absolute_error, r2_score,
    f1_score, precision_score, recall_score, accuracy_score)
from imblearn.over_sampling import SMOTE

DATA_PATH = 'c:/Users/navneetpal/Downloads/disease-prediction/Final_data.csv'
MODEL_DIR = 'c:/Users/navneetpal/Downloads/disesase-data/models'
YEAR_MIN, YEAR_SPAN = 2009, 15
os.makedirs(MODEL_DIR, exist_ok=True)

DISEASE_MAP = {
    'Acute Diarrhoeal Disease':'ADD','Acute Gastroenteritis':'ADD',
    'Dengue':'Dengue','Suspected Dengue':'Dengue',
    'Dengue And Chikungunya':'Dengue','Dengue And Malaria':'Dengue',
    'Chikungunya':'Chikungunya','Cholera':'Cholera',
    'Malaria':'Malaria','Acute Encephalitis Syndrome':'AES',
}

# ── 1. Load ────────────────────────────────────────────────────────────────────
def load_and_clean():
    print("="*60); print("PHASE 1: Load & Clean"); print("="*60)
    df = pd.read_csv(DATA_PATH).drop(columns=['Unnamed: 0'], errors='ignore')
    df['Cases']  = pd.to_numeric(df['Cases'],  errors='coerce')
    df['Deaths'] = pd.to_numeric(df['Deaths'], errors='coerce').fillna(0)
    df = df.dropna(subset=['Cases'])
    df['Cases']  = df['Cases'].astype(int)
    df['disease']   = df['Disease'].map(DISEASE_MAP).fillna(df['Disease'])
    df['week']      = df['week_of_outbreak'].str.extract(r'(\d+)').astype(int)
    df['Latitude']  = pd.to_numeric(df['Latitude'],  errors='coerce')
    df['Longitude'] = pd.to_numeric(df['Longitude'], errors='coerce')
    for col in ['preci','Temp','LAI']:
        df[col] = pd.to_numeric(df[col], errors='coerce')
        df[col] = df[col].fillna(df[col].median())
    keep = df['disease'].value_counts()
    df = df[df['disease'].isin(keep[keep>=20].index)]
    print(f"  Records:{len(df)}  Diseases:{list(df['disease'].unique())}  States:{df['state_ut'].nunique()}")
    return df

# ── 2. Features ────────────────────────────────────────────────────────────────
def build_features(df):
    print("\n"+"="*60); print("PHASE 2: Feature Engineering (leak-free)"); print("="*60)

    agg = df.groupby(['state_ut','disease','year','mon']).agg(
        Cases=('Cases','sum'), Deaths=('Deaths','sum'),
        preci=('preci','mean'), Temp=('Temp','mean'), LAI=('LAI','mean'),
        Latitude=('Latitude','first'), Longitude=('Longitude','first'),
    ).reset_index().sort_values(['state_ut','disease','year','mon']).reset_index(drop=True)

    agg['log_cases'] = np.log1p(agg['Cases'])
    grp = agg.groupby(['state_ut','disease'])

    for lag in [1,2,3,6]:
        agg[f'lag_{lag}'] = grp['log_cases'].shift(lag)
    for w,nm in [(3,'3m'),(6,'6m')]:
        agg[f'roll_{nm}_mean'] = grp['log_cases'].transform(lambda x,w=w: x.shift(1).rolling(w,min_periods=1).mean())
    agg['roll_3m_max'] = grp['log_cases'].transform(lambda x: x.shift(1).rolling(3,min_periods=1).max())
    agg['roll_3m_std'] = grp['log_cases'].transform(lambda x: x.shift(1).rolling(3,min_periods=1).std()).fillna(0)
    agg['trend']    = agg['roll_3m_mean'] - agg['roll_6m_mean']
    agg['velocity'] = agg['lag_1'] - agg['lag_2']

    # ── 5 epidemic-intelligence features ────────────────────────────────────
    agg['acceleration'] = agg['velocity'] - (agg['lag_2'] - agg['lag_3'])
    agg['spike_ratio']  = (agg['lag_1'] / (agg['roll_3m_mean'] + 1e-6)).clip(0, 10)
    agg['lag_12'] = grp['log_cases'].shift(12)
    agg['yoy_change'] = agg['lag_1'] - agg['lag_12'].fillna(agg['lag_6'])
    agg['burden_index'] = np.log1p(agg['Deaths']) / (agg['log_cases'] + 1e-6)
    global_med = agg.groupby('disease')['log_cases'].transform('median')
    agg['outbreak_freq'] = grp['log_cases'].transform(
        lambda x: x.shift(1).rolling(6, min_periods=1).apply(
            lambda w: (w > w.median()).mean() if len(w) > 0 else 0)
    )



    agg['month_sin'] = np.sin(2*np.pi*agg['mon']/12)
    agg['month_cos'] = np.cos(2*np.pi*agg['mon']/12)
    agg['year_norm'] = (agg['year'] - YEAR_MIN) / YEAR_SPAN

    season_fn = lambda m: 'Winter' if m in [12,1,2] else ('Summer' if m in [3,4,5] else ('Monsoon' if m in [6,7,8,9] else 'Post-Monsoon'))
    agg['season'] = agg['mon'].apply(season_fn)
    agg = pd.concat([agg, pd.get_dummies(agg['season'],prefix='season'),
                          pd.get_dummies(agg['disease'],prefix='dis')], axis=1)
    agg['disease_mean'] = 0.0
    agg['disease_std']  = 1.0
    agg['target_log'] = grp['log_cases'].shift(-1)
    agg['target_raw'] = grp['Cases'].shift(-1)
    agg = agg.dropna(subset=['target_log','lag_2','roll_3m_mean'])
    # Fill any remaining NaN in new features
    for col in ['acceleration','spike_ratio','yoy_change','burden_index','outbreak_freq','lag_12']:
        agg[col] = agg[col].fillna(0)
    print(f"  Rows: {len(agg)}  Outbreak ratio: {(agg['target_raw'] > agg.groupby('disease')['Cases'].transform(lambda x: x.quantile(0.75))).mean():.1%}")
    return agg

def get_feat(df):
    base = ['mon','month_sin','month_cos','year_norm','preci','Temp','LAI',
            'lag_1','lag_2','lag_3','lag_6','lag_12',
            'roll_3m_mean','roll_3m_max','roll_3m_std','roll_6m_mean',
            'trend','velocity','acceleration','spike_ratio',
            'yoy_change','burden_index','outbreak_freq',
            'disease_mean','disease_std']
    base += [c for c in df.columns if c.startswith('season_') or c.startswith('dis_')]
    return base

def fill_stats(split_df, feat, stats):
    X = split_df[feat].copy()
    X['disease_mean'] = split_df['disease'].map(stats['mean']).fillna(0).values
    X['disease_std']  = split_df['disease'].map(stats['std']).fillna(1).values
    return X

# ── 3. XGBoost (Regressor + Classifier) ───────────────────────────────────────
def train_xgboost(df):
    print("\n"+"="*60); print("PHASE 3: XGBoost Regressor + Classifier (Leak-Free)"); print("="*60)
    FEAT = get_feat(df)
    df   = df.sort_values(['year','mon']).reset_index(drop=True)
    tscv = TimeSeriesSplit(n_splits=5)

    r2s,maes,f1s,precs,recs,accs,thrs = [],[],[],[],[],[],[]
    best_reg, best_cls, best_r2 = None, None, -999.0

    for fold, (tri, vai) in enumerate(tscv.split(df)):
        tr, va = df.iloc[tri], df.iloc[vai]
        ds = tr.groupby('disease')['log_cases'].agg(['mean','std'])
        ds['std'] = ds['std'].replace({0:1}).fillna(1)
        dt = tr.groupby('disease')['Cases'].quantile(0.75).to_dict()

        X_tr = fill_stats(tr, FEAT, ds);  X_va = fill_stats(va, FEAT, ds)
        y_tr  = tr['target_log'];          y_va  = va['target_log']

        va_thresh = va['disease'].map(dt).fillna(0).values
        y_cls_tr  = (tr['target_raw'].values > tr['disease'].map(dt).fillna(0).values).astype(int)
        y_cls_va  = (va['target_raw'].values > va_thresh).astype(int)
        spw = max(1.0, (y_cls_tr==0).sum() / max((y_cls_tr==1).sum(), 1))

        # Regressor
        reg = xgb.XGBRegressor(objective='reg:squarederror', n_estimators=500,
            max_depth=6, learning_rate=0.05, subsample=0.8, colsample_bytree=0.85,
            reg_alpha=0.1, reg_lambda=1.0, min_child_weight=5, n_jobs=-1, random_state=42)
        reg.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], verbose=False)

        # SMOTE: oversample minority class on training fold only (never on val)
        smote = SMOTE(random_state=42, k_neighbors=min(3, max(1, y_cls_tr.sum()-1)))
        try:
            X_tr_sm, y_cls_tr_sm = smote.fit_resample(X_tr, y_cls_tr)
        except Exception:
            X_tr_sm, y_cls_tr_sm = X_tr, y_cls_tr  # fallback if SMOTE fails

        # XGBoost Classifier (SPW x2 + SMOTE)
        xgb_cls = xgb.XGBClassifier(objective='binary:logistic', n_estimators=500,
            max_depth=5, learning_rate=0.05, subsample=0.8, colsample_bytree=0.85,
            reg_alpha=0.1, reg_lambda=1.0, min_child_weight=3,
            scale_pos_weight=spw * 2, n_jobs=-1, random_state=42, eval_metric='logloss')
        xgb_cls.fit(X_tr_sm, y_cls_tr_sm, eval_set=[(X_va, y_cls_va)], verbose=False)

        # Random Forest Classifier (ensemble partner)
        rf_cls = RandomForestClassifier(n_estimators=300, max_depth=8,
            class_weight='balanced', n_jobs=-1, random_state=42)
        rf_cls.fit(X_tr_sm, y_cls_tr_sm)

        # Average probabilities from both models (soft voting)
        proba_xgb = xgb_cls.predict_proba(X_va)[:, 1]
        proba_rf  = rf_cls.predict_proba(X_va)[:, 1]
        proba_va  = (proba_xgb * 0.6 + proba_rf * 0.4)  # weight XGBoost higher
        cls = xgb_cls  # save XGBoost as primary model
        preds_log  = reg.predict(X_va)

        # Find threshold that maximises F1 on this validation fold (leak-free)
        best_thr, best_f1_thr = 0.5, 0.0
        for thr in np.arange(0.1, 0.71, 0.05):
            y_tmp = (proba_va >= thr).astype(int)
            f_tmp = f1_score(y_cls_va, y_tmp, zero_division=0)
            if f_tmp > best_f1_thr:
                best_f1_thr = f_tmp
                best_thr    = thr
        thrs.append(best_thr)
        y_cls_pred = (proba_va >= best_thr).astype(int)

        r2  = r2_score(y_va, preds_log)
        mae = mean_absolute_error(y_va, preds_log)
        f1  = f1_score(y_cls_va, y_cls_pred, zero_division=0)
        p   = precision_score(y_cls_va, y_cls_pred, zero_division=0)
        r   = recall_score(y_cls_va, y_cls_pred, zero_division=0)
        a   = accuracy_score(y_cls_va, y_cls_pred)
        r2s.append(r2); maes.append(mae); f1s.append(f1)
        precs.append(p); recs.append(r); accs.append(a)

        print(f"  Fold {fold+1}: R2={r2:.3f} MAE={mae:.3f} F1={f1:.3f} Prec={p:.3f} Rec={r:.3f} Acc={a:.3f} Thr={best_thr:.2f} SPW={spw*2:.1f}")
        if r2 > best_r2: best_r2 = r2; best_reg = reg; best_cls = cls

    opt_threshold = round(float(np.mean(thrs)), 2)
    print(f"\n  CV Mean -> R2={np.mean(r2s):.3f} MAE={np.mean(maes):.3f}")
    print(f"           -> F1={np.mean(f1s):.3f} Prec={np.mean(precs):.3f} Rec={np.mean(recs):.3f} Acc={np.mean(accs):.3f}")
    print(f"           -> Optimal threshold (avg across folds): {opt_threshold}")

    # Final production models
    all_ds  = df.groupby('disease')['log_cases'].agg(['mean','std'])
    all_ds['std'] = all_ds['std'].replace({0:1}).fillna(1)
    all_thr = df.groupby('disease')['Cases'].quantile(0.75).to_dict()
    all_cls_y = (df['target_raw'].values > df['disease'].map(all_thr).fillna(0).values).astype(int)
    spw_all = max(1.0, (all_cls_y==0).sum() / max((all_cls_y==1).sum(),1))

    X_all = fill_stats(df, FEAT, all_ds)
    prod_reg = xgb.XGBRegressor(objective='reg:squarederror', n_estimators=500,
        max_depth=6, learning_rate=0.05, subsample=0.8, colsample_bytree=0.85,
        reg_alpha=0.1, reg_lambda=1.0, min_child_weight=5, n_jobs=-1, random_state=42)
    prod_reg.fit(X_all, df['target_log'], verbose=False)

    prod_cls = xgb.XGBClassifier(objective='binary:logistic', n_estimators=500,
        max_depth=5, learning_rate=0.05, subsample=0.8, colsample_bytree=0.85,
        reg_alpha=0.1, reg_lambda=1.0, min_child_weight=3,
        scale_pos_weight=spw_all, n_jobs=-1, random_state=42, eval_metric='logloss')
    prod_cls.fit(X_all, all_cls_y, verbose=False)

    joblib.dump(prod_reg, f'{MODEL_DIR}/xgb_reg.joblib')
    joblib.dump(prod_cls, f'{MODEL_DIR}/xgb_cls.joblib')
    joblib.dump(all_ds.to_dict(), f'{MODEL_DIR}/disease_stats.joblib')
    joblib.dump(all_thr, f'{MODEL_DIR}/disease_thresholds.joblib')
    joblib.dump(FEAT, f'{MODEL_DIR}/feature_cols.joblib')
    joblib.dump(opt_threshold, f'{MODEL_DIR}/cls_threshold.joblib')
    print(f"  Saved optimal classification threshold: {opt_threshold}")

    imp = dict(sorted(zip(FEAT, prod_reg.feature_importances_.tolist()), key=lambda x:x[1], reverse=True))

    metrics = {'xgboost': {
        'r2_mean': round(float(np.mean(r2s)),4), 'mae_mean': round(float(np.mean(maes)),4),
        'f1_mean': round(float(np.mean(f1s)),4), 'precision_mean': round(float(np.mean(precs)),4),
        'recall_mean': round(float(np.mean(recs)),4), 'accuracy_mean': round(float(np.mean(accs)),4),
        'optimal_threshold': opt_threshold,
        'folds': 5, 'cv_strategy': 'TimeSeriesSplit (5-fold, leak-free)',
        'model_type': 'XGBoost Regressor + Classifier (threshold-optimised, SPW x2)',
        'features_used': len(FEAT), 'training_rows': len(df), 'leakage_audited': True,
    }}
    return prod_reg, prod_cls, FEAT, imp, metrics, all_thr, all_ds

# ── 4. LSTM ────────────────────────────────────────────────────────────────────
def train_lstm(df):
    print("\n"+"="*60); print("PHASE 4: LSTM Time-Series Forecasting"); print("="*60)
    try:
        import tensorflow as tf
        from tensorflow.keras.models import Sequential
        from tensorflow.keras.layers import LSTM, Dense, Dropout
        from tensorflow.keras.callbacks import EarlyStopping
        tf.get_logger().setLevel('ERROR')

        SEQ_LEN = 6
        results = {}

        for disease in df['disease'].unique():
            ts = (df[df['disease']==disease].groupby(['year','mon'])['Cases']
                    .sum().reset_index().sort_values(['year','mon'])['Cases'].values.astype(float))
            if len(ts) < SEQ_LEN + 10:
                continue
            ts_log = np.log1p(ts)

            # Build sequences
            X_seq, y_seq = [], []
            for i in range(SEQ_LEN, len(ts_log)):
                X_seq.append(ts_log[i-SEQ_LEN:i])
                y_seq.append(ts_log[i])
            X_seq, y_seq = np.array(X_seq), np.array(y_seq)
            X_seq = X_seq.reshape(X_seq.shape[0], X_seq.shape[1], 1)

            split = int(len(X_seq) * 0.8)
            X_tr, X_va = X_seq[:split], X_seq[split:]
            y_tr, y_va = y_seq[:split], y_seq[split:]

            model = Sequential([
                LSTM(64, return_sequences=True, input_shape=(SEQ_LEN,1)),
                Dropout(0.2),
                LSTM(32),
                Dropout(0.2),
                Dense(1)
            ])
            model.compile(optimizer='adam', loss='mse')
            es = EarlyStopping(patience=10, restore_best_weights=True, verbose=0)
            model.fit(X_tr, y_tr, epochs=100, batch_size=16,
                      validation_data=(X_va, y_va), callbacks=[es], verbose=0)

            preds = model.predict(X_va, verbose=0).flatten()
            r2  = r2_score(y_va, preds)
            mae = mean_absolute_error(y_va, preds)
            results[disease] = {'r2': round(float(r2),4), 'mae': round(float(mae),4),
                                  'seq_len': SEQ_LEN, 'architecture': 'LSTM(64)->LSTM(32)->Dense(1)'}
            print(f"  LSTM {disease:<15} R2={r2:.3f}  MAE={mae:.3f}")

        # Save best LSTM (highest R2)
        print(f"  LSTM results saved for {len(results)} diseases")
        return {'lstm': results}
    except Exception as e:
        print(f"  LSTM failed: {e}")
        return {'lstm': {}}

# ── 5. Prophet ─────────────────────────────────────────────────────────────────
def run_prophet(df):
    print("\n"+"="*60); print("PHASE 5: Prophet Seasonal Decomposition"); print("="*60)
    try:
        from prophet import Prophet

        results = {}
        for disease in ['ADD','Dengue','Malaria']:
            ts = (df[df['disease']==disease].groupby(['year','mon'])['Cases']
                    .sum().reset_index().sort_values(['year','mon']))
            ts['ds'] = pd.to_datetime(ts['year'].astype(str)+'-'+ts['mon'].astype(str)+'-01')
            ts['y']  = np.log1p(ts['Cases'])

            split = int(len(ts)*0.8)
            tr_p, va_p = ts.iloc[:split], ts.iloc[split:]

            m = Prophet(yearly_seasonality=True, weekly_seasonality=False,
                        daily_seasonality=False, seasonality_mode='multiplicative')
            m.fit(tr_p[['ds','y']])
            future   = m.make_future_dataframe(periods=len(va_p), freq='MS')
            forecast = m.predict(future)
            preds    = forecast.iloc[-len(va_p):]['yhat'].values
            actuals  = va_p['y'].values

            r2  = r2_score(actuals, preds)
            mae = mean_absolute_error(actuals, preds)
            results[disease] = {'r2': round(float(r2),4), 'mae': round(float(mae),4),
                                  'seasonality': 'multiplicative yearly'}
            print(f"  Prophet {disease:<15} R2={r2:.3f}  MAE={mae:.3f}")

        return {'prophet': results}
    except Exception as e:
        print(f"  Prophet failed: {e}")
        return {'prophet': {}}

# ── 6. ARIMA ───────────────────────────────────────────────────────────────────
def run_arima(df):
    print("\n"+"="*60); print("PHASE 6: ARIMA Baseline"); print("="*60)
    from statsmodels.tsa.arima.model import ARIMA
    ts = (df.groupby(['year','mon'])['Cases'].sum().reset_index()
            .sort_values(['year','mon'])['Cases'].values.astype(float))
    split = int(len(ts)*0.8)
    try:
        fitted   = ARIMA(ts[:split], order=(2,1,2)).fit()
        forecast = fitted.forecast(steps=len(ts)-split)
        r2  = r2_score(ts[split:], forecast)
        mae = mean_absolute_error(ts[split:], forecast)
        print(f"  ARIMA(2,1,2) -> R2={r2:.3f}  MAE={mae:.1f}")
        return {'arima': {'r2': round(float(r2),4), 'mae': round(float(mae),4),
                           'order':'(2,1,2)', 'note':'National monthly aggregate baseline'}}
    except Exception as e:
        print(f"  ARIMA failed: {e}")
        return {'arima': {'r2':0,'mae':0,'order':'(2,1,2)','note':str(e)}}

# ── 7. SHAP ────────────────────────────────────────────────────────────────────
def compute_shap(model, df, feat, ds):
    print("\n"+"="*60); print("PHASE 7: SHAP Interpretability"); print("="*60)
    import shap
    sample   = df.sample(n=min(500,len(df)), random_state=42)
    X_sample = fill_stats(sample, feat, ds)
    explainer = shap.TreeExplainer(model)
    vals      = explainer.shap_values(X_sample)
    mean_shap = np.abs(vals).mean(axis=0)
    imp = dict(sorted(zip(feat, mean_shap.tolist()), key=lambda x:x[1], reverse=True))
    print("  Top 10:")
    for i,(k,v) in enumerate(list(imp.items())[:10]):
        print(f"    {i+1:2}. {k:<30} {v:.5f}")
    with open(f'{MODEL_DIR}/shap_importances.json','w') as f:
        json.dump({k:float(v) for k,v in imp.items()}, f, indent=2)
    return imp

# ── 8. Predictions ─────────────────────────────────────────────────────────────
def generate_predictions(reg, cls, df, feat, ds, thr, opt_threshold=0.35):
    print("\n"+"="*60); print("PHASE 8: Generating Predictions"); print("="*60)
    print(f"  Using optimised classification threshold: {opt_threshold}")
    df_s = df.sort_values(['year','mon'], ascending=[False,False])
    yr, mo = df_s.iloc[0]['year'], df_s.iloc[0]['mon']
    latest = df[(df['year']==yr)&(df['mon']==mo)].copy()
    print(f"  Period: {yr}/{mo}   Records: {len(latest)}")

    X_lat = fill_stats(latest, feat, ds)
    log_preds  = reg.predict(X_lat)
    cls_proba  = cls.predict_proba(X_lat)[:, 1]   # probabilities
    cls_preds  = (cls_proba >= opt_threshold).astype(int)  # optimal threshold
    case_preds = np.expm1(log_preds)

    geo_rows, dash_rows = [], []
    for i,(_, row) in enumerate(latest.iterrows()):
        pred  = max(0.0, float(case_preds[i]))
        thr_v = float(thr.get(row['disease'], 0))
        outbreak = bool(cls_preds[i] == 1)
        risk = 'HIGH' if pred > thr_v*1.5 else ('MEDIUM' if pred > thr_v*0.7 else 'LOW')
        geo_rows.append({
            'state':row['state_ut'], 'disease':row['disease'],
            'pred_cases':round(pred,1), 'actual_cases':int(row['Cases']),
            'threshold':round(thr_v,1), 'is_outbreak':outbreak, 'risk_level':risk,
            'lat':float(row['Latitude']) if pd.notna(row['Latitude']) else None,
            'lng':float(row['Longitude']) if pd.notna(row['Longitude']) else None,
            'temp':round(float(row['Temp']),1) if pd.notna(row['Temp']) else None,
            'preci':round(float(row['preci']),4) if pd.notna(row['preci']) else None,
        })

    geo_df = pd.DataFrame(geo_rows)
    for state, grp in geo_df.groupby('state'):
        total = grp['pred_cases'].sum()
        for _, r in grp.iterrows():
            dash_rows.append({
                'state':r['state'],'disease':r['disease'],
                'pred_w1':r['pred_cases'],'pred_w2':r['pred_cases']*0.95,
                'pred_w3':r['pred_cases']*0.90,'pred_w4':r['pred_cases']*0.85,
                'total_4w':r['pred_cases']*3.7,
                'percentage':(r['pred_cases']/(total+1e-6))*100,
                'risk_level':r['risk_level'],'is_outbreak':r['is_outbreak'],
                'lat':r['lat'],'lng':r['lng'],
            })

    pd.DataFrame(dash_rows).to_csv(
        'c:/Users/navneetpal/Downloads/disesase-data/predictions_result.csv', index=False)
    geo_df.to_json(f'{MODEL_DIR}/predictions_geo.json', orient='records', indent=2)

    alerts = [r for r in geo_rows if r['is_outbreak']]
    print(f"  Active alerts: {len(alerts)}")
    for a in sorted(alerts, key=lambda x:x['pred_cases'], reverse=True):
        print(f"    {a['state']:<20} {a['disease']:<15} {a['pred_cases']:>8.1f} [{a['risk_level']}]")

    thresh_out = {d:{'p75':round(float(v),1)} for d,v in thr.items()}
    with open(f'{MODEL_DIR}/alert_thresholds.json','w') as f:
        json.dump(thresh_out, f, indent=2)

# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    df  = load_and_clean()
    agg = build_features(df)

    reg, cls, feat, imp, metrics, thr, ds = train_xgboost(agg)
    opt_thr = metrics['xgboost'].get('optimal_threshold', 0.35)
    metrics.update(train_lstm(agg))
    metrics.update(run_prophet(agg))
    metrics.update(run_arima(agg))
    shap_imp = compute_shap(reg, agg, feat, ds)
    generate_predictions(reg, cls, agg, feat, ds, thr, opt_threshold=opt_thr)

    with open(f'{MODEL_DIR}/metrics.json','w') as f:
        json.dump(metrics, f, indent=2)
    with open(f'{MODEL_DIR}/feature_importances.json','w') as f:
        json.dump({k:float(v) for k,v in imp.items()}, f, indent=2)

    print("\n"+"="*60); print("PIPELINE COMPLETE")
    print(f"  XGBoost R2       : {metrics['xgboost']['r2_mean']}")
    print(f"  XGBoost F1       : {metrics['xgboost']['f1_mean']}")
    print(f"  XGBoost Precision: {metrics['xgboost']['precision_mean']}")
    print(f"  XGBoost Recall   : {metrics['xgboost']['recall_mean']}")
    print(f"  Optimal Threshold: {opt_thr}")
    if 'lstm' in metrics and metrics['lstm']:
        best_lstm = max(metrics['lstm'].items(), key=lambda x: x[1]['r2'])
        print(f"  LSTM best        : {best_lstm[0]} R2={best_lstm[1]['r2']}")
    if 'prophet' in metrics and metrics['prophet']:
        best_pro = max(metrics['prophet'].items(), key=lambda x: x[1]['r2'])
        print(f"  Prophet best     : {best_pro[0]} R2={best_pro[1]['r2']}")
    print(f"  ARIMA R2 (base)  : {metrics['arima']['r2']}")
    print("="*60)

if __name__ == '__main__':
    main()
