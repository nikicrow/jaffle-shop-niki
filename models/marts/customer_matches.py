"""
dbt Python model for customer matching using Splink.

This is a thin wrapper around the splink_matching package.
For local development with PostgreSQL, use: python -m splink_matching.runner
For dbt Cloud/Databricks, this model can run directly.

To experiment with different blocking rules, set the SPLINK_CONFIG_FILE dbt variable:
    dbt run --select customer_matches --vars '{"splink_config_file": "splink_matching/configs/relaxed.yaml"}'

Available config presets:
    - splink_matching/configs/strict.yaml   (fewer blocking rules, faster)
    - splink_matching/configs/relaxed.yaml  (more blocking rules, catches more matches)
"""
import pandas as pd
from pathlib import Path


def model(dbt, session):
    """
    Probabilistic record linkage between Jaffle and Sandwich customers.

    Uses the splink_matching package for consistent matching logic across
    local development (standalone runner) and dbt Cloud (this model).

    Config can be customized via the splink_config_file dbt variable.
    """
    dbt.config(
        materialized="table",
    )

    from splink_matching import CustomerLinker, MatchingConfig

    # Load cleaned customer data from upstream models
    jaffle_df = dbt.ref("int_customers_cleaned").df()
    sandwich_df = dbt.ref("int_sandwich_customers_cleaned").df()

    # Convert date columns to string for Splink compatibility
    for df in [jaffle_df, sandwich_df]:
        if 'dob' in df.columns:
            df['dob'] = pd.to_datetime(df['dob']).dt.strftime('%Y-%m-%d')
            df.loc[df['dob'] == 'NaT', 'dob'] = None

    # Load config from file if specified, otherwise use defaults
    config_file = dbt.config.get("splink_config_file")
    if config_file and Path(config_file).exists():
        config = MatchingConfig.from_file(config_file)
    else:
        config = MatchingConfig()

    linker = CustomerLinker(config=config)

    # Fit and predict
    linker.fit(jaffle_df, sandwich_df)
    results_df = linker.predict_with_tiers()

    # If no matches found, return empty dataframe with expected schema
    if results_df.empty:
        return pd.DataFrame({
            'unique_id_l': pd.Series(dtype='str'),
            'unique_id_r': pd.Series(dtype='str'),
            'first_name_l': pd.Series(dtype='str'),
            'first_name_r': pd.Series(dtype='str'),
            'last_name_l': pd.Series(dtype='str'),
            'last_name_r': pd.Series(dtype='str'),
            'email_full_l': pd.Series(dtype='str'),
            'email_full_r': pd.Series(dtype='str'),
            'dob_l': pd.Series(dtype='object'),
            'dob_r': pd.Series(dtype='object'),
            'match_weight': pd.Series(dtype='float'),
            'match_probability': pd.Series(dtype='float'),
            'confidence_tier': pd.Series(dtype='str'),
            'match_type': pd.Series(dtype='str'),
        })

    # Select output columns (filter to those that exist)
    output_cols = [
        'unique_id_l', 'unique_id_r',
        'first_name_l', 'first_name_r',
        'last_name_l', 'last_name_r',
        'email_full_l', 'email_full_r',
        'dob_l', 'dob_r',
        'match_weight', 'match_probability',
        'confidence_tier', 'match_type',
    ]
    available_cols = [c for c in output_cols if c in results_df.columns]

    return results_df[available_cols].copy()
