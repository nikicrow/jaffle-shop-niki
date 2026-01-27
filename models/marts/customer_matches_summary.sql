{{
    config(
        materialized='table'
    )
}}

with match_stats as (

    select
        match_type,
        confidence_tier,
        count(*) as pair_count,
        avg(match_probability) as avg_probability,
        min(match_probability) as min_probability,
        max(match_probability) as max_probability
    from {{ ref('customer_matches') }}
    group by match_type, confidence_tier

),

summary_by_type as (

    select
        match_type,
        sum(pair_count) as total_pairs,
        sum(case when confidence_tier in ('1_definite', '2_highly_likely') then pair_count else 0 end) as high_confidence_pairs,
        sum(case when confidence_tier = '3_likely' then pair_count else 0 end) as likely_pairs,
        sum(case when confidence_tier in ('4_possible', '5_unlikely') then pair_count else 0 end) as low_confidence_pairs
    from match_stats
    group by match_type

)

select
    ms.match_type,
    ms.confidence_tier,
    ms.pair_count,
    ms.avg_probability,
    ms.min_probability,
    ms.max_probability,
    st.total_pairs as total_pairs_for_type,
    st.high_confidence_pairs,
    st.likely_pairs,
    st.low_confidence_pairs
from match_stats ms
left join summary_by_type st on ms.match_type = st.match_type
order by ms.match_type, ms.confidence_tier
