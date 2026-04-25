import pandas as pd
import numpy as np

def prepare_climate_data():
    print("Extracting climate features from Final_data.csv...")
    # Using the path confirmed in previous steps
    final_data_path = 'c:/Users/navneetpal/Downloads/disease-prediction/Final_data.csv'
    
    # Load and clean
    df = pd.read_csv(final_data_path)
    
    # Group by State, Year, Month to get average climate per month
    # This acts as a proxy for the environmental conditions of that period
    climate_agg = df.groupby(['state_ut', 'year', 'mon']).agg({
        'preci': 'mean',
        'Temp': 'mean',
        'LAI': 'mean'
    }).reset_index()
    
    # Standardize state names to match our main pipeline
    from data_processor import clean_name, INDIAN_STATES
    climate_agg['state_clean'] = climate_agg['state_ut'].apply(lambda x: clean_name(x, INDIAN_STATES))
    
    # Save for merging
    climate_agg.to_csv('c:/Users/navneetpal/Downloads/disesase-data/data/csv/climate_monthly.csv', index=False)
    print(f"Climate data prepared! {len(climate_agg)} state-month records saved.")

if __name__ == "__main__":
    prepare_climate_data()
