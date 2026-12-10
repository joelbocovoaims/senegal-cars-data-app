"""
Final Exam Project - Data Collection (AIMS Senegal)
Streamlit application: scrape car ads, download raw data, dashboard of the clean data, evaluation forms.
Author: Joel Bocovo
"""
import os
import sqlite3

import matplotlib.pyplot as plt
import pandas as pd
import requests
import seaborn as sns
import streamlit as st
from bs4 import BeautifulSoup as bs

# ------------------------------------------------------------------ settings
DB_PATH = 'data/cars_database.db'
RAW_FILES = {
    'Dakar-Auto': 'data/raw/dakar_auto_webscraper_raw.csv',
    'Gaaraas': 'data/raw/gaaraas_webscraper_raw.csv',
}
URLS = {
    'Dakar-Auto': 'https://dakar-auto.com/senegal/voitures-4?&page={}',
    'Gaaraas': 'https://www.gaaraas.com/fr/users/dakar-auto?page={}',
}
TABLES = {'Dakar-Auto': 'dakar_auto', 'Gaaraas': 'gaaraas'}
KOBO_URL = 'https://ee.kobotoolbox.org/x/v32KGjB7'
GOOGLE_FORM_URL = 'https://docs.google.com/forms/d/e/1FAIpQLScRvbyAKAnf2BPqWXYOwRdBJMYMmgwrb7vdhtQVagwfo19AKg/viewform'
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                         '(KHTML, like Gecko) Chrome/124.0 Safari/537.36'}

