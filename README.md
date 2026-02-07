# Sullivan Bus Data Predictive Analytics

## Overview
This project builds a predictive analytics platform for London bus journey times using Sullivan Buses data from the UK Bus Open Data Service (BODS). It extracts, processes, and models stop-to-stop segments for machine learning and operational insights.

## Features
- Comprehensive XML to CSV extractor for TransXChange files
- Auto-discovers schema and extracts all available fields
- Data quality checks and summary reporting
- PySpark ML pipeline for feature engineering and model training
- Interactive prediction system for journey times

## Workflow
1. **Data Extraction:**  
   - Run `xml_to_csv_extractor_comprehensive.py` on Sullivan XML files  
   - Outputs `bus_data_comprehensive.csv` with all stop-to-stop segments

2. **Data Processing & Modeling:**  
   - Load CSV into PySpark  
   - Engineer features (distance, temporal, route stats)  
   - Train and evaluate regression models (Random Forest, etc.)

3. **Prediction Interface:**  
   - User selects route, direction, time, stops  
   - System predicts journey time and confidence

## Results
- Processed 11,660 segments across multiple routes
- Random Forest achieved RMSE ~1.2 min, R² ~0.82
- 100% completeness on key fields

## How to Run
1. Place Sullivan XML files in `/sullivan/`
2. Run the extractor script:
   ```
   python xml_to_csv_extractor_comprehensive.py /sullivan/ bus_data_comprehensive.csv
   ```
3. Use the CSV for downstream analytics and ML

## Requirements
- Python 3.13
- pandas, xml.etree.ElementTree, csv, pathlib, PySpark

## License
Open data, for academic use only.
