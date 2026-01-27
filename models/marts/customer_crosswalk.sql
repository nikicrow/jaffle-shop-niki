{{
    config(
        materialized='table'
    )
}}

with high_confidence_matches as (

    select
        unique_id_l,
        unique_id_r,
        source_customer_id_l,
        source_customer_id_r,
        first_name_l,
        first_name_r,
        last_name_l,
        last_name_r,
        email_full_l,
        email_full_r,
        dob_l,
        dob_r,
        match_probability,
        match_weight,
        confidence_tier,
        match_type
    from {{ ref('customer_matches') }}
    where match_probability >= 0.7  -- Only likely+ matches

)

select
    -- Cross-source match identifiers
    case
        when match_type = 'cross_source' and unique_id_l like 'jaffle_%' then source_customer_id_l
        when match_type = 'cross_source' and unique_id_r like 'jaffle_%' then source_customer_id_r
        else null
    end as jaffle_customer_id,

    case
        when match_type = 'cross_source' and unique_id_l like 'sandwich_%' then source_customer_id_l
        when match_type = 'cross_source' and unique_id_r like 'sandwich_%' then source_customer_id_r
        else null
    end as sandwich_customer_id,

    -- For duplicates, show both IDs from the same source
    case
        when match_type = 'jaffle_duplicate' then source_customer_id_l
        when match_type = 'sandwich_duplicate' then source_customer_id_l
        else null
    end as duplicate_id_1,

    case
        when match_type = 'jaffle_duplicate' then source_customer_id_r
        when match_type = 'sandwich_duplicate' then source_customer_id_r
        else null
    end as duplicate_id_2,

    -- Name from left record
    first_name_l,
    last_name_l,

    -- Name from right record
    first_name_r,
    last_name_r,

    -- Emails
    email_full_l,
    email_full_r,

    -- DOBs
    dob_l,
    dob_r,

    -- Match metrics
    match_probability,
    match_weight,
    confidence_tier,
    match_type

from high_confidence_matches
order by match_probability desc
