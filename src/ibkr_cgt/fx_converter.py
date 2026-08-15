from datetime import datetime
import pandas as pd
import os
import unittest
from io import StringIO

class SingletonMeta(type):
    _instances = {}
    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super(SingletonMeta, cls).__call__(*args, **kwargs)
        return cls._instances[cls]

class FXConverter(metaclass=SingletonMeta):

    def __init__(self, dir_path = '', csv_texts=None):
        if csv_texts is not None:
            self.fx_rates = self.parse_forex_rate_texts(csv_texts)
        else:
            self.fx_rates = self.parse_forex_rates(dir_path)
        self.min_date = self.fx_rates['date'].min()
        self.max_date = self.fx_rates['date'].max()

    @classmethod
    def reset(cls):
        type(cls)._instances.pop(cls, None)

    @classmethod
    def from_csv_texts(cls, csv_texts):
        cls.reset()
        return cls(csv_texts=csv_texts)

    def get(self, date: datetime):
        assert date >= self.min_date, f"Date {date} is before the first date in the FX dataset"
        assert date <= self.max_date, f"Date {date} is after the last date in the FX dataset"
        date = pd.to_datetime(date.date())  # Remove time component
        return self.fx_rates.loc[self.fx_rates['date'] == date, 'rate'].item()

    def parse_forex_rate_data_frames(self, data_frames):
        all_data = pd.concat(data_frames, ignore_index=True)
        all_data['date'] = pd.to_datetime(all_data['date'], format='%d %b %y')

        all_data = all_data.sort_values('date').drop_duplicates(subset=['date'], keep='last')

        # Fill weekends and bank holidays
        # Create a complete date range covering all dates within the period
        full_date_range = pd.date_range(
                start=all_data['date'].min(), end=all_data['date'].max())
        # Reindex the DataFrame to include all dates
        all_data = all_data.set_index('date').reindex(full_date_range)
        # Forward-fill the 'rate' column
        all_data['rate'] = all_data['rate'].ffill()
        # Reset the index if you want 'date' back as a column
        all_data = all_data.rename_axis('date').reset_index()
        return all_data

    def parse_forex_rates(self, dir_path):
        if not os.path.exists(dir_path):
            raise FileNotFoundError(f"FX rates directory '{dir_path}' does not exist in the current working directory. Please ensure that the FX rates data is available.")
        
        files = [f for f in os.listdir(dir_path) if f.endswith('.csv')]
        if not files:
            raise FileNotFoundError(f"No CSV files found in FX rates directory '{dir_path}'.")
            
        data_frames = []

        # Load each file into a DataFrame and store it
        for file in files:
            file_path = os.path.join(dir_path, file)
            df = pd.read_csv(file_path)
            df.columns = ['date', 'rate']
            data_frames.append(df[['date', 'rate']])

        return self.parse_forex_rate_data_frames(data_frames)

    def parse_forex_rate_texts(self, csv_texts):
        data_frames = []
        for text in csv_texts:
            df = pd.read_csv(StringIO(text.lstrip('\ufeff')))
            df.columns = ['date', 'rate']
            data_frames.append(df[['date', 'rate']])
        return self.parse_forex_rate_data_frames(data_frames)

class Test(unittest.TestCase):

    def test_fxconverter(self):
        usd_to_gbp = FXConverter('fx_rates')
        # Min
        self.assertTrue(usd_to_gbp.get(datetime(2023, 4, 6)) == 1.2434)
        self.assertTrue(usd_to_gbp.get(datetime(2022, 4, 6)) == 1.3094)
        self.assertTrue(usd_to_gbp.get(datetime(2021, 4, 6)) == 1.3858)
        # Max
        self.assertTrue(usd_to_gbp.get(datetime(2024, 4, 5)) == 1.2615)
        self.assertTrue(usd_to_gbp.get(datetime(2023, 4, 5)) == 1.2450)
        self.assertTrue(usd_to_gbp.get(datetime(2022, 4, 5)) == 1.3114)
        # Weekends (Sat, Sun) == Fri
        self.assertTrue(usd_to_gbp.get(datetime(2022, 12, 10)) == 1.2295)
        self.assertTrue(usd_to_gbp.get(datetime(2022, 12, 11)) == 1.2295)
        # Holidays
        self.assertTrue(usd_to_gbp.get(datetime(2022, 12, 27)) == 1.2070)
        self.assertTrue(usd_to_gbp.get(datetime(2022, 12, 26)) == 1.2070)
        self.assertTrue(usd_to_gbp.get(datetime(2022, 12, 25)) == 1.2070)
        self.assertTrue(usd_to_gbp.get(datetime(2022, 12, 24)) == 1.2070)
        self.assertTrue(usd_to_gbp.get(datetime(2022, 12, 23)) == 1.2070)
        # Date with time
        self.assertTrue(usd_to_gbp.get(datetime(2023, 3, 7, 10, 10, 10)) == 1.1872)
