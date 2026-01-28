{{
    config(
        materialized='table'
    )
}}

-- Curated crosswalk of high-confidence customer matches
-- Extracts source system from unique_id (e.g., 'jaffle_123' -> 'jaffle')

with high_confidence_matches as (

    select *
    from {{ ref('customer_matches') }}
    where match_probability >= 0.7  -- Only likely+ matches

)

select
    -- Unique identifiers
    unique_id_l,
    unique_id_r,

    -- Extract source system from unique_id (format: 'source_id')
    split_part(unique_id_l, '_', 1) as source_system_l,
    split_part(unique_id_r, '_', 1) as source_system_r,

    -- Name fields for human review
    first_name_l,
    first_name_r,
    last_name_l,
    last_name_r,

    -- Email fields
    email_full_l,
    email_full_r,

    -- DOB fields
    dob_l,
    dob_r,

    -- Match metrics
    match_probability,
    match_weight,
    confidence_tier,
    match_type

from high_confidence_matches
order by match_probability desc