st.set_page_config(page_title='Senegal Cars Data App', layout='wide')
st.markdown("""
<style>
h1 {text-align: center;}
div.stButton > button {width: 100%;}
[data-testid="stMetricValue"] {font-size: 1.6rem;}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ scraping (BeautifulSoup)
def scrape_dakar_auto(page):
    """Scrape one page of dakar-auto.com (cars)."""
    soup = bs(requests.get(URLS['Dakar-Auto'].format(page), headers=HEADERS, timeout=30).content, 'html.parser')
    data = []
    for card in soup.find_all('div', class_='listing-card'):
        try:
            header = card.find('h4', class_='listing-card__header__category')
            condition = header.find('small').text.strip()
            category = header.text.replace(condition, '').strip()
            words = card.find('h2', class_='listing-card__header__title').text.split()
            price = card.find('h3', class_='listing-card__header__price').text.strip()
            reference = mileage = transmission = fuel = None
            for li in card.find_all('li', class_='listing-card__attribute'):
                text = li.text.strip()
                if 'Ref.' in text:
                    reference = text.replace('Ref.', '').strip()
                elif 'km' in text:
                    mileage = text
                elif text in ['Automatique', 'Manuelle']:
                    transmission = text
                else:
                    fuel = text
            owner = card.find('p', class_='time-author')
            img = card.find('img')
            data.append({
                'brand': words[0], 'model': ' '.join(words[1:-1]), 'year': words[-1],
                'condition': condition, 'price': price, 'mileage': mileage,
                'transmission': transmission, 'fuel': fuel,
                'owner': owner.text.replace('Par', '', 1).strip() if owner else None,
                'img_link': img['src'] if img else None,
                'category': category, 'reference': reference,
            })
        except Exception:
            pass
    return data


def scrape_gaaraas(page):
    """Scrape one page of gaaraas.com (Dakar-Auto seller)."""
    soup = bs(requests.get(URLS['Gaaraas'].format(page), headers=HEADERS, timeout=30).content, 'html.parser')
    data = []
    for card in soup.find_all('a', class_='common-ad-card'):
        try:
            words = card.find('h4').text.split()
            price = card.find('span', class_='price')
            mileage = card.select_one('div.ad-vehicle-mileage div.value')
            gearbox = card.select_one('div.transmission span')
            data.append({
                'brand': words[1], 'model': ' '.join(words[2:]), 'year': words[0],
                'price': price.text.strip() if price else None,
                'mileage': mileage.text.strip() if mileage else None,
                'gearbox': gearbox.text.strip() if gearbox else None,
                'region': card.find('div', class_='location').text.strip(),
                'link': card.get('href'),
            })
        except Exception:
            pass
    return data


def to_number(column, remove=()):
    """'5 500 000 F CFA' -> 5500000 ; 'NC' -> NaN"""
    column = column.astype(str)
    for text in list(remove) + [' ', '\xa0', ' ']:
        column = column.str.replace(text, '')
    return pd.to_numeric(column, errors='coerce')


def clean(df, source):
    """Same cleaning steps as in the Selenium notebooks."""
    if df.empty:
        return df
    key = 'reference' if source == 'Dakar-Auto' else 'link'
    df = df.drop_duplicates(subset=key)
    df['price'] = to_number(df['price'], ['F CFA'])
    df['mileage'] = to_number(df['mileage'], ['km'])
    df['year'] = pd.to_numeric(df['year'], errors='coerce')
    df.loc[(df['year'] < 1950) | (df['year'] > 2027), 'year'] = None
    df['brand'] = df['brand'].str.strip().str.title()
    for col in ['price', 'mileage', 'year']:
        df[col] = df[col].fillna(df[col].median())
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]) and df[col].isna().any() and df[col].notna().any():
            df[col] = df[col].fillna(df[col].mode()[0])
    for col in ['price', 'mileage', 'year']:
        if df[col].notna().all():
            df[col] = df[col].astype('int')
    if source == 'Gaaraas':
        df = df.drop(columns='link')
    return df.reset_index(drop=True)


def save_to_database(df, table):
    """Store the scraped data in the SQL database (table <table>_app)."""
    conn = sqlite3.connect(DB_PATH)
    df.to_sql(f'{table}_app', conn, if_exists='append', index=False)
    total = pd.read_sql_query(f'SELECT COUNT(*) AS n FROM {table}_app', conn)['n'][0]
    conn.close()
    return total


@st.cache_data
def read_table(table):
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(f'SELECT * FROM {table}', conn)
    conn.close()
    return df


@st.cache_data
def read_raw(path):
    # a big file can be stored compressed (.csv.gz) to stay under the GitHub limit of 25 MB
    if not os.path.exists(path) and os.path.exists(path + '.gz'):
        path = path + '.gz'
    return pd.read_csv(path)


def csv_bytes(df):
    return df.to_csv(index=False).encode('utf-8')


# ------------------------------------------------------------------ sidebar
st.sidebar.markdown('## User Input Features')
pages = st.sidebar.selectbox('Number of pages to scrape', list(range(1, 101)), index=1)
option = st.sidebar.selectbox('Options', ['Scrape data (BeautifulSoup)',
                                          'Download raw data (Web Scraper)',
                                          'Dashboard of the clean data (Selenium)',
                                          'Evaluate the App'])
st.sidebar.markdown('---')
st.sidebar.caption('Final exam project, Data Collection course  \nAIMS Senegal, 2026-2027  \nJoel Bocovo')

# ------------------------------------------------------------------ header
st.title('SENEGAL CARS DATA APP')
st.markdown("""
Welcome! This app gathers car ads posted on two Senegalese websites,
[Dakar-Auto](https://dakar-auto.com/senegal/voitures-4) and [Gaaraas](https://www.gaaraas.com/fr/users/dakar-auto).
Use the menu on the left to scrape fresh ads, download the raw data I collected with Web Scraper,
explore the cleaned data in a dashboard, or tell me what you think of the app.

Built with Python: streamlit, pandas, requests, BeautifulSoup, sqlite3, matplotlib and seaborn.
""")

# ------------------------------------------------------------------ 1. scrape
if option == 'Scrape data (BeautifulSoup)':
    st.subheader(f'Scrape the ads from {pages} page(s)')
    col1, col2 = st.columns(2)
    source = None
    if col1.button('Dakar-Auto data'):
        source = 'Dakar-Auto'
    if col2.button('Gaaraas data'):
        source = 'Gaaraas'
    if source:
        scraper = scrape_dakar_auto if source == 'Dakar-Auto' else scrape_gaaraas
        bar = st.progress(0, text='Starting...')
        rows = []
        for page in range(1, pages + 1):
            try:
                rows += scraper(page)
            except Exception as error:
                st.warning(f'Page {page}: {error}')
            bar.progress(page / pages, text=f'Page {page} of {pages}, {len(rows)} ads so far')
        bar.empty()
        df = clean(pd.DataFrame(rows), source)
        if df.empty:
            st.error('No ads were found on these pages. Please try again in a moment.')
        else:
            st.markdown('#### Data dimension')
            st.write(f'Data dimension: **{df.shape[0]} rows** and **{df.shape[1]} columns**.')
            st.dataframe(df, use_container_width=True)
            st.download_button('Download data as CSV', csv_bytes(df),
                               file_name=f'{TABLES[source]}_scraped.csv', mime='text/csv')
            total = save_to_database(df, TABLES[source])
            st.success(f'The data was saved in the database (table `{TABLES[source]}_app`, {total} rows in total).')

# ------------------------------------------------------------------ 2. download raw data
elif option == 'Download raw data (Web Scraper)':
    st.subheader('Raw data collected with Web Scraper (before cleaning)')
    col1, col2 = st.columns(2)
    for col, source in zip([col1, col2], ['Dakar-Auto', 'Gaaraas']):
        if col.button(f'{source} raw data'):
            st.session_state['raw'] = source
    source = st.session_state.get('raw')
    path = RAW_FILES.get(source, '')
    if source and not (os.path.exists(path) or os.path.exists(path + '.gz')):
        st.info(f'The raw data for {source} is not available yet.')
    elif source:
        df = read_raw(RAW_FILES[source])
        st.markdown(f'#### {source} raw data')
        st.write(f'Data dimension: **{df.shape[0]} rows** and **{df.shape[1]} columns**.')
        st.dataframe(df.head(1000), use_container_width=True)
        st.caption('Only the first 1 000 rows are shown here, but the CSV file contains all of them.')
        st.download_button('Download data as CSV', csv_bytes(df),
                           file_name=RAW_FILES[source].split('/')[-1], mime='text/csv')

# ------------------------------------------------------------------ 3. dashboard
elif option == 'Dashboard of the clean data (Selenium)':
    source = st.radio('Data source', ['Dakar-Auto', 'Gaaraas'], horizontal=True)
    df = read_table(TABLES[source])
    st.caption(f'These figures come from the data I collected and cleaned with Selenium, stored in the database (table `{TABLES[source]}`).')

    with st.expander('Filters', expanded=False):
        brands = st.multiselect('Brands', sorted(df['brand'].unique()))
        years = st.slider('Year', int(df['year'].min()), int(df['year'].max()),
                          (int(df['year'].min()), int(df['year'].max())))
    if brands:
        df = df[df['brand'].isin(brands)]
    df = df[(df['year'] >= years[0]) & (df['year'] <= years[1])]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric('Number of cars', f'{len(df):,}'.replace(',', ' '))
    k2.metric('Median price', f"{df['price'].median():,.0f} FCFA".replace(',', ' '))
    k3.metric('Median mileage', f"{df['mileage'].median():,.0f} km".replace(',', ' '))
    k4.metric('Median year', f"{df['year'].median():.0f}")

    sns.set_theme(style='whitegrid')
    c1, c2 = st.columns(2)
    with c1:
        fig, ax = plt.subplots(figsize=(6, 4))
        top = df['brand'].value_counts().head(10)
        sns.barplot(x=top.values, y=top.index, ax=ax, color='#2a9d8f')
        ax.set_title('Top 10 brands (number of ads)')
        ax.set_xlabel('Number of ads'); ax.set_ylabel('')
        st.pyplot(fig)
    with c2:
        fig, ax = plt.subplots(figsize=(6, 4))
        top_brands = df['brand'].value_counts().head(10).index
        med = df[df['brand'].isin(top_brands)].groupby('brand')['price'].median().sort_values() / 1e6
        sns.barplot(x=med.values, y=med.index, ax=ax, color='#e9c46a')
        ax.set_title('Median price of the top 10 brands')
        ax.set_xlabel('Median price (million FCFA)'); ax.set_ylabel('')
        st.pyplot(fig)

    c3, c4 = st.columns(2)
    with c3:
        fig, ax = plt.subplots(figsize=(6, 4))
        by_year = df[df['year'] >= 1995].groupby('year')['price'].median() / 1e6
        ax.plot(by_year.index, by_year.values, marker='o', color='#264653')
        ax.set_title('Median price by year of the car')
        ax.set_xlabel('Year'); ax.set_ylabel('Median price (million FCFA)')
        st.pyplot(fig)
    with c4:
        fig, ax = plt.subplots(figsize=(6, 4))
        limit = df['price'].quantile(0.99)
        sns.histplot(df[df['price'] <= limit]['price'] / 1e6, bins=40, ax=ax, color='#f4a261')
        ax.set_title('Price distribution (99% of the ads)')
        ax.set_xlabel('Price (million FCFA)'); ax.set_ylabel('Number of ads')
        st.pyplot(fig)

    gear = 'transmission' if source == 'Dakar-Auto' else 'gearbox'
    third = 'category' if source == 'Dakar-Auto' else 'region'
    c5, c6 = st.columns(2)
    with c5:
        fig, ax = plt.subplots(figsize=(6, 4))
        counts = df[gear].value_counts()
        ax.pie(counts.values, labels=counts.index, autopct='%1.0f%%', colors=sns.color_palette('Set2'))
        ax.set_title(f'Share of each {gear} type')
        st.pyplot(fig)
    with c6:
        fig, ax = plt.subplots(figsize=(6, 4))
        counts = df[third].value_counts().head(8)
        sns.barplot(x=counts.values, y=counts.index, ax=ax, color='#8ab17d')
        ax.set_title(f'Number of ads by {third}')
        ax.set_xlabel('Number of ads'); ax.set_ylabel('')
        st.pyplot(fig)

    if source == 'Dakar-Auto':
        c7, c8 = st.columns(2)
        with c7:
            fig, ax = plt.subplots(figsize=(6, 4))
            counts = df['fuel'].value_counts().head(6)
            sns.barplot(x=counts.values, y=counts.index, ax=ax, color='#457b9d')
            ax.set_title('Number of ads by fuel type'); ax.set_xlabel('Number of ads'); ax.set_ylabel('')
            st.pyplot(fig)
        with c8:
            fig, ax = plt.subplots(figsize=(6, 4))
            med = df.groupby('condition')['price'].median() / 1e6
            sns.barplot(x=med.index, y=med.values, ax=ax, color='#e76f51')
            ax.set_title('Median price, used vs new'); ax.set_ylabel('Median price (million FCFA)'); ax.set_xlabel('')
            st.pyplot(fig)

    st.markdown('#### Clean data')
    st.dataframe(df.head(1000), use_container_width=True,
                 column_config={'year': st.column_config.NumberColumn(format='%d')})
    st.download_button('Download the clean data as CSV', csv_bytes(df),
                       file_name=f'{TABLES[source]}_clean.csv', mime='text/csv')

# ------------------------------------------------------------------ 4. evaluation
else:
    st.subheader('Tell me what you think')
    st.write('Your feedback will help me improve the app. The form is available on Kobo and on Google Forms, so pick whichever you prefer.')
    col1, col2 = st.columns(2)
    col1.link_button('Kobo Evaluation Form', KOBO_URL, use_container_width=True)
    col2.link_button('Google Forms Evaluation', GOOGLE_FORM_URL, use_container_width=True)
