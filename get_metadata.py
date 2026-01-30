""" This module downloads (if it hasn't already been downloaded) and reads in the metadata for ACS tables
and makes it actually readable"""

import os
import requests
import pandas as pd
import logging
import json
from pprint import pprint

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s %(message)s')

# helper function to clean up labels
def clean_label(label: str) -> str:
    """ Cleans up a census variable label to be more readable """
    # remove "Estimate!!" and "Margin of Error!!" and replace "!!" with " "
    label = label.replace("Estimate!!", "").replace("Margin of Error!!", "")
    label = label.replace("!!", " ")

    # strip leading/trailing whitespace and stupid --
    label = label.strip().replace("--", "-")

    return label

def clean_concept(concept: str) -> str:
    """ Cleans up the concept field to be more readable """
    pass

def get_and_save_acs_metadata(_endpoint_flag: str):
    """ Downloads (if necessary) and saves cleaned ACS metadata to a json file """

    # need a flag to distinguish different endpoints
    cache_endpoint_flag = _endpoint_flag.replace("/", "_")

    # check whether cleaned metadata file already exists
    if os.path.exists(f"acs_cleaned_metadata{cache_endpoint_flag}.json"):
        logging.debug("Cleaned metadata file already exists, loading from file")
        with open(f"acs_cleaned_metadata{cache_endpoint_flag}.json", "r") as f:
            cleaner_metadata = json.load(f)
        return cleaner_metadata
    
    # first check whether metadata file already exists
    metadata_filename = "acs_metadata.json"



    # check whether original file exists
    if not os.path.exists(metadata_filename):
        logging.debug("Metadata file not found locally, downloading from Census website")

        # download the metadata (different url depending on endpoint)
        metadata_url = f"https://api.census.gov/data/2023/acs/acs5/variables.json" # default
        if _endpoint_flag == "/subject":
            metadata_url = f"https://api.census.gov/data/2023/acs/acs5/subject/variables.json"
        if _endpoint_flag == "/comparison":
            metadata_url = f"https://api.census.gov/data/2023/acs/acs5/comparison/variables.json"

        response = requests.get(metadata_url)

        if response.status_code == 200: # if successful then will be a json
            metadata_json = response.json()
            # save to json

            # rewrite metadata filename to include endpoint flag
            metadata_filename = f"acs_metadata{cache_endpoint_flag}.json"

            with open(metadata_filename, "w") as f:
                json.dump(metadata_json, f, indent=2)
            logging.debug("Metadata file downloaded successfully and saved to 'acs_metadata.json'")
        else:
            logging.error(f"Failed to download metadata file, status code: {response.status_code}")
            raise Exception("Could not download metadata file")

    # now read in the metadata json to a dictionary (only the stuff under "variables")
    with open(metadata_filename, "r") as f:
        metadata_json = json.load(f)

    acs_metadata = metadata_json["variables"] # this is a dictionary of all variables
    logging.debug(f"Loaded metadata for {len(acs_metadata)} variables")

    # remove "for" "in" and "ucgid" entries since not actual data
    for key in ["for", "in", "ucgid"]:
        if key in acs_metadata:
            del acs_metadata[key]
            logging.debug(f"Removed non-data entry: {key}")
    logging.debug(f"Final metadata contains {len(acs_metadata)} variables")

    # just checking the predicate type thing
    unique_predicate_types = set()
    for key in acs_metadata:
        if "group" != "N/A":
            label = acs_metadata[key]["label"]
            if "predicateType" in acs_metadata[key]:
                predicate_type = acs_metadata[key]["predicateType"]
                unique_predicate_types.add(predicate_type)

                if predicate_type == "float":
                    print(acs_metadata[key])

    # now time to make pretty names!
    cleaner_metadata = acs_metadata

    # now add cleaned_label entry for each key
    # also add data_type (raw, median, percent) based on label content
    for key in cleaner_metadata:
        original_label = cleaner_metadata[key]["label"]
        cleaned = clean_label(original_label)
        cleaner_metadata[key]["cleaned_label"] = cleaned

        # determine data type
        if "median" in original_label.lower():
            data_type = "median"
        elif "percent" in original_label.lower() or "percentage" in original_label.lower():
            data_type = "percent"
        else:   # best guess
            data_type = "raw"
        cleaner_metadata[key]["data_type"] = data_type

    # now need to save out the cleaned metadata to a new json file
    cleaned_metadata_filename = f"acs_cleaned_metadata{cache_endpoint_flag}.json"
    with open(cleaned_metadata_filename, "w") as f:
        json.dump(cleaner_metadata, f, indent=2)
    logging.debug(f"Cleaned metadata saved to {cleaned_metadata_filename}")

    return cleaner_metadata

if __name__ == "__main__":
    # for testing purposes, will download and save the metadata
    metadata = get_and_save_acs_metadata("")
    for key in metadata:
        print(f"{key}: {metadata[key]['cleaned_label']} ({metadata[key]['data_type']})")
