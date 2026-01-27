{{
    config(
        materialized='table'
    )
}}

-- Curated crosswalk of high-confidence customer matches
-- Uses source_dataset to identify which source each record came from

with high_confidence_matches as (

    select *
    from {{ ref('customer_matches') }}
    where match_probability >= 0.7  -- Only likely+ matches

)

select
    -- Unique identifiers (Splink-generated UUIDs)
    unique_id_l,
    unique_id_r,

    -- Source datasets
    source_dataset_l,
    source_dataset_r,

    -- Match metrics
    match_probability,
    match_weight,
    confidence_tier,
    match_type

from high_confidence_matches
order by match_probability desc
