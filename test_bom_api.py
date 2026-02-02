#!/usr/bin/env python3
"""
Quick test of EVE Cookbook API to debug response format
"""

import requests
import json

# Disable SSL warnings
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

session = requests.Session()
session.verify = False

# Test with a blueprint type ID
blueprint_type_id = 27015  # Civilian Data Analyzer Blueprint

url = "https://evecookbook.com/api/buildCost"
params = {
    "blueprintTypeId": blueprint_type_id,
    "quantity": 1,
    "system": "Jita",
    "priceMode": "buy",
}

print(f"Testing EVE Cookbook API...")
print(f"URL: {url}")
print(f"Params: {params}")
print("")

try:
    response = session.get(url, params=params, timeout=30)
    response.raise_for_status()
    data = response.json()
    
    print("Response Status:", response.status_code)
    print("Response Headers:", dict(response.headers))
    print("")
    print("Response Body (Pretty Printed):")
    print(json.dumps(data, indent=2))
    
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
