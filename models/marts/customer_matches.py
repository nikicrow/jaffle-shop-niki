import pandas as pd


def model(dbt, session):
    """
    Probabilistic record linkage between Jaffle and Sandwich customers
    using Splink for fuzzy matching.

    This model:
    - Links customers between the two sources (cross-selling candidates)
    - Deduplicates within each source (data quality)
    """
    dbt.config(
        materialized="table",
    )

    from splink import DuckDBAPI, Linker, SettingsCreator, block_on
    import splink.comparison_library as cl
    import splink.comparison_level_library as cll

    # Load cleaned customer data from upstream models
    jaffle_df = dbt.ref("int_customers_cleaned").df()
    sandwich_df = dbt.ref("int_sandwich_customers_cleaned").df()

    # Define Splink settings
    settings = SettingsCreator(
        link_type="link_and_dedupe",
        comparisons=[
            # DOB comparison (highest weight) - exact match is very strong signal
            cl.DateOfBirthComparison(
                "dob",
                input_is_string=False,
            ),

            # Email comparisons
            cl.EmailComparison("email_full"),

            # Email local part - catches same username across different domains
            cl.CustomComparison(
                output_column_name="email_local_part",
                comparison_levels=[
                    cll.NullLevel("email_local_part"),
                    cll.ExactMatchLevel("email_local_part"),
                    cll.JaroWinklerLevel("email_local_part", 0.9),
                    cll.LevenshteinLevel("email_local_part", 2),
                    cll.ElseLevel()
                ]
            ),

            # Name comparisons with Jaro-Winkler (good for typos, gives weight to prefixes)
            cl.JaroWinklerAtThresholds("last_name", [0.95, 0.9, 0.8]),
            cl.JaroWinklerAtThresholds("first_name", [0.95, 0.9, 0.8]),
        ],
        blocking_rules_to_generate_predictions=[
            # Block 1: Exact DOB + exact names (highest confidence pairs)
            block_on("dob", "first_name", "last_name"),

            # Block 2: Exact DOB + first initial + last name
            "l.dob = r.dob AND l.last_name = r.last_name AND left(l.first_name, 1) = left(r.first_name, 1)",

            # Block 3: Email local part exact match
            block_on("email_local_part"),

            # Block 4: DOB + last name (allows first name variations)
            block_on("dob", "last_name"),

            # Block 5: DOB year + both name initials (broader catch)
            "l.dob_year = r.dob_year AND left(l.first_name, 2) = left(r.first_name, 2) AND left(l.last_name, 2) = left(r.last_name, 2)",
        ],
        retain_intermediate_calculation_columns=True,
    )

    # Initialize Splink with DuckDB backend (runs in-memory, full function support)
    db_api = DuckDBAPI()
    linker = Linker(
        [jaffle_df, sandwich_df],
        settings,
        db_api,
        input_table_aliases=["jaffle", "sandwich"]
    )

    # Train the model
    # Step 1: Estimate u probabilities (probability of random agreement)
    linker.training.estimate_u_using_random_sampling(max_pairs=1e6)

    # Step 2: Estimate m probabilities using EM algorithm
    # Use multiple training blocks to get good parameter estimates
    linker.training.estimate_parameters_using_expectation_maximisation(
        block_on("dob", "last_name")
    )
    linker.training.estimate_parameters_using_expectation_maximisation(
        block_on("email_local_part")
    )

    # Generate predictions - include pairs with probability >= 0.2
    predictions = linker.inference.predict(threshold_match_probability=0.2)

    # Convert to pandas
    results_df = predictions.as_pandas_dataframe()

    # If no matches found, return empty dataframe with expected schema
    if len(results_df) == 0:
        return pd.DataFrame({
            'unique_id_l': pd.Series(dtype='str'),
            'unique_id_r': pd.Series(dtype='str'),
            'source_customer_id_l': pd.Series(dtype='int'),
            'source_customer_id_r': pd.Series(dtype='int'),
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

    # Select relevant columns
    output_cols = [
        'unique_id_l', 'unique_id_r',
        'source_customer_id_l', 'source_customer_id_r',
        'first_name_l', 'first_name_r',
        'last_name_l', 'last_name_r',
        'email_full_l', 'email_full_r',
        'dob_l', 'dob_r',
        'match_weight', 'match_probability'
    ]

    # Filter to columns that exist (in case schema varies)
    available_cols = [c for c in output_cols if c in results_df.columns]
    output_df = results_df[available_cols].copy()

    # Add confidence tier
    output_df['confidence_tier'] = pd.cut(
        output_df['match_probability'],
        bins=[0, 0.5, 0.7, 0.85, 0.95, 1.0],
        labels=['5_unlikely', '4_possible', '3_likely', '2_highly_likely', '1_definite']
    )

    # Add match type classification based on source system in unique_id
    def classify_match_type(row):
        left_source = row['unique_id_l'].split('_')[0] if pd.notna(row['unique_id_l']) else ''
        right_source = row['unique_id_r'].split('_')[0] if pd.notna(row['unique_id_r']) else ''

        if left_source == 'jaffle' and right_source == 'sandwich':
            return 'cross_source'
        elif left_source == 'sandwich' and right_source == 'jaffle':
            return 'cross_source'
        elif left_source == 'jaffle' and right_source == 'jaffle':
            return 'jaffle_duplicate'
        elif left_source == 'sandwich' and right_source == 'sandwich':
            return 'sandwich_duplicate'
        else:
            return 'unknown'

    output_df['match_type'] = output_df.apply(classify_match_type, axis=1)

    return output_df
