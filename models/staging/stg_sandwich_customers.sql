with

source as (

    select * from {{ source('ecom', 'raw_sandwich_customers') }}

),

renamed as (

    select

        ----------  ids
        id as customer_id,

        ---------- text
        full_name as customer_name,
        email as customer_email,
        date_of_birth as customer_dob

    from source

)

select * from renamed
