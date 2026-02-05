import requests
from bs4 import BeautifulSoup
import sqlite3
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import pandas as pd
import time
import os
import logging
import random

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class WeatherScraper:
    def __init__(self, db_name: str = "weather_data.db"):
        self.db_name = db_name
        self.conn = None
        self.cursor = None
        self._init_database()

        # OpenWeatherMap API key
        self.api_key = "707567ca02b82280e924b5a8d147f0d6"
        if not self.api_key or self.api_key == "your_api_key_here":
            raise ValueError("Please provide a valid OpenWeatherMap API key")

        # Historical weather API (Open-Meteo) for past data
        self.historical_api_url = "https://archive-api.open-meteo.com/v1/archive"

        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        # Predefined list of 20 diverse locations worldwide
        self.all_locations = [
            {"name": "Tokyo", "country": "Japan", "lat": 35.6762, "lon": 139.6503},
            {"name": "New York", "country": "USA", "lat": 40.7128, "lon": -74.0060},
            {"name": "London", "country": "UK", "lat": 51.5074, "lon": -0.1278},
            {"name": "Sydney", "country": "Australia", "lat": -33.8688, "lon": 151.2093},
            {"name": "Mumbai", "country": "India", "lat": 19.0760, "lon": 72.8777},
            {"name": "Cairo", "country": "Egypt", "lat": 30.0444, "lon": 31.2357},
            {"name": "Rio de Janeiro", "country": "Brazil", "lat": -22.9068, "lon": -43.1729},
            {"name": "Moscow", "country": "Russia", "lat": 55.7558, "lon": 37.6173},
            {"name": "Cape Town", "country": "South Africa", "lat": -33.9249, "lon": 18.4241},
            {"name": "Beijing", "country": "China", "lat": 39.9042, "lon": 116.4074},
            {"name": "Mexico City", "country": "Mexico", "lat": 19.4326, "lon": -99.1332},
            {"name": "Paris", "country": "France", "lat": 48.8566, "lon": 2.3522},
            {"name": "Singapore", "country": "Singapore", "lat": 1.3521, "lon": 103.8198},
            {"name": "Dubai", "country": "UAE", "lat": 25.2048, "lon": 55.2708},
            {"name": "Toronto", "country": "Canada", "lat": 43.6532, "lon": -79.3832},
            {"name": "Berlin", "country": "Germany", "lat": 52.5200, "lon": 13.4050},
            {"name": "Bangkok", "country": "Thailand", "lat": 13.7563, "lon": 100.5018},
            {"name": "Istanbul", "country": "Turkey", "lat": 41.0082, "lon": 28.9784},
            {"name": "Nairobi", "country": "Kenya", "lat": -1.2864, "lon": 36.8172},
            {"name": "Buenos Aires", "country": "Argentina", "lat": -34.6037, "lon": -58.3816}
        ]

    def _init_database(self):
        try:
            self.conn = sqlite3.connect(self.db_name)
            self.cursor = self.conn.cursor()

            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS weather_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    location TEXT NOT NULL,
                    date DATE NOT NULL,
                    temperature_c REAL,
                    temperature_f REAL,
                    humidity INTEGER,
                    feels_like_c REAL,
                    feels_like_f REAL,
                    pressure INTEGER,
                    wind_speed REAL,
                    wind_direction TEXT,
                    condition TEXT,
                    forecast TEXT,
                    sunrise TEXT,
                    sunset TEXT,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(location, date)
                )
            ''')

            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS locations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    country TEXT,
                    latitude REAL,
                    longitude REAL
                )
            ''')

            self.conn.commit()
            logger.info(f"Database initialized: {self.db_name}")

        except sqlite3.Error as e:
            logger.error(f"Database initialization error: {e}")
            raise

    def populate_all_locations(self):
        """Add all 20 predefined locations to the database"""
        try:
            for loc in self.all_locations:
                self.cursor.execute('''
                    INSERT OR IGNORE INTO locations (name, country, latitude, longitude)
                    VALUES (?, ?, ?, ?)
                ''', (loc["name"], loc["country"], loc["lat"], loc["lon"]))

            self.conn.commit()
            logger.info(f"Added {len(self.all_locations)} predefined locations to database")

            self.cursor.execute("SELECT COUNT(*) FROM locations")
            count = self.cursor.fetchone()[0]
            print(f"\nTotal locations in database: {count}")

        except sqlite3.Error as e:
            logger.error(f"Error populating locations: {e}")

    def get_random_locations(self, count: int = 5):
        """Randomly select N locations from the predefined list"""
        if count > len(self.all_locations):
            count = len(self.all_locations)

        selected = random.sample(self.all_locations, count)
        return [loc["name"] for loc in selected]

    def get_weather_from_openweather(self, location: str, country: str = None):
        """Get current weather data from OpenWeatherMap API"""
        try:
            # Find location details
            loc_details = next((loc for loc in self.all_locations if loc["name"] == location), None)

            if loc_details and country:
                query = f"{location},{country}"
            elif loc_details:
                query = f"{location},{loc_details['country']}"
            else:
                query = location

            current_url = "http://api.openweathermap.org/data/2.5/weather"
            params = {
                'q': query,
                'appid': self.api_key,
                'units': 'metric'
            }

            response = requests.get(current_url, params=params, timeout=15)

            if response.status_code == 200:
                data = response.json()

                # Convert wind degrees to direction
                wind_deg = data['wind'].get('deg')
                wind_direction = self._degrees_to_direction(wind_deg) if wind_deg else "Unknown"

                weather_data = {
                    'temperature_c': round(data['main']['temp'], 1),
                    'temperature_f': round(data['main']['temp'] * 9 / 5 + 32, 1),
                    'humidity': data['main']['humidity'],
                    'feels_like_c': round(data['main']['feels_like'], 1),
                    'feels_like_f': round(data['main']['feels_like'] * 9 / 5 + 32, 1),
                    'pressure': data['main']['pressure'],
                    'wind_speed': round(data['wind']['speed'], 1),
                    'wind_direction': wind_direction,
                    'condition': data['weather'][0]['description'].title(),
                    'forecast': data['weather'][0]['main'],
                    'sunrise': datetime.fromtimestamp(data['sys']['sunrise']).strftime('%H:%M'),
                    'sunset': datetime.fromtimestamp(data['sys']['sunset']).strftime('%H:%M'),
                    'location': location,
                    'date': datetime.now().strftime('%Y-%m-%d')
                }

                logger.info(f"Successfully fetched real data from OpenWeatherMap for {location}")
                return weather_data

            elif response.status_code == 401:
                logger.error("Invalid API key. Please check your OpenWeatherMap API key.")
                return None
            elif response.status_code == 404:
                logger.error(f"Location not found: {location}")
                return None
            elif response.status_code == 429:
                logger.error("API rate limit exceeded. Please wait before making more requests.")
                return None
            else:
                logger.warning(f"OpenWeatherMap API error {response.status_code}: {response.text[:100]}")
                return None

        except requests.exceptions.Timeout:
            logger.error(f"Request timeout for {location}")
            return None
        except requests.exceptions.ConnectionError:
            logger.error(f"Connection error for {location}")
            return None
        except Exception as e:
            logger.error(f"Error fetching from OpenWeatherMap for {location}: {e}")
            return None

    def get_historical_weather_data(self, location: str, days_back: int = 30):
        """Get historical weather data from Open-Meteo API"""
        try:
            # Find location coordinates
            loc_details = next((loc for loc in self.all_locations if loc["name"] == location), None)
            if not loc_details:
                logger.error(f"Location details not found for {location}")
                return pd.DataFrame()

            # Calculate date range
            end_date = datetime.now().strftime('%Y-%m-%d')
            start_date = (datetime.now() - timedelta(days=days_back)).strftime('%Y-%m-%d')

            # Open-Meteo API parameters
            params = {
                'latitude': loc_details['lat'],
                'longitude': loc_details['lon'],
                'start_date': start_date,
                'end_date': end_date,
                'daily': 'temperature_2m_mean,relative_humidity_2m_mean,pressure_msl_mean,wind_speed_10m_mean,wind_direction_10m_dominant',
                'timezone': 'auto'
            }

            response = requests.get(self.historical_api_url, params=params, timeout=15)

            if response.status_code == 200:
                data = response.json()

                if 'daily' in data and data['daily']['time']:
                    # Create DataFrame from historical data
                    historical_df = pd.DataFrame({
                        'date': data['daily']['time'],
                        'temperature_c': data['daily']['temperature_2m_mean'],
                        'humidity': data['daily']['relative_humidity_2m_mean'],
                        'pressure': data['daily']['pressure_msl_mean'],
                        'wind_speed': data['daily']['wind_speed_10m_mean'],
                        'wind_direction': data['daily']['wind_direction_10m_dominant']
                    })

                    # Convert temperature to Fahrenheit
                    historical_df['temperature_f'] = historical_df['temperature_c'] * 9 / 5 + 32

                    # Add location column
                    historical_df['location'] = location

                    # Convert wind direction to cardinal
                    historical_df['wind_direction_cardinal'] = historical_df['wind_direction'].apply(
                        lambda x: self._degrees_to_direction(x) if pd.notnull(x) else "Unknown"
                    )

                    logger.info(f"Successfully fetched {len(historical_df)} days of historical data for {location}")
                    return historical_df
                else:
                    logger.warning(f"No historical data available for {location}")
                    return pd.DataFrame()

            else:
                logger.warning(f"Historical API error for {location}: {response.status_code}")
                return pd.DataFrame()

        except Exception as e:
            logger.error(f"Error fetching historical data for {location}: {e}")
            return pd.DataFrame()

    def _degrees_to_direction(self, degrees: float) -> str:
        """Convert wind degrees to cardinal direction"""
        if degrees is None:
            return "Unknown"

        directions = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE',
                      'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']
        index = round(degrees / (360. / len(directions))) % len(directions)
        return directions[index]

    def save_weather_data(self, weather_data):
        """Save weather data to database"""
        try:
            self.cursor.execute('''
                INSERT OR REPLACE INTO weather_data 
                (location, date, temperature_c, temperature_f, humidity, 
                 feels_like_c, feels_like_f, pressure, wind_speed, wind_direction,
                 condition, forecast, sunrise, sunset)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                weather_data['location'],
                weather_data['date'],
                weather_data.get('temperature_c'),
                weather_data.get('temperature_f'),
                weather_data.get('humidity'),
                weather_data.get('feels_like_c'),
                weather_data.get('feels_like_f'),
                weather_data.get('pressure'),
                weather_data.get('wind_speed'),
                weather_data.get('wind_direction'),
                weather_data.get('condition'),
                weather_data.get('forecast'),
                weather_data.get('sunrise'),
                weather_data.get('sunset')
            ))

            self.conn.commit()
            logger.info(f"Weather data saved for {weather_data['location']} on {weather_data['date']}")

        except sqlite3.Error as e:
            logger.error(f"Error saving weather data: {e}")

    def save_historical_data(self, historical_df):
        """Save historical weather data to database"""
        try:
            for _, row in historical_df.iterrows():
                self.cursor.execute('''
                    INSERT OR REPLACE INTO weather_data 
                    (location, date, temperature_c, temperature_f, humidity, 
                     pressure, wind_speed, wind_direction, condition, forecast)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    row['location'],
                    row['date'],
                    row.get('temperature_c'),
                    row.get('temperature_f'),
                    row.get('humidity'),
                    row.get('pressure'),
                    row.get('wind_speed'),
                    row.get('wind_direction_cardinal'),
                    'Historical Data',  # Placeholder for condition
                    'Historical'  # Placeholder for forecast
                ))

            self.conn.commit()
            logger.info(f"Saved {len(historical_df)} historical records to database")

        except sqlite3.Error as e:
            logger.error(f"Error saving historical data: {e}")

    def get_stored_historical_data(self, location: str, days_back: int = 30):
        """Get historical data from database"""
        try:
            query = '''
                SELECT date, temperature_c, temperature_f, humidity, 
                       condition, forecast, pressure, wind_speed
                FROM weather_data 
                WHERE location = ? 
                AND date >= date('now', ?)
                ORDER BY date
            '''

            self.cursor.execute(query, (location, f'-{days_back} days'))
            rows = self.cursor.fetchall()

            if rows:
                df = pd.DataFrame(rows, columns=[
                    'date', 'temperature_c', 'temperature_f', 'humidity',
                    'condition', 'forecast', 'pressure', 'wind_speed'
                ])
                df['date'] = pd.to_datetime(df['date'])
                return df
            else:
                logger.warning(f"No historical data found in database for {location}")
                return pd.DataFrame()

        except sqlite3.Error as e:
            logger.error(f"Error fetching historical data from database: {e}")
            return pd.DataFrame()

    def plot_temperature_trend(self, location: str, days_back: int = 30):
        """Plot temperature and other trends from real data"""
        df = self.get_stored_historical_data(location, days_back)

        if df.empty:
            logger.warning(f"No real data to plot for {location}")
            # Try to fetch fresh historical data
            historical_df = self.get_historical_weather_data(location, days_back)
            if not historical_df.empty:
                self.save_historical_data(historical_df)
                df = historical_df
            else:
                logger.error(f"Could not fetch any real data for {location}")
                return

        plt.figure(figsize=(12, 6))

        plt.subplot(2, 2, 1)
        plt.plot(df['date'], df['temperature_c'], 'b-', label='Temperature (C)', linewidth=2)
        if 'temperature_f' in df.columns:
            plt.plot(df['date'], df['temperature_f'], 'r-', alpha=0.5, label='Temperature (F)')
        plt.xlabel('Date')
        plt.ylabel('Temperature')
        plt.title(f'Real Temperature Trend - {location}')
        plt.legend()
        plt.grid(True, alpha=0.3)
        plt.xticks(rotation=45)

        plt.subplot(2, 2, 2)
        if 'humidity' in df.columns and not df['humidity'].isnull().all():
            plt.bar(df['date'], df['humidity'], color='green', alpha=0.7, width=0.8)
            plt.xlabel('Date')
            plt.ylabel('Humidity (%)')
            plt.title(f'Real Humidity Trend - {location}')
            plt.grid(True, alpha=0.3)
            plt.xticks(rotation=45)

        plt.subplot(2, 2, 3)
        if 'pressure' in df.columns and not df['pressure'].isnull().all():
            plt.plot(df['date'], df['pressure'], 'm-', linewidth=2, color='purple')
            plt.xlabel('Date')
            plt.ylabel('Pressure (hPa)')
            plt.title(f'Real Pressure Trend - {location}')
            plt.grid(True, alpha=0.3)
            plt.xticks(rotation=45)

        plt.subplot(2, 2, 4)
        if 'wind_speed' in df.columns and not df['wind_speed'].isnull().all():
            plt.scatter(df['date'], df['wind_speed'], c='orange', s=50, alpha=0.7)
            plt.plot(df['date'], df['wind_speed'], color='orange', alpha=0.5)
            plt.xlabel('Date')
            plt.ylabel('Wind Speed (m/s)')
            plt.title(f'Real Wind Speed Trend - {location}')
            plt.grid(True, alpha=0.3)
            plt.xticks(rotation=45)

        plt.tight_layout()
        filename = f'real_weather_trend_{location.replace(" ", "_")}.png'
        plt.savefig(filename, dpi=300, bbox_inches='tight')
        plt.show()

        logger.info(f"Real data plot saved as '{filename}'")

    def plot_comparison(self, locations, metric: str = 'temperature_c', days_back: int = 14):
        """Compare real weather data across locations"""
        plt.figure(figsize=(10, 6))

        all_data_valid = False

        for location in locations:
            df = self.get_stored_historical_data(location, days_back)
            if df.empty:
                # Try to fetch fresh data
                historical_df = self.get_historical_weather_data(location, days_back)
                if not historical_df.empty:
                    self.save_historical_data(historical_df)
                    df = historical_df

            if not df.empty and metric in df.columns:
                plt.plot(df['date'], df[metric], marker='o', label=location, linewidth=2)
                all_data_valid = True

        if not all_data_valid:
            logger.error(f"No real {metric} data available for comparison")
            plt.close()
            return

        metric_names = {
            'temperature_c': 'Temperature (C)',
            'temperature_f': 'Temperature (F)',
            'humidity': 'Humidity (%)',
            'pressure': 'Pressure (hPa)',
            'wind_speed': 'Wind Speed (m/s)'
        }

        plt.xlabel('Date')
        plt.ylabel(metric_names.get(metric, metric))
        plt.title(f'Real Weather Comparison: {metric_names.get(metric, metric)}')
        plt.legend()
        plt.grid(True, alpha=0.3)
        plt.xticks(rotation=45)
        plt.tight_layout()

        filename = f'real_comparison_{metric}_{"_".join(loc.replace(" ", "_") for loc in locations)}.png'
        plt.savefig(filename, dpi=300, bbox_inches='tight')
        plt.show()

        logger.info(f"Real comparison plot saved as '{filename}'")

    def generate_daily_report(self, location: str):
        """Generate daily weather report from real data"""
        today = datetime.now().strftime('%Y-%m-%d')

        try:
            self.cursor.execute('''
                SELECT * FROM weather_data 
                WHERE location = ? AND date = ?
                ORDER BY last_updated DESC
                LIMIT 1
            ''', (location, today))

            row = self.cursor.fetchone()

            if row:
                columns = [desc[0] for desc in self.cursor.description]
                data = dict(zip(columns, row))

                report = f"""
                REAL WEATHER REPORT for {location} - {today}
                Current Conditions: {data.get('condition', 'N/A')}
                Temperature: {data.get('temperature_c', 'N/A')}°C ({data.get('temperature_f', 'N/A')}°F)
                Feels Like: {data.get('feels_like_c', 'N/A')}°C ({data.get('feels_like_f', 'N/A')}°F)
                Humidity: {data.get('humidity', 'N/A')}%
                Pressure: {data.get('pressure', 'N/A')} hPa
                Wind: {data.get('wind_speed', 'N/A')} m/s from {data.get('wind_direction', 'N/A')}
                Sunrise: {data.get('sunrise', 'N/A')}
                Sunset: {data.get('sunset', 'N/A')}
                Forecast: {data.get('forecast', 'N/A')}
                Last Updated: {data.get('last_updated', 'N/A')}
               
                """
                print(report)
                return report
            else:
                logger.warning(f"No real data found for {location} on {today}")
                return None

        except sqlite3.Error as e:
            logger.error(f"Error generating report: {e}")
            return None

    def fetch_and_store_real_weather(self, location: str):
        """Fetch and store ONLY real weather data"""
        weather_data = self.get_weather_from_openweather(location)

        if weather_data:
            self.save_weather_data(weather_data)
            logger.info(f"Successfully stored REAL data for {location}")
            return weather_data
        else:
            logger.error(f"Failed to fetch REAL weather data for {location}")
            return None

    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()
            logger.info("Database connection closed")


