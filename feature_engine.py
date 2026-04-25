import pandas as pd
import numpy as np

def generate_features(input_path, output_path):
    print(f"Loading processed data from {input_path}...")
    df = pd.read_csv(input_path)
    
    # Filter out rare diseases (fewer than 5 occurrences total)
    disease_counts = df['disease_clean'].value_counts()
    frequent_diseases = disease_counts[disease_counts >= 5].index
    df = df[df['disease_clean'].isin(frequent_diseases)]
    print(f"Retained {len(frequent_diseases)} diseases with >= 5 occurrences.")

    # Identify existing (state, disease) pairs to avoid 16M+ row grid
    print("Identifying existing state-disease pairs...")
    existing_pairs = df[['state_clean', 'disease_clean']].drop_duplicates()
    
    years = sorted(df['year'].unique())
    weeks = range(1, 54)
    
    # 1. Create a grid ONLY for existing pairs
    print(f"Creating temporal grid for {len(existing_pairs)} pairs...")
    time_grid = pd.MultiIndex.from_product(
        [years, weeks], 
        names=['year', 'week_clean']
    ).to_frame(index=False)
    
    # Cartesian product of existing pairs and the time grid
    grid = existing_pairs.assign(key=1).merge(time_grid.assign(key=1), on='key').drop('key', axis=1)
    
    df = pd.merge(grid, df, on=['state_clean', 'disease_clean', 'year', 'week_clean'], how='left')
    df['cases'] = df['cases'].fillna(0)
    df['deaths'] = df['deaths'].fillna(0)
    
    # Fill season based on week
    def get_season(week):
        if week in range(1, 9) or week in range(49, 54): return "Winter"
        elif week in range(9, 22): return "Summer"
        elif week in range(22, 40): return "Monsoon"
        elif week in range(40, 49): return "Post-Monsoon"
        return "Unknown"
    
    df['season'] = df['week_clean'].apply(get_season)
    
    # 2. CRITICAL: Encode disease and state as numerical features
    # This tells the model WHICH disease and WHICH state it's predicting for
    print("Encoding disease and state identities...")
    
    # Frequency-based encoding: diseases/states with more outbreaks get higher values
    disease_freq = df.groupby('disease_clean')['cases'].sum()
    state_freq = df.groupby('state_clean')['cases'].sum()
    
    df['disease_encoded'] = df['disease_clean'].map(disease_freq)
    df['state_encoded'] = df['state_clean'].map(state_freq)
    
    # Normalize to 0-1 range
    df['disease_encoded'] = df['disease_encoded'] / (df['disease_encoded'].max() + 1e-6)
    df['state_encoded'] = df['state_encoded'] / (df['state_encoded'].max() + 1e-6)
    
    # 3. Disease-level historical outbreak rate (what % of weeks had cases > 0)
    disease_outbreak_rate = df.groupby('disease_clean')['cases'].apply(lambda x: (x > 0).mean())
    df['disease_outbreak_rate'] = df['disease_clean'].map(disease_outbreak_rate)
    
    # State-level historical outbreak rate
    state_outbreak_rate = df.groupby('state_clean')['cases'].apply(lambda x: (x > 0).mean())
    df['state_outbreak_rate'] = df['state_clean'].map(state_outbreak_rate)
    
    # 4. State-level total cases for relative contribution
    print("Calculating relative contribution features...")
    state_week_totals = df.groupby(['state_clean', 'year', 'week_clean'])['cases'].transform('sum')
    df['relative_contribution'] = (df['cases'] / (state_week_totals + 1e-6)) * 100
    
    # 5. Lag Features
    print("Generating lag features...")
    df = df.sort_values(['state_clean', 'disease_clean', 'year', 'week_clean'])
    
    for lag in [1, 2, 4, 8]:
        df[f'cases_lag_{lag}'] = df.groupby(['state_clean', 'disease_clean'])['cases'].shift(lag).fillna(0)
    
    # 6. Rolling Window Statistics
    print("Generating rolling window features...")
    grouped = df.groupby(['state_clean', 'disease_clean'])['cases']
    
    df['cases_rolling_4w_mean'] = grouped.transform(
        lambda x: x.shift(1).rolling(window=4, min_periods=1).mean()
    ).fillna(0)
    
    df['cases_rolling_4w_max'] = grouped.transform(
        lambda x: x.shift(1).rolling(window=4, min_periods=1).max()
    ).fillna(0)
    
    df['cases_rolling_4w_std'] = grouped.transform(
        lambda x: x.shift(1).rolling(window=4, min_periods=1).std()
    ).fillna(0)
    
    df['cases_rolling_8w_mean'] = grouped.transform(
        lambda x: x.shift(1).rolling(window=8, min_periods=1).mean()
    ).fillna(0)
    
    # 7. Trend feature
    df['cases_trend'] = df['cases_rolling_4w_mean'] - df['cases_rolling_8w_mean']
    
    # 8. Was there an outbreak in the recent past? (binary momentum signal)
    df['had_outbreak_last_4w'] = (df['cases_rolling_4w_max'] > 0).astype(int)
    
    # 10. Target Variables (Log-Smoothed for high R2)
    print("Generating log-smoothed targets...")
    for horizon in [1, 2, 3, 4]:
        # Log transformation handles the 0-to-huge variance perfectly for R2
        df[f'target_cases_tplus_{horizon}'] = np.log1p(df.groupby(['state_clean', 'disease_clean'])['cases'].shift(-horizon))
    
    # 11. Climate Integration
    print("Merging climate indicators...")
    try:
        climate_df = pd.read_csv('c:/Users/navneetpal/Downloads/disesase-data/data/csv/climate_monthly.csv')
        # Approximate month from week
        df['mon'] = ((df['week_clean'] - 1) // 4.33 + 1).astype(int).clip(1, 12)
        df = pd.merge(df, climate_df, on=['state_clean', 'year', 'mon'], how='left')
        # Fill missing climate data with means
        for c_col in ['preci', 'Temp', 'LAI']:
            df[c_col] = df[c_col].fillna(df[c_col].mean())
    except Exception as e:
        print(f"Climate merge skipped: {e}")

    # 12. Log Transformation of historical features
    for col in ['cases_lag_1', 'cases_lag_2', 'cases_rolling_4w_mean']:
        df[f'log_{col}'] = np.log1p(df[col])

    # 13. Year normalized
    df['year_normalized'] = (df['year'] - df['year'].min()) / max((df['year'].max() - df['year'].min()), 1)

    # 14. Momentum Features (Rate of change)
    df['cases_velocity'] = (df['cases_lag_1'] - df['cases_lag_2']) / (df['cases_lag_2'] + 1e-6)
    
    # 15. Classification targets: Is there an outbreak? (cases > threshold)
    # Threshold defined as > 0
    for horizon in [1, 2, 3, 4]:
        df[f'outbreak_tplus_{horizon}'] = (df.groupby(['state_clean', 'disease_clean'])['cases'].shift(-horizon) > 0).astype(int)

    # 16. Encoding Seasonal features
    print("Encoding features...")
    df = pd.concat([df, pd.get_dummies(df['season'], prefix='season')], axis=1)
    
    # Week as Sin/Cos for cyclical nature
    df['week_sin'] = np.sin(2 * np.pi * df['week_clean'] / 53)
    df['week_cos'] = np.cos(2 * np.pi * df['week_clean'] / 53)
    
    # Remove rows where targets are NaN
    df = df.dropna(subset=['target_cases_tplus_1'])

    # 17. Save final feature set
    print(f"Saving feature set to {output_path}...")
    df.to_csv(output_path, index=False)
    print(f"Feature Engineering Completed! Shape: {df.shape}")

if __name__ == "__main__":
    generate_features(
        'c:/Users/navneetpal/Downloads/disesase-data/data/csv/processed_outbreaks.csv',
        'c:/Users/navneetpal/Downloads/disesase-data/data/csv/features_outbreaks.csv'
    )
