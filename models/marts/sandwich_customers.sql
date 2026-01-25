{{
  config(
    materialized='table',
  )
}}

with

sandwich_customers as (

    select * from {{ ref('stg_sandwich_customers') }}

)

select * from sandwich_customers
