""" This module converts the census tract data to data for Austin only. ALso does some formatting to make the data more legible """

import pandas as pd
import os
import logging
import numpy as np
import get_metadata as gmd

# basic setup stuff
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s %(message)s')
pd.options.display.max_columns = 15

# all the census tracts that intersect Austin at all (found in ArcGIS using tabulate intersection tool)
census_tract_dataframe = pd.read_csv("austin_census_tracts.csv")
census_tract_dataframe["GEOID"] = census_tract_dataframe["GEOID"].astype(str)
austin_tracts = census_tract_dataframe["GEOID"].to_list()


def check_if_median_percent_or_raw(column_name: str) -> str:
    """ Helper function to check whether a given column is median, percent, or raw count """
    if "Median" in column_name or "median" in column_name:
        return "median"
    elif "%" in column_name or "Percent" in column_name or "percent" in column_name:
        return "percent"
    else:
        return "raw"


def convert_tracts_to_austin(census_table: pd.DataFrame, cache_endpoint_flag) -> pd.DataFrame:
    """
    Calculates Austin specific data from census tract data
    :param census_table: (pd.Dataframe) census tract level census table data as a pandas dataframe
    :return: (pd.DataFrame) Austin level census table data as a pandas dataframe (only one row representing Austin)
    """

    logging.debug("Starting conversion from census tracts to Austin")
    census_table = census_table.copy()

    # first, filter to only Austin tracts
    # need to check whether Geography column exists, if not try to create it from GEO_ID or state/county/tract columns
    if "Geography" not in census_table.columns:
        if "GEO_ID" in census_table.columns:
            census_table["Geography"] = census_table["GEO_ID"].astype(str).str[-11:]
        elif {"state", "county", "tract"}.issubset(census_table.columns):
            census_table["Geography"] = (census_table["state"].astype(str).str.zfill(2) +
                                         census_table["county"].astype(str).str.zfill(3) +
                                         census_table["tract"].astype(str).str.zfill(6))
        else:
            raise KeyError("No usable geography columns found to construct GEOID")
    else:
        census_table["Geography"] = census_table["Geography"].astype(str).str[-11:]

    # filter to Austin tracts only
    austin_census_tract_table = census_table[census_table["Geography"].isin(austin_tracts)].copy()

    # more logs than necessary but whatever
    logging.debug(f"Filtered to {len(austin_census_tract_table)} tracts in Austin")
    logging.debug(f"Columns in table: {austin_census_tract_table.columns.to_list()}")
    logging.debug(f"Sample data: \n {austin_census_tract_table.head(10)}")

    """
    next, need to weight the data according to what percent of the tract is in Austin.
    if the data is people or household (raw count) then simply multiply by the percent of the tract in Austin
    if the data is median income or median age, then need to do a weighted average.
    Assuming that any column with 'Median' in the name is a median.
    If the data is a percentage, then is a bit more complicated because need to convert to raw counts first (need total)
    """

    #
    tract_lookup = census_tract_dataframe.set_index("GEOID")
    austin_census_tract_table["pct_in_austin"] = austin_census_tract_table["Geography"].map(tract_lookup["PERCENTAGE"]) / 100.0
    austin_census_tract_table["total_population"] = austin_census_tract_table["Geography"].map(tract_lookup["POPULATION"])
    austin_census_tract_table["population_in_austin"] = (austin_census_tract_table["total_population"] *
                                                         austin_census_tract_table["pct_in_austin"])

    # remove columns (NAME and any margin of error columns or EA which I don't entirely understand point of)
    cols_to_remove = [col for col in austin_census_tract_table.columns if col.endswith("M") or
                      col.endswith("MA") or col.endswith("EA") or "Margin" in col]
    austin_census_tract_table.drop(columns=cols_to_remove, inplace=True)

    # more filtering
    estimate_cols = [col for col in austin_census_tract_table.columns if col.endswith("E") or
                     col in {"Geography", "pct_in_austin", "total_population", "population_in_austin", "GEO_ID",
                             "state", "county", "tract", "NAME"}]

    austin_census_tract_table = austin_census_tract_table[estimate_cols]

    # now can replace all column names with the pretty labels from metadata
    acs_metadata_dict = gmd.get_and_save_acs_metadata(cache_endpoint_flag)
    column_rename_dict = {}
    for col in austin_census_tract_table.columns:
        if col in acs_metadata_dict:
            pretty_name = acs_metadata_dict[col]["cleaned_label"]
            column_rename_dict[col] = pretty_name
        else:
            column_rename_dict[col] = col  # keep original if not found
            logging.warning(f"Column {col} not found in metadata, keeping original name")

    # now for each column check whether median, percent, or raw and process accordingly
    cols_to_ignore = {"Geography", "pct_in_austin", "total_population", "population_in_austin",
                      "GEO_ID", "state", "county", "tract", "NAME"}
    data_cols = [col for col in austin_census_tract_table.columns if col not in cols_to_ignore]

    # convert all data columns to numeric
    for col in data_cols: austin_census_tract_table[col] = pd.to_numeric(austin_census_tract_table[col], errors="coerce")

    # have to replace census error codes with NaN
    census_error_codes = [-888888888.0, -666666666.0, -555555555.0, -333333333.0, -222222222.0]
    for col in data_cols:
        austin_census_tract_table[col] = austin_census_tract_table[col].replace(census_error_codes, np.nan)

    # seperate columns by type
    median_cols = [col for col in data_cols if acs_metadata_dict[col]["data_type"] == "median"]
    percent_cols = [col for col in data_cols if acs_metadata_dict[col]["data_type"] == "percent"]
    raw_cols = [col for col in data_cols if acs_metadata_dict[col]["data_type"] == "raw"]

    logging.debug(f"Median columns: {median_cols}")
    logging.debug(f"Percent columns: {percent_cols}")
    logging.debug(f"Raw columns: {raw_cols}")

    # result dictionary to hold final Austin data
    austin_data = {}

    # first handle raw columns
    for col in raw_cols:
        austin_data[col] = (austin_census_tract_table[col] *
                            austin_census_tract_table["pct_in_austin"]).sum()
        logging.debug(f"Processed raw column {col}: {austin_data[col]}")

    # next handle median columns (lots of guess work on my part tbh because trying to generalize)
    for col in median_cols:
        weight_col, col_lower = None, col.lower()

        # median age in population
        if "age" in col_lower:
            for raw_col in raw_cols:
                if "population" in raw_col.lower():
                    weight_col = raw_col
                    break

        # median household income in households
        elif "household" in col_lower:
            for raw_col in raw_cols:
                if "household" in raw_col.lower():
                    weight_col = raw_col
                    break

        # median family income in families
        elif "family" in col_lower:
            for raw_col in raw_cols:
                if "famil" in raw_col.lower():
                    weight_col = raw_col
                    break

        # median home value in owner-occupied units
        elif "home value" in col_lower or "owner" in col_lower:
            for raw_col in raw_cols:
                if "owner" in raw_col.lower():
                    weight_col = raw_col
                    break

        # median rent hopefglly includes rent
        elif "rent" in col_lower:
            for raw_col in raw_cols:
                if "rent" in raw_col.lower():
                    weight_col = raw_col
                    break

        # use population_in_austin if no better weight exists
        if not weight_col:
            weight_col = "population_in_austin"
            logging.warning(f"No specific weight found for median '{col}' so using population_in_austin")

        # calculate weighted median (actually weighted mean of medians) filtering out NaN values
        valid_mask = (~austin_census_tract_table[col].isna() & ~austin_census_tract_table[weight_col].isna())

        # use the valid mask to filter both columns
        numerator = (austin_census_tract_table.loc[valid_mask, col] *
                     austin_census_tract_table.loc[valid_mask, weight_col] *
                     austin_census_tract_table.loc[valid_mask, "pct_in_austin"]).sum()

        denominator = (austin_census_tract_table.loc[valid_mask, weight_col] *
                       austin_census_tract_table.loc[valid_mask, "pct_in_austin"]).sum()

    # finally handle percent columns
    for col in percent_cols:
        base_col = next((rc for rc in raw_cols if "Estimate!!Total" in rc), None)

        if base_col:
            raw_counts = (austin_census_tract_table[col] / 100.0 *
                          austin_census_tract_table[base_col])
            weighted_counts = (raw_counts * austin_census_tract_table["pct_in_austin"]).sum()
            weighted_base = (austin_census_tract_table[base_col] *
                             austin_census_tract_table["pct_in_austin"]).sum()
            austin_data[col] = (weighted_counts / weighted_base) * 100.0 if weighted_base > 0 else np.nan
        else:
            weighted_pcts = (austin_census_tract_table[col] *
                             austin_census_tract_table["pct_in_austin"]).sum()
            total_weight = austin_census_tract_table["pct_in_austin"].sum()
            austin_data[col] = weighted_pcts / total_weight if total_weight > 0 else np.nan

        logging.debug(f"Processed percent column {col}: {austin_data[col]}")

    # convert result dictionary to DataFrame (single row only so feels a bit silly but still)
    austin_df = pd.DataFrame([austin_data])
    austin_df.insert(0, "Geography", "Austin, Chicago, IL")

    logging.info(f"Conversion complete. Austin aggregated data shape: {austin_df.shape}")
    austin_df.rename(columns=column_rename_dict, inplace=True)
    return austin_df
