# app.py

import os
from flask import Flask, render_template
from pp import run_scraper  # Import your scraper function

app = Flask(__name__)

# Route to run the scraper and display results
@app.route('/')
def index():
    # Run the scraper with default or specific arguments
    # Set headless=True for production
    scraped_data = run_scraper(headless=True, domaine="informatique")
    
    # You can pass the scraped data to a template
    return render_template('index.html', tenders=scraped_data)

if __name__ == '__main__':
    # Ensure the uploads folder exists
    if not os.path.exists('uploads'):
        os.makedirs('uploads')
    
    app.run(debug=True)