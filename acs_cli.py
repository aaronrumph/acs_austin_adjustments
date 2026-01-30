""" This module is where contains the CLI to download ACS data and adjust if to Austin """

import os
import sys
import pandas as pd
import get_census_data as gcd
import convert_tracts_to_austin as cta
import logging

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s %(message)s')

# read in the data_inventory csv to see which tables are available
available_tables = pd.read_csv("census_2024_products.csv")["Table ID"].to_list()

# first ask user for Table ID
table_ids_desired = input("Enter the Table ID for the data you want to download. "
                          "You may enter multiple separated by commas: ")

table_ids_to_query = []
# check whether Table ID is valid
for table_id_given in table_ids_desired.split(","):
    table_id_desired = table_id_given.strip()
    table_ids_to_query.append(table_id_desired)
    if table_id_desired not in available_tables:
        raise ValueError(f"Sorry, Table ID {table_id_desired} is not valid")

# next ask user for census api key (with some notes)
print("You do not need a census key. However, since the API limits to 500 requests per IP per day, if you are on school"
      "wifi, you might run into problems. My suggestion is to either use your home wifi for this, or better yet,"
      " get a census API key because it's free and super quick and easy")
census_key_desired = input("would you like to use a census API key? (y/n): ")

census_api_key = "" # putting here so that will be top level scope

if census_key_desired.lower() == "y":
    already_has_key = input("Do you already have a key? If not, entering 'n' will tell you how to easily get" 
                            " one (y/n): ")
    if already_has_key.lower() == "y":
        census_api_key = input("Enter your Census API key: ")
    elif already_has_key.lower() == "n":
        print("To get a Census API key, go to https://api.census.gov/data/key_signup.html, enter UIC for Organization "
        "Name, and your email and then they'll email you one in like 5 minutes")
        census_api_key = input("Enter your Census API key: ")

print("Will now download the requested table(s) and adjust to Austin")

table_nums_processed = 0
# now can send off API request(s)
for table_id in table_ids_to_query:

    # progress tracker
    print(f"Downloading table: {table_id} | progress: {table_nums_processed + 1} of {len(table_ids_to_query)}",
          flush=True, end="\r")

    # send appropriate API request (depending on whether census key given)
    if census_api_key != "":
        this_table_df = gcd.get_table(table_id, "2023", census_api_key=census_api_key)

    else:
        this_table_df = gcd.get_table(table_id, "2023")
    
    # now need to adjust to Austin
    austin_adjusted_df = cta.convert_tracts_to_austin(this_table_df[0], this_table_df[1])

    # now save to csv in local directory
    output_directory = "census_data_outputs"
    if not os.path.exists(output_directory):
        os.makedirs(output_directory)
    output_filepath = os.path.join(output_directory, f"{table_id}_austin.csv")
    austin_adjusted_df.to_csv(output_filepath, index=False)

    # done, yay!
    print(f"Saved Austin-adjusted table {table_id} to {output_filepath}")


