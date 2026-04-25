import pandas as pd
import numpy as np
import re
from datetime import datetime

# Standard Indian States/UTs List for cleaning
INDIAN_STATES = [
    'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 
    'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand', 
    'Karnataka', 'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 
    'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha', 'Punjab', 
    'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura', 
    'Uttar Pradesh', 'Uttarakhand', 'West Bengal', 
    'Andaman and Nicobar Islands', 'Chandigarh', 
    'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 
    'Jammu and Kashmir', 'Ladakh', 'Lakshadweep', 'Puducherry'
]

def clean_name(name, standard_list):
    if not isinstance(name, str):
        return "Unknown"
    
    # Remove fragments of long sentences/notes
    if len(name) > 50:
        return "Unknown"
    
    # Basic normalization
    name = name.replace('\n', ' ').strip().title()
    name = re.sub(r'\s+', ' ', name)
    
    # Direct match check
    for std in standard_list:
        if std in name or name in std:
            return std
            
    # Handle known aliases
    aliases = {
        'Orissa': 'Odisha',
        'Andhra': 'Andhra Pradesh',
        'Tami Nadu': 'Tamil Nadu',
        'Tamilnadu': 'Tamil Nadu',
        'Kerela': 'Kerala',
        'Maahrashtra': 'Maharashtra',
        'Maharastra': 'Maharashtra',
        'Karnatak': 'Karnataka',
        'Chhatisgarh': 'Chhattisgarh',
        'Chattisgarh': 'Chhattisgarh',
        'Pondicherry': 'Puducherry'
    }
    return aliases.get(name, name)

def clean_disease(disease):
    if not isinstance(disease, str):
        return "Unknown"
    
    # Remove prefixes like "i.", "xv.", "xvi.", "ii", "iii" etc.
    disease = re.sub(r'^[a-zivx]+\.\s?', '', disease, flags=re.IGNORECASE)
    disease = re.sub(r'^[0-9]+\.\s?', '', disease)
    
    # Clean newlines and extra spaces
    disease = disease.replace('\n', ' ').strip()
    disease = re.sub(r'\s+', ' ', disease)
    
    # Normalize common diseases
    mapping = {
        'Acute Diarrhoeal Disease': 'ADD',
        'Acute Diarrheal Disease': 'ADD',
        'Acute Gastroenteritis': 'ADD',
        'Acute Diarrhoeal Disorder': 'ADD',
        'Food Poisoning': 'Food Poisoning',
        'Viral Hepatitis A': 'Hepatitis',
        'Viral Hepatitis E': 'Hepatitis',
        'Viral Hepatitis A & E': 'Hepatitis',
        'Suspected Measles': 'Measles',
        'Measles?': 'Measles',
        'Dengue / DHF': 'Dengue',
        'Dengue Fever': 'Dengue'
    }
    
    for key, val in mapping.items():
        if key.lower() in disease.lower():
            return val
            
    return disease.capitalize()

def get_season(week):
    # Standard India Season to Week Mapping
    if week in range(1, 9) or week in range(49, 54):
        return "Winter"
    elif week in range(9, 22):
        return "Summer"
    elif week in range(22, 40):
        return "Monsoon"
    elif week in range(40, 49):
        return "Post-Monsoon"
    return "Unknown"

def process_data(input_path, output_path):
    print(f"Loading data from {input_path}...")
    df = pd.read_csv(input_path)
    
    # 1. Clean States
    print("Cleaning state names...")
    df['state_clean'] = df['state'].apply(lambda x: clean_name(x, INDIAN_STATES))
    
    # 2. Clean Diseases
    print("Cleaning disease names...")
    df['disease_clean'] = df['disease'].apply(clean_disease)
    
    # Filter out "Unknown" or noisy records
    df = df[df['state_clean'].isin(INDIAN_STATES)]
    df = df[df['disease_clean'] != "Unknown"]
    
    # 3. Handle Cases and Deaths
    df['cases'] = pd.to_numeric(df['cases'], errors='coerce').fillna(0).astype(int)
    df['deaths'] = pd.to_numeric(df['deaths'], errors='coerce').fillna(0).astype(int)
    
    # 4. Handle Temporal Data
    print("Processing weeks and seasons...")
    df['year'] = pd.to_numeric(df['year'], errors='coerce').fillna(2015).astype(int)
    df['week_clean'] = pd.to_numeric(df['week'], errors='coerce').fillna(1).astype(int)
    
    # Handle week values > 53 which seem to be artifacts in the data
    # (Checking the data distribution, these are rare and likely errors)
    df = df[df['week_clean'] <= 53]
    
    # Map seasons strictly by week to avoid duplicates
    df['season'] = df['week_clean'].apply(get_season)
    
    # Aggregate by State, Disease, Year, Week
    print("Aggregating data...")
    agg_df = df.groupby(['state_clean', 'disease_clean', 'year', 'week_clean', 'season']).agg({
        'cases': 'sum',
        'deaths': 'sum'
    }).reset_index()
    
    # Sort for time-series consistency
    agg_df = agg_df.sort_values(['state_clean', 'disease_clean', 'year', 'week_clean'])
    
    print(f"Saving processed data to {output_path}...")
    agg_df.to_csv(output_path, index=False)
    print("Done!")

if __name__ == "__main__":
    process_data(
        'c:/Users/navneetpal/Downloads/disesase-data/data/csv/idsp_outbreaks_complete.csv',
        'c:/Users/navneetpal/Downloads/disesase-data/data/csv/processed_outbreaks.csv'
    )
