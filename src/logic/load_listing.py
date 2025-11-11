import pandas as pd
import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models")))

from listing import Listing

def load_listings():
    df = pd.read_csv("C:\\Users\\prati\\OneDrive\\Documents\\bagwale\\Farmer-Market-palce\\data\\listings.csv")
    return [Listing(**row) for _, row in df.iterrows()]