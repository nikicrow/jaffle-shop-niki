{{
    config(
        materialized='view'
    )
}}

with source as (

    select * from {{ ref('stg_sandwich_customers') }}

),

cleaned as (

    select
        -- Identifiers
        'sandwich' as source_system,
        customer_id as source_customer_id,
        'sandwich_' || customer_id::text as unique_id,

        -- Parse name: format is "LASTNAME, FIRSTNAME" or variations with titles
        -- First, clean up titles and suffixes
        case
            when customer_name is null then null
            when customer_name not like '%,%' then null  -- Can't parse without comma
            else lower(trim(
                regexp_replace(
                    -- Extract everything after the comma (first name portion)
                    split_part(customer_name, ',', 2),
                    -- Remove common titles/suffixes
                    '(^|\s)(mr\.?|mrs\.?|ms\.?|dr\.?|dvm|jr\.?|sr\.?|ii|iii|iv)(\s|$)',
                    ' ',
                    'gi'
                )
            ))
        end as first_name,

        case
            when customer_name is null then null
            when customer_name not like '%,%' then null  -- Can't parse without comma
            else lower(trim(
                regexp_replace(
                    -- Extract everything before the comma (last name portion)
                    split_part(customer_name, ',', 1),
                    -- Remove common titles/suffixes
                    '(^|\s)(mr\.?|mrs\.?|ms\.?|dr\.?|dvm|jr\.?|sr\.?|ii|iii|iv)(\s|$)',
                    ' ',
                    'gi'
                )
            ))
        end as last_name,

        -- Email parsing
        lower(trim(customer_email)) as email_full,

        case
            when customer_email is null then null
            when customer_email not like '%@%' then null
            else lower(trim(split_part(customer_email, '@', 1)))
        end as email_local_part,

        case
            when customer_email is null then null
            when customer_email not like '%@%' then null
            else lower(trim(split_part(customer_email, '@', 2)))
        end as email_domain,

        -- Date of birth fields
        customer_dob as dob,
        extract(year from customer_dob)::int as dob_year,
        extract(month from customer_dob)::int as dob_month,
        extract(day from customer_dob)::int as dob_day

    from source

)

select * from cleaned