def main():
    print("=" * 70)
    print("REAL WEATHER DATA SCRAPER - NO SIMULATED DATA")
    print("=" * 70)

    # Initialize scraper
    scraper = WeatherScraper("real_weather_data.db")

    # Populate all 20 predefined locations
    scraper.populate_all_locations()

    print("\nSelect scraping mode:")
    print("1. Random selection (3-5 locations)")
    print("2. Major cities only")
    print("3. All 20 locations (takes longer)")

    choice = input("\nEnter choice (1-3): ").strip()

    if choice == "1":
        # Random selection
        count = random.randint(3, 5)
        locations_to_scrape = scraper.get_random_locations(count)
        print(f"\nRandomly selected {count} locations: {', '.join(locations_to_scrape)}")

    elif choice == "2":
        # Major global cities
        major_cities = ["Tokyo", "New York", "London", "Paris", "Beijing"]
        locations_to_scrape = major_cities
        print(f"\nSelected major cities: {', '.join(locations_to_scrape)}")

    elif choice == "3":
        # All locations
        locations_to_scrape = [loc["name"] for loc in scraper.all_locations]
        print(f"\nScraping all {len(locations_to_scrape)} locations (this will take time)")

    else:
        print("Invalid choice. Using random selection.")
        locations_to_scrape = scraper.get_random_locations(4)

    print("\n" + "=" * 50)
    print("FETCHING REAL WEATHER DATA...")
    print("=" * 50)

    successful_fetches = 0
    weather_results = []

    for location in locations_to_scrape:
        print(f"\nFetching REAL data for {location}...")

        # Get location details for display
        loc_details = next((loc for loc in scraper.all_locations if loc["name"] == location), None)
        country = loc_details["country"] if loc_details else "Unknown"

        # Fetch current weather
        weather_data = scraper.fetch_and_store_real_weather(location)

        if weather_data:
            print(f"   ✓ Success: {country}")
            print(f"   Temperature: {weather_data['temperature_c']}°C")
            print(f"   Humidity: {weather_data['humidity']}%")
            print(f"   Condition: {weather_data['condition']}")
            print(f"   Wind: {weather_data['wind_speed']} m/s {weather_data['wind_direction']}")

            weather_results.append({
                'location': location,
                'country': country,
                'temp_c': weather_data['temperature_c'],
                'condition': weather_data['condition'],
                'humidity': weather_data['humidity']
            })
            successful_fetches += 1
        else:
            print(f"   ✗ Failed to fetch data for {location}")

        # Be respectful of API rate limits
        if len(locations_to_scrape) > 5:
            time.sleep(2)  # Longer pause for large batches
        else:
            time.sleep(1)  # Shorter pause for small batches

    print("\n" + "=" * 50)
    print(f"DATA FETCH COMPLETE: {successful_fetches}/{len(locations_to_scrape)} successful")
    print("=" * 50)

    if successful_fetches == 0:
        print("\nERROR: Could not fetch any real weather data.")
        print("Please check:")
        print("1. Your internet connection")
        print("2. OpenWeatherMap API key validity")
        print("3. API rate limits")
        scraper.close()
        return

    # Generate report for first successful location
    if weather_results:
        print("\n" + "=" * 60)
        first_location = weather_results[0]['location']
        scraper.generate_daily_report(first_location)

    # Fetch historical data for a subset of locations
    print("\n" + "=" * 50)
    print("FETCHING HISTORICAL DATA FOR TRENDS...")
    print("=" * 50)

    # Limit historical data to 2-3 locations to avoid overloading APIs
    historical_locations = weather_results[:min(3, len(weather_results))]
    hist_locations_names = [loc['location'] for loc in historical_locations]

    for location in hist_locations_names:
        print(f"\nFetching 30-day historical data for {location}...")
        historical_df = scraper.get_historical_weather_data(location, days_back=30)

        if not historical_df.empty:
            scraper.save_historical_data(historical_df)
            print(f"   ✓ Saved {len(historical_df)} days of historical data")
        else:
            print(f"   ✗ No historical data available")

        time.sleep(2)  # Respect API limits

    # Generate plots from real data
    print("\n" + "=" * 50)
    print("GENERATING PLOTS FROM REAL DATA...")
    print("=" * 50)

    for location in hist_locations_names:
        print(f"\nCreating plots for {location}...")
        scraper.plot_temperature_trend(location, days_back=30)
        time.sleep(1)

    # Create comparison plot if we have data
    if len(hist_locations_names) >= 2:
        print(f"\nCreating comparison plot...")
        scraper.plot_comparison(hist_locations_names, 'temperature_c', days_back=14)

    # Database statistics
    print("\n" + "=" * 50)
    print("DATABASE STATISTICS:")
    print("-" * 50)

    scraper.cursor.execute("SELECT COUNT(DISTINCT location) FROM weather_data")
    unique_locations = scraper.cursor.fetchone()[0]

    scraper.cursor.execute("SELECT COUNT(*) FROM weather_data")
    total_records = scraper.cursor.fetchone()[0]

    scraper.cursor.execute("SELECT MIN(date), MAX(date) FROM weather_data")
    date_range = scraper.cursor.fetchone()

    print(f"Total locations with real data: {unique_locations}")
    print(f"Total real weather records: {total_records}")
    if date_range[0] and date_range[1]:
        print(f"Date range of real data: {date_range[0]} to {date_range[1]}")

    # Show today's real data summary
    print(f"\nTODAY'S REAL WEATHER SUMMARY:")
    print("-" * 40)
    for result in weather_results:
        print(
            f"{result['location']}, {result['country']}: {result['temp_c']}°C, {result['condition']}, {result['humidity']}% humidity")

    scraper.close()

    print("\n" + "=" * 70)
    print("REAL WEATHER SCRAPER COMPLETED!")
    print("=" * 70)
    print("All data shown is REAL (not simulated)")
    print(f"Database: real_weather_data.db")
    print(f"Plots saved as PNG files with 'real_' prefix")
    print("=" * 70)


if __name__ == "__main__":
    main()