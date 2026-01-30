"""This module contains the stuff that actually does the actual querying of the Census API"""

import pandas as pd
import requests
import json


# plus logging of course
import logging
logger = logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s %(message)s')

# some important global constants
illinois_state_fips_code = "17"     # because doing API requests, using string rather than int
cook_county_fips_code = "031"
base_census_url = "https://api.census.gov/data"

# Some regex patterns to do a quick check as to whether a table ID is valid (I like regex)
regex_patterns_for_table_ids = [r"^(B\d{5}[A-Z]{0,3})$", r"^(C\d{5}[A-Z]{0,3})$", r"^(CP\d{2}(?:PR)?)$", 
                                r"^(DP\d{2}(?:PR)?)$", r"^(K\d{6}(?:PR)?)$", r"^(S\d{4}[A-Z]?(?:PR)?)$"]

# main implementation of census query
def get_table(table_id: str, year: str, census_api_key: str = None, acs_five_or_one_year: str = "5"):
    """
    Function to query the Census API for the specified table.

    :param table_id: (str) the table ID desired. Defaults to None to allow for searching via Table Name
    :param year: (str) the ACS table year desired (mandatory)
    :param census_api_key:
    :param acs_five_or_one_year: (str) whether to get 5 or 1 year data

    :return: the requested census table as a pandas dataframe
    """

    logging.debug("Starting get_table function")
    
    _acs_flag = "acs"

    # first check what desired, 5 year or 1 year?
    if acs_five_or_one_year == "5":
        logging.debug("Getting ACS 5 year data")
        _acs_flag += "5"
    elif acs_five_or_one_year == "1":
        logging.debug("Getting ACS 1 year data")
        _acs_flag += "1"
    else:
        raise ValueError("acs_five_or_one_year must be '5' or '1'")

    # need to add endpoint components to url
    logging.debug(f"table id: {table_id}")
    if table_id.startswith("S"):
        _endpoint_flag = "/subject"
        logging.debug("using subject endpoint")
    elif table_id.startswith("C"):
        _endpoint_flag = "/comparison"
        logging.debug("using comparison endpoint")
    else:
        _endpoint_flag = ""
        logging.debug("using default endpoint")
    
    # combine all the components of the url
    census_api_url = (f"{base_census_url}/{year}/acs/{_acs_flag}{_endpoint_flag}?get=group({table_id})&for=tract"
                     f":*&in=state:{illinois_state_fips_code}%20county:{cook_county_fips_code}")
    
    # check whether API key provided
    if census_api_key:
        census_api_url += f"&key={census_api_key}"
        logging.debug("using api key")

    logging.debug(f"full url: {census_api_url}")

    try:
        census_response = requests.get(census_api_url, timeout=30)
    except requests.RequestException as e:
        raise RuntimeError(f"Network error when calling Census API: {e}")

    # response info for debugging
    logging.debug(f"Census response status: {census_response.status_code}")
    logging.debug(f"Census response text: {census_response.text}")

    if not census_response.ok:
        raise ValueError(f"Census API returned status {census_response.status_code}: {census_response.text}")

    # now get the content out (comes in json format)
    returned_table = census_response.json()
    logging.debug(f"raw JSON: {json.dumps(returned_table, indent=4)}")

    # turn the returned json into a dataframe
    df = pd.DataFrame(returned_table[1:], columns=returned_table[0])
    logging.debug(f"table shape: {df.shape}")
    logging.debug(f"table head: {df.head()}")
    logging.debug(f"table columns: {df.columns}")

    logging.debug("done with get_table function")
    return df, _endpoint_flag

